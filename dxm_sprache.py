# -*- coding: utf-8 -*-
"""Sprachausgabe: Rufzeichen und Länder vorlesen.

Benutzt die Windows-Sprachausgabe (System.Speech, in jedem Windows enthalten) über einen
dauerhaft laufenden, unsichtbaren PowerShell-Prozess. Es wird nichts installiert.
Unter macOS: der Befehl „say“ mit den Mac-Stimmen (z. B. Anna, Markus, Petra), Wiedergabe mit „afplay“.
Mehrere Ansagen hintereinander werden der Reihe nach gesprochen; staut es sich, werden
alte Ansagen verworfen, damit nichts minutenlang nachgeplappert wird."""
import base64
import glob
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time

ICAO = {"A": "Alfa", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrott", "G": "Golf",
        "H": "Hotel", "I": "India", "J": "Juliett", "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November",
        "O": "Oscar", "P": "Papa", "Q": "Quebec", "R": "Romeo", "S": "Sierra", "T": "Tango", "U": "Uniform",
        "V": "Victor", "W": "Whiskey", "X": "X-Ray", "Y": "Yankee", "Z": "Zulu"}
ZIFFERN = {"0": "Null", "1": "Eins", "2": "Zwo", "3": "Drei", "4": "Vier", "5": "Fünf", "6": "Sechs",
           "7": "Sieben", "8": "Acht", "9": "Neun"}
# Internationales Buchstabieralphabet so geschrieben, wie es klingen soll – eine deutsche Stimme
# (Piper „Thorsten“, Windows „Hedda“) liest sonst „Mike“ als „Mi-ke“, „Charlie“ als „Char-lie“ usw.
ICAO_LAUT = {"A": "Alfa", "B": "Bravo", "C": "Tschali", "D": "Delta", "E": "Ecko", "F": "Foxtrott", "G": "Golf",
             "H": "Hotell", "I": "Indija", "J": "Dschuliett", "K": "Kilo", "L": "Lima", "M": "Maik",
             "N": "Nowember", "O": "Osskar", "P": "Papa", "Q": "Kebeck", "R": "Romio", "S": "Sierra",
             "T": "Tango", "U": "Juniform", "V": "Wiktor", "W": "Wisski", "X": "Eks-Rei", "Y": "Jänki",
             "Z": "Suulu"}
# Einzelbuchstaben so geschrieben, dass eine deutsche Stimme sie sauber ausspricht
BUCHSTABE = {"A": "A", "B": "Be", "C": "Ze", "D": "De", "E": "E", "F": "Eff", "G": "Ge", "H": "Ha", "I": "I",
             "J": "Jott", "K": "Ka", "L": "Ell", "M": "Emm", "N": "Enn", "O": "O", "P": "Pe", "Q": "Ku",
             "R": "Err", "S": "Ess", "T": "Te", "U": "U", "V": "Fau", "W": "We", "X": "Ix", "Y": "Üpsilon",
             "Z": "Zett"}

PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
function B64($x) { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($x)) }
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToDefaultAudioDevice()
foreach ($v in $s.GetInstalledVoices()) { if ($v.Enabled) { [Console]::Out.WriteLine('VOICE|' + (B64 $v.VoiceInfo.Name) + '|' + $v.VoiceInfo.Culture.Name) } }
$de = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'de*' } | Select-Object -First 1
if ($de) { $s.SelectVoice($de.VoiceInfo.Name) }
[Console]::Out.WriteLine('READY|' + (B64 $s.Voice.Name))
[Console]::Out.Flush()
while ($true) {
  $z = [Console]::In.ReadLine()
  if ($z -eq $null) { break }
  $t = $z.IndexOf('|'); if ($t -lt 0) { continue }
  $cmd = $z.Substring(0, $t); $arg = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($z.Substring($t + 1)))
  switch ($cmd) {
    'VOICE' { if ($arg) { $s.SelectVoice($arg) } }
    'RATE'  { $s.Rate = [int]$arg }
    'VOL'   { $s.Volume = [int]$arg }
    'SAY'   { $s.Speak($arg); [Console]::Out.WriteLine('DONE|'); [Console]::Out.Flush() }
    'QUIT'  { exit }
  }
}
"""


# ---------------------------------------------------------------- Piper (z. B. Thorsten)
PIPER_ORDNER = []          # zusätzlich gesuchte Ordner (Einstellung „PiperOrdner“)


def piper_ordner():
    """Ordner mit piper.exe: eigener Ordner „piper“, der vom Amateurfunk-Trainer, oder eingestellt."""
    hier = os.path.dirname(os.path.abspath(__file__))
    kand = list(PIPER_ORDNER) + [os.path.join(hier, "piper")]
    if getattr(sys, "frozen", False):          # fertige App: Ordner „piper“ neben der .exe bzw. der .app
        kand.append(os.path.join(os.path.dirname(sys.executable), "piper"))
    for desk in (os.path.join(os.path.expanduser("~"), "Desktop"),
                 os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop"),
                 os.path.join(os.path.expanduser("~"), "OneDrive", "Schreibtisch")):
        kand.append(os.path.join(desk, "Amateurfunk-Trainer", "piper"))
    for d in kand:
        if d and os.path.isfile(os.path.join(d, "piper.exe" if os.name == "nt" else "piper")):
            return d
    return ""


def piper_stimmen():
    """[(Anzeigename, Pfad zur .onnx)] – nur Stimmen mit passender .onnx.json."""
    d = piper_ordner()
    if not d:
        return []
    erg = []
    for onnx in sorted(glob.glob(os.path.join(d, "*.onnx")) + glob.glob(os.path.join(d, "voices", "*.onnx"))):
        if not os.path.isfile(onnx + ".json"):
            continue
        name = os.path.basename(onnx)[:-5]                 # de_DE-thorsten-high
        teile = name.split("-")
        stimme = teile[1].capitalize() if len(teile) > 1 else name
        guete = {"high": "hoch", "medium": "mittel", "low": "einfach", "x_low": "sehr einfach"}.get(
            teile[2] if len(teile) > 2 else "", teile[2] if len(teile) > 2 else "")
        erg.append(("Piper: %s (%s, %s)" % (stimme, guete, teile[0] if teile else ""), onnx))
    return erg


def piper_vorgabe():
    """Beste vorhandene Thorsten-Stimme (mittel ist schnell und klingt gut), sonst irgendeine deutsche."""
    st = piper_stimmen()
    for wunsch in ("thorsten-medium", "thorsten-high", "thorsten-low", "de_DE"):
        for _, pfad in st:
            if wunsch in os.path.basename(pfad):
                return "piper:" + pfad
    return ""


class Piper:
    """piper.exe je Ansage aufrufen (wie im Amateurfunk-Trainer: --model … --output_file …, Text über stdin).
    Fertige Ansagen bleiben als WAV im Zwischenspeicher – dasselbe Rufzeichen kostet beim zweiten Mal nichts."""
    def __init__(self, modell, log):
        import tempfile
        self.modell = modell
        self.log = log
        self.ordner = os.path.join(tempfile.gettempdir(), "dxm_piper")
        os.makedirs(self.ordner, exist_ok=True)
        self.tempo = 1.0

    def wav(self, text):
        import hashlib
        schluessel = hashlib.md5(("%s|%.2f|%s" % (os.path.basename(self.modell), self.tempo, text)).encode("utf-8")).hexdigest()
        ziel = os.path.join(self.ordner, schluessel + ".wav")
        if os.path.isfile(ziel) and os.path.getsize(ziel) > 500:
            return ziel
        exe_dir = piper_ordner() or os.path.dirname(self.modell)
        exe = os.path.join(exe_dir, "piper.exe" if os.name == "nt" else "piper")
        tmp = ziel[:-4] + ".%d.tmp.wav" % os.getpid()
        arg = [exe, "--model", self.modell, "--output_file", tmp]
        if abs(self.tempo - 1.0) > 0.001:
            arg += ["--length_scale", "%.2f" % self.tempo]
        r = subprocess.run(arg, input=text.replace("\n", " ").encode("utf-8"), cwd=exe_dir,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) < 500:
            raise IOError("piper.exe Fehler %s: %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[-200:]))
        os.replace(tmp, ziel)
        return ziel

    def tempo_setzen(self, t):
        self.tempo = max(0.6, min(1.6, 1.0 - 0.08 * int(t or 0)))

    def beenden(self):
        pass


def wav_abspielen(pfad, lautstaerke=100):
    """WAV hörbar abspielen (wartet, bis sie fertig ist). Lautstärke 10–100 % durch Umrechnen."""
    if lautstaerke < 100:
        import array
        import wave
        with wave.open(pfad, "rb") as w:
            par = w.getparams()
            daten = array.array("h", w.readframes(w.getnframes()))
        f = max(0.0, min(1.0, lautstaerke / 100.0))
        daten = array.array("h", (int(x * f) for x in daten))
        neu = pfad[:-4] + "_%d.wav" % lautstaerke
        with wave.open(neu, "wb") as w:
            w.setparams(par)
            w.writeframes(daten.tobytes())
        pfad = neu
    if sys.platform == "darwin":
        subprocess.run(["afplay", pfad], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        return
    import winsound
    winsound.PlaySound(pfad, winsound.SND_FILENAME)


# ---------------------------------------------------------------- macOS: say
def mac_stimmen():
    """[(Name, Kultur)] aus „say -v ?“, z. B. ("Anna (Premium)", "de-DE")."""
    import re
    try:
        aus = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return []
    erg = []
    for z in aus.splitlines():
        m = re.match(r"^(.+?)\s+([a-z]{2,3}_[A-Z0-9]{2,3})\s+#", z)
        if m:
            erg.append((m.group(1).strip(), m.group(2).replace("_", "-")))
    return erg


def mac_vorgabe(stimmen):
    """Beste deutsche Mac-Stimme: Premium vor Enhanced vor der einfachen; sonst irgendeine."""
    de = [n for n, k in stimmen if k.startswith("de")]
    for wunsch in ("(Premium)", "(Enhanced)", ""):
        for n in de:
            if wunsch in n and ("Deutsch" not in n):     # „Grandma (Deutsch …)“ & Co. sind Spaßstimmen
                return n
    return de[0] if de else (stimmen[0][0] if stimmen else "")


def _b64aus(x):
    try:
        return base64.b64decode(x).decode("utf-8", "replace")
    except Exception:
        return x


def rufzeichen_sprechen(call, art="buchstaben", englisch=None):
    """'DN9REH' -> 'De, Enn, Neun, Err, E, Ha' bzw. 'Delta November Neun Romeo Echo Hotel'.
    Mit deutscher Stimme wird das Alphabet in Lautschrift geschrieben (ICAO_LAUT), mit englischer original."""
    if englisch is None:
        try:
            import dxm_i18n
            englisch = dxm_i18n.aktiv()
        except Exception:
            englisch = False
    icao = ICAO if englisch else ICAO_LAUT
    teile = []
    for ch in call.upper():
        if ch.isdigit():
            teile.append(ZIFFERN[ch])
        elif ch == "/":
            teile.append("Strich")
        elif ch.isalpha():
            teile.append(icao.get(ch, ch) if art == "icao" else BUCHSTABE.get(ch, ch))
    return (" " if art == "icao" else ", ").join(teile)


def alphabet_text():
    """Zum Anhören: das ganze Buchstabieralphabet, so wie es beim Rufzeichen gesprochen wird."""
    return ". ".join(ICAO_LAUT[b] for b in sorted(ICAO_LAUT))


class Sprecher:
    def __init__(self, log=None):
        self.log = log or (lambda *a: None)
        self.stimmen = []            # [(Name, Kultur)]
        self.stimme = ""             # aktuell eingestellte Stimme
        self.bereit = threading.Event()
        self.q = queue.Queue()
        self.proc = None
        self.fehler = ""
        self._einst = {}
        self.piper = None               # Piper-Stimme statt Windows-Stimme (VOICE „piper:…“)
        self.laut = 100
        self.mac = sys.platform == "darwin"
        self._mac = {"VOICE": "", "RATE": 0, "VOL": 100}
        if os.name == "nt":
            threading.Thread(target=self._start, daemon=True).start()
        elif self.mac:
            threading.Thread(target=self._start_mac, daemon=True).start()
        else:
            self.fehler = "Sprachausgabe gibt es nur unter Windows und macOS"

    # ---------- Prozess ----------
    def _start(self):
        try:
            enc = base64.b64encode(PS.encode("utf-16-le")).decode()
            self.proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self.fehler = "Sprachausgabe nicht startbar: %s" % e
            self.log(self.fehler)
            self.bereit.set()
            return
        self._fertig = threading.Event()
        threading.Thread(target=self._lesen, daemon=True).start()
        threading.Thread(target=self._schreiben, daemon=True).start()

    def _start_mac(self):
        self.stimmen = mac_stimmen()
        if not self.stimmen:
            self.fehler = "Sprachausgabe: „say“ liefert keine Stimmen"
            self.log(self.fehler)
        self.stimme = self._mac["VOICE"] = mac_vorgabe(self.stimmen)
        self.log("Sprachausgabe bereit, Stimme: %s" % (self.stimme or "Systemstimme"))
        self._fertig = threading.Event()
        self.bereit.set()
        threading.Thread(target=self._schreiben, daemon=True).start()

    def _sagen_mac(self, text):
        """Mit „say“ in eine Datei sprechen und mit „afplay“ in der eingestellten Lautstärke abspielen."""
        wpm = int(round(180 * 1.1 ** max(-10, min(10, int(self._mac["RATE"])))))
        datei = os.path.join(tempfile.gettempdir(), "dxm_say_%d.aiff" % os.getpid())
        arg = ["say", "-r", str(wpm), "-o", datei, "-f", "-"]
        if self._mac["VOICE"]:
            arg[1:1] = ["-v", self._mac["VOICE"]]
        try:
            subprocess.run(arg, input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            laut = max(0.0, min(1.0, int(self._mac["VOL"]) / 100.0))
            subprocess.run(["afplay", "-v", "%.2f" % laut, datei], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=120)
        except Exception as e:
            self.log("Sprachausgabe: %s" % e)
        finally:
            try:
                os.remove(datei)
            except OSError:
                pass

    def _lesen(self):
        for roh in self.proc.stdout:
            z = roh.decode("utf-8", "replace").strip().lstrip("﻿")
            if z.startswith("VOICE|"):
                _, name, kultur = (z.split("|") + ["", ""])[:3]
                self.stimmen.append((_b64aus(name), kultur))
            elif z.startswith("READY|"):
                self.stimme = _b64aus(z[6:])
                self.log("Sprachausgabe bereit, Stimme: %s" % self.stimme)
                self.bereit.set()
            elif z.startswith("DONE|"):
                self._fertig.set()
        self.bereit.set()

    def _senden(self, cmd, arg=""):
        if self.mac:
            if cmd in self._mac:
                self._mac[cmd] = arg
            elif cmd == "SAY":
                self._sagen_mac(str(arg).replace("\n", " "))
                self._fertig.set()
            return True
        if not self.proc or self.proc.poll() is not None:
            return False
        try:
            roh = base64.b64encode(str(arg).replace("\n", " ").encode("utf-8")).decode()
            self.proc.stdin.write(("%s|%s\n" % (cmd, roh)).encode("ascii"))
            self.proc.stdin.flush()
            return True
        except Exception:
            return False

    def _schreiben(self):
        self.bereit.wait(20)
        for k, v in list(self._einst.items()):
            self._senden(k, v)
        while True:
            text, t = self.q.get()
            if text is None:
                return
            if time.time() - t > 30:          # zu alt, nicht mehr nachplappern
                continue
            if self.piper is not None:
                try:
                    wav_abspielen(self.piper.wav(text), self.laut)
                    continue
                except Exception as e:
                    self.log("Piper: %s – nehme die Windows-Stimme" % e)
                    self.piper = None
            self._fertig.clear()
            if self._senden("SAY", text):
                self._fertig.wait(30)

    # ---------- öffentlich ----------
    def einstellen(self, stimme=None, tempo=None, lautstaerke=None):
        if lautstaerke is not None:
            self.laut = int(lautstaerke)
        if stimme and str(stimme).startswith("piper:"):
            modell = str(stimme)[6:]
            if os.path.isfile(modell):
                if self.piper is None or self.piper.modell != modell:
                    if self.piper is not None:
                        self.piper.beenden()
                    self.piper = Piper(modell, self.log)
                self.piper.tempo_setzen(tempo)
                self.stimme = stimme
                stimme = None                       # nicht an die Windows-Stimme weitergeben
            else:
                self.log("Piper-Stimme nicht gefunden: %s" % modell)
                stimme = None
        elif stimme:
            if self.piper is not None:
                self.piper.beenden()
            self.piper = None
        for k, v in (("VOICE", stimme), ("RATE", tempo), ("VOL", lautstaerke)):
            if v is None or v == "":
                continue
            v = int(v) if k != "VOICE" else v
            if self._einst.get(k) == v:
                continue
            self._einst[k] = v
            if self.bereit.is_set():
                self._senden(k, v)
            if k == "VOICE":
                self.stimme = v

    def sagen(self, text):
        if not text or (os.name != "nt" and not self.mac):
            return
        while self.q.qsize() >= 3:            # Stau: Älteste verwerfen
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.q.put((text, time.time()))

    def beenden(self):
        if self.piper is not None:
            self.piper.beenden()
        self.q.put((None, 0))
        self._senden("QUIT")
