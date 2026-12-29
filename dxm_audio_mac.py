# -*- coding: utf-8 -*-
"""Soundkarte unter macOS (CoreAudio über PortAudio, Paket „sounddevice“).

Gleiche Schnittstelle wie die Windows-Klassen in dxm_empfang.py (WinMMQuelle) und
dxm_senden.py (WinMMAusgabe):
  Quelle:  start(), lesen() -> array("h") mit 12 kHz Mono, stop()
  Ausgabe: spielen(welle, pegel, stop_event) – welle mit 48 kHz, pegel(stück) -> 16-Bit-PCM-Bytes

Die Soundkarte läuft mit 48 kHz (das kann jede, auch der USB Audio CODEC von IC-705/IC-7300).
Für den Empfang wird mit einem Tiefpass (FIR, Grenze 5 kHz) auf 12 kHz heruntergeteilt.
Gesendet wird auf beiden Kanälen gleich (wie WSJT-X „Mono“ auf einem Stereo-Gerät)."""
import array
import queue

import numpy as np

try:
    import sounddevice as sd
except Exception as _ex:            # Paket fehlt oder PortAudio lässt sich nicht laden
    sd = None
    FEHLT = "Paket sounddevice fehlt (.venv/bin/pip install sounddevice): %s" % _ex
else:
    FEHLT = ""

GERAETE_RATE = 48000
FAKTOR = 4                          # 48 kHz -> 12 kHz
BLOCK = GERAETE_RATE // 100         # 10 ms: Latenz etwa 0,055 s (größere Blöcke: bis 0,43 s – für FT8 zu spät)
_offen = 0                          # laufende Streams: solange einer läuft, PortAudio nicht neu starten


def _geraete(richtung):
    """[(Name, sounddevice-Index)] der Geräte mit Ein- bzw. Ausgang."""
    if sd is None:
        return []
    if _offen == 0:
        try:
            sd._terminate(); sd._initialize()   # neu einlesen: USB-Geräte können dazugekommen sein
        except Exception:                       # (beendet alle Streams – daher nur, wenn keiner läuft)
            pass
    schluessel = "max_input_channels" if richtung == "ein" else "max_output_channels"
    out = []
    for i, d in enumerate(sd.query_devices()):
        if d[schluessel] > 0:
            out.append((d["name"].strip(), i))
    return out


def eingaenge():
    return _geraete("ein")


def ausgaenge():
    return _geraete("aus")


def _tiefpass(n=63, grenze=5000.0, rate=GERAETE_RATE):
    """Gefensterter Sinc-Tiefpass (Blackman), Verstärkung 1."""
    k = np.arange(n) - (n - 1) / 2.0
    h = np.sinc(2 * grenze / rate * k) * np.blackman(n)
    return (h / h.sum()).astype(np.float32)


class MacQuelle:
    """Liest Mono-Ton vom Aufnahmegerät und liefert 16 Bit mit 12 kHz."""

    def __init__(self, sd_index):
        if sd is None:
            raise OSError(FEHLT)
        self.index = sd_index
        self.q = queue.Queue()
        self.stream = None
        self.h = _tiefpass()
        self.rest = np.zeros(len(self.h) - 1, dtype=np.float32)   # Filter-Gedächtnis über Blöcke
        self.phase = 0                                             # Lage des nächsten 12-kHz-Werts
        self.verloren = 0

    def _rueckruf(self, daten, frames, zeit, status):
        if status.input_overflow:
            self.verloren += 1
        self.q.put(daten[:, 0].copy())

    def start(self):
        global _offen
        try:
            self.stream = sd.InputStream(device=self.index, channels=1, samplerate=GERAETE_RATE,
                                         dtype="float32", blocksize=BLOCK, latency="low",
                                         callback=self._rueckruf)
            self.stream.start()
            _offen += 1
        except Exception as ex:
            msg = str(ex)
            if "permission" in msg.lower() or "-9986" in msg or "-50" in msg:
                msg += " – Mikrofon-Zugriff erlauben: Systemeinstellungen → Datenschutz & Sicherheit → Mikrofon"
            raise OSError("Soundkarte lässt sich nicht öffnen: " + msg)

    def lesen(self):
        teile = []
        while True:
            try:
                teile.append(self.q.get_nowait())
            except queue.Empty:
                break
        out = array.array("h")
        if not teile:
            return out
        x = np.concatenate([self.rest] + teile)
        y = np.convolve(x, self.h, mode="valid")            # len(x) - len(h) + 1 Werte
        self.rest = x[-(len(self.h) - 1):]
        y = y[self.phase::FAKTOR]
        self.phase = (self.phase - (len(x) - len(self.h) + 1)) % FAKTOR
        out.frombytes(np.clip(y * 32768.0, -32768, 32767).astype("<i2").tobytes())
        return out

    def stop(self):
        global _offen
        try:
            if self.stream is not None:
                _offen -= 1
                self.stream.stop()
                self.stream.close()
        except Exception:
            pass
        self.stream = None


class MacAusgabe:
    """Spielt 16-Bit-Mono-Ton (48 kHz) auf einem Wiedergabegerät, auf allen Kanälen gleich."""

    def __init__(self, sd_index, rate=GERAETE_RATE):
        if sd is None:
            raise RuntimeError(FEHLT)
        self.index = sd_index           # None = Standardgerät
        self.rate = rate

    def spielen(self, welle, pegel, stop_event):
        """Stücke von 0,1 s; jedes bekommt den aktuellen Pwr-Wert (wie WSJT-X: sofort wirksam)."""
        global _offen
        STUECK = self.rate // 10
        try:
            kanaele = min(2, sd.query_devices(self.index, "output")["max_output_channels"]) or 1
            stream = sd.OutputStream(device=self.index, channels=kanaele, samplerate=self.rate,
                                     dtype="int16", latency="low", blocksize=BLOCK)   # feste Blöcke: genau im Takt
            stream.start()
            _offen += 1
        except Exception as ex:
            raise RuntimeError("Wiedergabegerät lässt sich nicht öffnen: %s" % ex)
        pos = 0
        abgebrochen = False
        try:
            while pos < len(welle):
                if stop_event.is_set():
                    abgebrochen = True
                    break
                teil = np.frombuffer(pegel(welle[pos:pos + STUECK]), dtype="<i2")
                pos += STUECK
                if kanaele > 1:
                    teil = np.repeat(teil[:, None], kanaele, axis=1)
                stream.write(np.ascontiguousarray(teil))     # wartet, bis Platz im Puffer ist
        finally:
            try:
                if abgebrochen:
                    stream.abort()          # sofort still (Halt Tx)
                else:
                    stream.stop()           # wartet, bis der Rest ausgespielt ist
                stream.close()
            except Exception:
                pass
            _offen -= 1
