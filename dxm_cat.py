# -*- coding: utf-8 -*-
"""CAT-Steuerung wie WSJT-X: über die Hamlib-Bibliothek aus der WS-Installation
(C:\\WS\\3.2.1\\bin\\libhamlib-4.dll), sonst die mitgelieferte (hamlib-win64). Ablauf und Einstellungen folgen
WSJT-X Transceiver/HamlibTransceiver.cpp:
  rig_init(Modell) – set_conf rig_pathname, serial_speed, data_bits, stop_bits,
  serial_handshake, ptt_type/ptt_pathname – no_xchg=1 – client=WSJTX – rig_open
  Frequenz: rig_get_freq / rig_set_freq(RIG_VFO_CURR)
  Betriebsart: rig_set_mode(RIG_VFO_CURR, PKTUSB oder USB, RIG_PASSBAND_NOCHANGE)
  PTT: rig_set_ptt(RIG_VFO_CURR, RIG_PTT_ON bzw. RIG_PTT_ON_DATA bei Ton über Rückseite)
  Split (Einstellungen → Funkgerät → Split Operation) wie WSJT-X:
    Fake It (EmulateSplitTransceiver): vor PTT an die Sendefrequenz einstellen, nach PTT aus zurück.
    Rig (HamlibTransceiver): rig_set_split_freq + rig_set_split_vfo(RIG_SPLIT_ON, VFO B) vor dem Senden.
„FLRig FLRig“ und „Hamlib NET rigctl“: Hamlib verbindet sich über das Netz mit FLRig bzw. rigctld
(Netzwerkserver, Vorgabe localhost:12345 bzw. localhost:4532), FLRig/rigctld behält den COM-Port.
„Ham Radio Deluxe“ als Funkgerät (wie WSJT-X HRDTransceiver): Frequenz, Betriebsart und PTT gehen über
HRD Rig Control (dxm_hrd.py), HRD behält den COM-Port. PTT über DTR/RTS an einem eigenen COM-Port
schaltet wie in WSJT-X die Hamlib-Attrappe (Modell 1); Split am Gerät läuft über HRD wie „Fake It“.
Band-Spektrum (Scope-Daten, z. B. IC-7300): rig_set_func(RIG_FUNC_SPECTRUM) schaltet die Ausgabe am Funkgerät ein,
rig_set_spectrum_callback liefert die Zeilen. Hamlib läuft dabei im gewohnten Betrieb (ohne „async“): die Zeilen,
die das Funkgerät schickt, liest Hamlib bei jeder Abfrage mit – deshalb wird bei eingeschaltetem Band-Spektrum
alle 60 ms der REF-Pegel abgefragt. SPAN und REF gehen über rig_set_level (SPECTRUM_MODE/SPAN/REF).
Alle Hamlib-Aufrufe laufen in einem eigenen Thread, damit die Oberfläche nie hängt.
"""
import ctypes
import glob
import json
import os
import queue
import sys
import threading
import time

from PyQt5.QtCore import QObject, pyqtSignal

HIER = os.path.dirname(os.path.abspath(__file__))

RIG_OK = 0
RIG_VFO_CURR = 1 << 29
RIG_VFO_B = 1 << 1
RIG_SPLIT_OFF, RIG_SPLIT_ON = 0, 1
RIG_PTT_OFF, RIG_PTT_ON, RIG_PTT_ON_MIC, RIG_PTT_ON_DATA = 0, 1, 2, 3
RIG_MODE_USB = 1 << 2
RIG_MODE_PKTUSB = 1 << 11
RIG_PASSBAND_NOCHANGE = -1
RIG_DEBUG_NONE = 0
# Messwerte (rig.h): STRENGTH = Signalstärke in dB über/unter S9 (int), ALC/SWR (float),
# RFPOWER_METER_WATTS = Ausgangsleistung in Watt (float)
RIG_LEVEL_SWR = 1 << 28
RIG_LEVEL_ALC = 1 << 29
RIG_LEVEL_STRENGTH = 1 << 30
RIG_LEVEL_RFPOWER_METER = 1 << 32
RIG_LEVEL_RFPOWER_METER_WATTS = 1 << 39
# Band-Spektrum (Scope-Daten des Funkgeräts, rig.h ab Hamlib 4.2)
RIG_FUNC_SPECTRUM = 1 << 43
RIG_LEVEL_SPECTRUM_MODE = 1 << 40
RIG_LEVEL_SPECTRUM_SPAN = 1 << 41
RIG_LEVEL_SPECTRUM_SPEED = 1 << 44
RIG_LEVEL_SPECTRUM_REF = 1 << 45
RIG_SPECTRUM_MODE_CENTER, RIG_SPECTRUM_MODE_FIXED = 1, 2
BAND_TAKT = 0.06                # s: so oft werden bei eingeschaltetem Band-Spektrum die Zeilen abgeholt
BAND_HINWEIS = ("Vom Funkgerät kommt kein Spektrum. Am IC-7300: MENU → SET → Connectors → CI-V → „CI-V USB Port“ "
                "auf „Unlink from [REMOTE]“ und „CI-V USB Baud Rate“ auf 115200 – und hier in den Einstellungen "
                "(Funkgerät) dieselbe Baudrate.")
BAND_HINWEIS_BAUD = BAND_HINWEIS + " (Eingestellt: %s Baud.)"
KEIN_FUNK = "Kein Funkgerät verbunden – das Band-Spektrum kommt vom Funkgerät."
KEIN_FUNK_EINGESTELLT = ("Kein Funkgerät eingestellt (Einstellungen → Funkgerät) – das Band-Spektrum kommt "
                         "vom Funkgerät.")


class _Wert(ctypes.Structure):
    """value_t aus rig.h (Union aus int, float und Zeigern, 16 Byte) – als zwei 64-Bit-Werte, so wird sie unter
    Windows und Linux genau wie die Union übergeben. float/int stehen in den ersten 4 Byte."""
    _fields_ = [("a", ctypes.c_uint64), ("b", ctypes.c_uint64)]


class _SpektrumZeile(ctypes.Structure):
    """struct rig_spectrum_line aus rig.h."""
    _fields_ = [("id", ctypes.c_int), ("lmin", ctypes.c_int), ("lmax", ctypes.c_int),
                ("smin", ctypes.c_double), ("smax", ctypes.c_double), ("mode", ctypes.c_int),
                ("center", ctypes.c_double), ("span", ctypes.c_double),
                ("low", ctypes.c_double), ("high", ctypes.c_double),
                ("n", ctypes.c_size_t), ("daten", ctypes.POINTER(ctypes.c_ubyte))]


_SPEKTRUM_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(_SpektrumZeile), ctypes.c_void_p)

KEINS = ("", "None")
HRD = "Ham Radio Deluxe"
RIG_MODEL_DUMMY = 1
# Hamlib-Modelle, die ein anderes Programm über das Netz steuert (Adresse = CATNetworkPort, wie WSJT-X)
NETZ_MODELLE = {2: "localhost:4532",            # Hamlib NET rigctl (rigctld)
                4: "localhost:12345"}           # FLRig (XML-RPC)


# mitgelieferte Hamlib (offizielles Paket hamlib-w64, siehe hamlib-win64/LIESMICH.txt)
MIT = os.path.join(HIER, "hamlib-win64")


def hamlib_mit():
    """Die mitgelieferte Hamlib – nur unter Windows mit 64-Bit-Python (die DLLs sind 64 Bit)."""
    pfad = os.path.join(MIT, "libhamlib-4.dll")
    if os.name == "nt" and ctypes.sizeof(ctypes.c_void_p) == 8 and os.path.isfile(pfad):
        return pfad
    return ""


def hamlib_suchen():
    """Zuerst eine mit „Hamlib aktualisieren“ geladene eigene Hamlib (Ordner „hamlib“),
    dann die aus der WS- oder WSJT-X-Installation (genau die Bibliothek, die WS benutzt),
    zuletzt die mitgelieferte (Ordner „hamlib-win64“) – so geht CAT auch ohne WS und WSJT-X."""
    if os.environ.get("DXM_HAMLIB"):
        return os.environ["DXM_HAMLIB"] if os.path.isfile(os.environ["DXM_HAMLIB"]) else ""
    eigen = os.path.join(HIER, "hamlib", "libhamlib-4.dll")
    if os.name == "nt" and os.path.isfile(eigen):
        return eigen
    return hamlib_ws() or hamlib_mit()


def hamlib_ws():
    """libhamlib aus der WS- oder WSJT-X-Installation."""
    kand = []
    for basis in (r"C:\WS", r"C:\WSJT", r"C:\Program Files\WSJT-X", r"C:\Program Files (x86)\WSJT-X"):
        kand += sorted(glob.glob(os.path.join(basis, "*", "bin", "libhamlib-4.dll")), reverse=True)
        kand.append(os.path.join(basis, "bin", "libhamlib-4.dll"))
    kand += ["/usr/lib/x86_64-linux-gnu/libhamlib.so.4", "/usr/local/lib/libhamlib.so.4"]
    if getattr(sys, "frozen", False):          # macOS-App: mitgelieferte Hamlib im Programmpaket
        kand.append(os.path.join(HIER, "libhamlib.4.dylib"))
    kand += ["/opt/homebrew/lib/libhamlib.4.dylib", "/usr/local/lib/libhamlib.4.dylib"]   # macOS (Homebrew)
    for k in kand:
        if k and os.path.isfile(k):
            return k
    return ""


def rig_modell(name):
    try:
        tab = json.load(open(os.path.join(HIER, "rigs.json"), encoding="utf-8"))
    except (OSError, ValueError):
        tab = {}
    return tab.get(name or "", 0)


class Hamlib:
    """Dünne ctypes-Hülle um die Hamlib-C-Schnittstelle (nur Funktionen, keine Strukturen)."""

    def __init__(self, pfad):
        if os.name == "nt":
            ordner = os.path.dirname(pfad)
            try:
                os.add_dll_directory(ordner)       # libgcc, libusb usw. aus demselben bin-Ordner
            except (AttributeError, OSError):
                pass
            os.environ["PATH"] = ordner + os.pathsep + os.environ.get("PATH", "")
            # eigene Hamlib („Hamlib aktualisieren“): Hilfs-DLLs (libgcc, libusb …) aus dem WS-Ordner,
            # sonst aus der mitgelieferten Hamlib
            for hilfe in (hamlib_ws(), hamlib_mit()):
                if hilfe and os.path.dirname(hilfe) != ordner:
                    try:
                        os.add_dll_directory(os.path.dirname(hilfe))
                    except (AttributeError, OSError):
                        pass
                    os.environ["PATH"] += os.pathsep + os.path.dirname(hilfe)
        self.lib = L = ctypes.CDLL(pfad)
        P, c = ctypes.c_void_p, ctypes
        L.rig_set_debug.argtypes = [c.c_int]
        L.rig_load_all_backends.restype = c.c_int
        L.rig_init.restype = P
        L.rig_init.argtypes = [c.c_uint]
        L.rig_token_lookup.restype = c.c_long
        L.rig_token_lookup.argtypes = [P, c.c_char_p]
        L.rig_set_conf.restype = c.c_int
        L.rig_set_conf.argtypes = [P, c.c_long, c.c_char_p]
        for f in ("rig_open", "rig_close", "rig_cleanup"):
            getattr(L, f).restype = c.c_int
            getattr(L, f).argtypes = [P]
        L.rig_get_freq.restype = c.c_int
        L.rig_get_freq.argtypes = [P, c.c_uint, c.POINTER(c.c_double)]
        L.rig_set_freq.restype = c.c_int
        L.rig_set_freq.argtypes = [P, c.c_uint, c.c_double]
        L.rig_set_mode.restype = c.c_int
        L.rig_set_mode.argtypes = [P, c.c_uint, c.c_uint64, c.c_long]
        L.rig_set_ptt.restype = c.c_int
        L.rig_set_ptt.argtypes = [P, c.c_uint, c.c_int]
        try:
            L.rig_set_split_freq.restype = c.c_int
            L.rig_set_split_freq.argtypes = [P, c.c_uint, c.c_double]
            L.rig_set_split_vfo.restype = c.c_int
            L.rig_set_split_vfo.argtypes = [P, c.c_uint, c.c_int, c.c_uint]
        except AttributeError:
            pass
        try:
            L.rig_get_level.restype = c.c_int
            L.rig_get_level.argtypes = [P, c.c_uint, c.c_uint64, c.c_void_p]
            L.rig_has_get_level.restype = c.c_uint64
            L.rig_has_get_level.argtypes = [P, c.c_uint64]
        except AttributeError:
            pass
        self.spektrum = False               # kann diese Hamlib das Band-Spektrum (ab 4.2)?
        try:
            L.rig_set_func.restype = c.c_int
            L.rig_set_func.argtypes = [P, c.c_uint, c.c_uint64, c.c_int]
            L.rig_has_set_func.restype = c.c_uint64
            L.rig_has_set_func.argtypes = [P, c.c_uint64]
            L.rig_set_level.restype = c.c_int
            L.rig_set_level.argtypes = [P, c.c_uint, c.c_uint64, _Wert]
            L.rig_set_spectrum_callback.restype = c.c_int
            L.rig_set_spectrum_callback.argtypes = [P, _SPEKTRUM_CB, P]
            self.spektrum = True
        except AttributeError:
            pass
        try:
            self.version = ctypes.string_at(ctypes.addressof(c.c_char.in_dll(L, "hamlib_version"))).decode("latin-1")
        except Exception:
            self.version = ""
        L.rigerror.restype = c.c_char_p
        L.rigerror.argtypes = [c.c_int]
        L.rig_set_debug(RIG_DEBUG_NONE)
        try:
            L.rig_load_all_backends()
        except AttributeError:
            pass

    def fehler(self, code):
        """Fehlertext zu einem Hamlib-Code – nur die Meldung selbst (rigerror hängt bei neueren Hamlib-Versionen
        das ganze Debug-Protokoll davor, rigerror2 liefert die eine Zeile)."""
        try:
            f = getattr(self.lib, "rigerror2", None)
            if f is not None:
                f.restype = ctypes.c_char_p
                f.argtypes = [ctypes.c_int]
                t = (f(code) or b"").decode("latin-1").strip()
            else:
                t = (self.lib.rigerror(code) or b"").decode("latin-1").strip()
            zeilen = [z.strip() for z in t.splitlines() if z.strip()]
            return zeilen[-1] if zeilen else "Fehler %d" % code
        except Exception:
            return "Fehler %d" % code


class Cat(QObject):
    """Verbindung zum Funkgerät. Signale kommen im GUI-Thread an."""
    frequenz = pyqtSignal(int)          # Hz, wenn am Funkgerät gedreht wurde
    status = pyqtSignal(bool, str)      # verbunden?, Text
    ptt_an = pyqtSignal(bool)
    messwerte = pyqtSignal(dict)        # S-Meter: {"s": dB über S9} bzw. beim Senden {"alc", "swr", "po"}
    spektrum = pyqtSignal(object)       # Band-Spektrum: [(von Hz, bis Hz, Pegel 0 … 160 als bytes, Art, Stufen je dB)]
    band_stand = pyqtSignal(bool, str)  # Band-Spektrum läuft?, sonst (oder als Hinweis) der Grund
    ref_stand = pyqtSignal(float)       # REF-Pegel des Scopes am Funkgerät (dB)
    band_rate = pyqtSignal(float, int)  # Zeilen je Sekunde vom Funkgerät, Scope-Tempo dort (0 SLOW, 1 MID, 2 FAST, -1 ?)
    meldung = pyqtSignal(str)           # Hinweis für die Statuszeile
    verbindung = pyqtSignal(bool, str)  # Funkgerät verbunden? Sonst der Grund – nach jedem Verbindungsversuch

    def __init__(self, c, log=print):
        super().__init__()
        self.c = c                      # Configuration aus WS.ini
        self.log = log
        self.q = queue.Queue()
        self.rig = None
        self.h = None
        self.hrd = None                 # Verbindung zu Ham Radio Deluxe (statt Hamlib)
        self.f_soll = None
        self.f_ist = 0
        self.laeuft = True
        self.verbunden = False
        self.meter_an = False           # S-Meter abfragen (wird von der Oberfläche gesetzt)
        self.kann = 0                   # welche Messwerte das Funkgerät liefert (Bitmaske)
        self.senden = False
        self._level_fehler = {}
        self._tx_seit = 0
        self._tx_diag = False
        self.f_tx = 0                   # Sendefrequenz bei Split (0 = wie Empfang)
        self._fake_rx = None            # Fake It: Empfangsfrequenz, solange die Sendefrequenz eingestellt ist
        self._split_an = False          # Rig-Split eingeschaltet?
        self.modell = 0
        # Band-Spektrum
        self.band_wunsch = False        # soll laufen (die Oberfläche zeigt es gerade)
        self.band_an = False            # Ausgabe am Funkgerät eingeschaltet
        self._band_zeilen = []          # vom Rückruf gesammelt, noch nicht weitergegeben
        self._band_cb = _SPEKTRUM_CB(self._band_zeile)
        self._band_t = 0.0
        self._band_seit = 0.0
        self._band_naechste = 0.0
        self._band_hinweis = False
        self._band_ref = None
        self._band_mit_ref = True
        self._band_fehler = 0
        self._band_stoerung = 0
        self._status_text = ""          # zuletzt gemeldeter Stand (Grund, wenn das Öffnen scheitert)
        self._versucht = False          # schon ein Verbindungsversuch abgeschlossen?
        self.thread = threading.Thread(target=self._schleife, daemon=True)
        self.thread.start()

    # ---------- Einstellungen wie in WS ----------
    def aktiv(self):
        return (self.c.get("Rig") or "None") not in KEINS

    def _abfrage_s(self):
        try:
            return max(1, int(float(self.c.get("Polling", 1) or 1)) & 0xFFFF)
        except ValueError:
            return 1

    def _ptt_art(self):
        return self.c.get("PTTMethod", "PTT_method_VOX")

    # ---------- Aufträge aus der Oberfläche ----------
    def setze_frequenz(self, hz):
        self.q.put(("freq", int(hz)))

    def ptt(self, an):
        self.q.put(("ptt", bool(an)))

    def split_art(self):
        """„split_mode_none“, „split_mode_rig“ oder „split_mode_emulate“ (Fake It) – wie WSJT-X."""
        return self.c.get("SplitMode") or "split_mode_none"

    def tx_frequenz(self, hz):
        """Sendefrequenz für die nächste Aussendung (Split); 0 = wie die Empfangsfrequenz."""
        self.q.put(("txfreq", int(hz or 0)))

    def neu_verbinden(self):
        self.q.put(("neu", None))

    def band_spektrum(self, an):
        """Band-Spektrum (Scope-Daten des Funkgeräts) ein- oder ausschalten."""
        self.q.put(("band", bool(an)))

    def band_spanne(self, hz):
        """Breite des Band-Spektrums: ± hz um die Frequenz, 0 = feste Kanten des Funkgeräts (FIX)."""
        self.q.put(("spanne", int(hz or 0)))

    def band_ref(self, db):
        """REF-Pegel des Scopes setzen (dB) oder lesen ("lesen"). Das Ergebnis kommt über ref_stand."""
        self.q.put(("ref", db))

    def beenden(self):
        self.q.put(("ende", None))

    # ---------- Thread ----------
    def _status(self, ok, text):
        self._status_text = text
        self.status.emit(ok, text)

    def _verbindung_melden(self):
        """Nach einem Verbindungsversuch: Steht die Verbindung? Der Wasserfall zeigt ohne Funkgerät statt des
        Band-Spektrums so lange den Ton-Wasserfall – mit diesem Grund."""
        self._versucht = True
        self.verbindung.emit(self.verbunden, "" if self.verbunden else self._status_text)
        if self.band_wunsch and not self.verbunden:
            self.band_stand.emit(False, KEIN_FUNK if self.aktiv() else KEIN_FUNK_EINGESTELLT)

    def _setze_conf(self, name, wert):
        tok = self.h.lib.rig_token_lookup(self.rig, name.encode())
        if tok:
            r = self.h.lib.rig_set_conf(self.rig, tok, str(wert).encode("latin-1"))
            if r != RIG_OK:
                self.log("CAT: %s=%s nicht gesetzt (%s)" % (name, wert, self.h.fehler(r)))

    def _oeffnen(self):
        self._schliessen()
        name = self.c.get("Rig") or "None"
        if name in KEINS:
            self._status(False, "Kein Funkgerät eingestellt")
            return False
        if name == HRD:
            return self._oeffnen_hrd(name)
        modell = rig_modell(name)
        if not modell:
            self._status(False, "Funkgerät „%s“ unbekannt" % name)
            return False
        if not self._hamlib_laden():
            return False
        L = self.h.lib
        self.rig = L.rig_init(modell)
        if not self.rig:
            self._status(False, "Hamlib kennt Modell %d nicht" % modell)
            return False
        c = self.c
        if modell in NETZ_MODELLE:                       # rigctld, FLRig: Adresse statt COM-Port
            adresse = c.get("CATNetworkPort") or NETZ_MODELLE[modell]
            self._setze_conf("rig_pathname", adresse)
        else:
            port = c.get("CATSerialPort", "")
            self._setze_conf("rig_pathname", port)          # wie WSJT-X: COM5 ohne Vorsatz
            self._setze_conf("serial_speed", c.get("CATSerialRate", "") or "19200")
            db = c.get("CATDataBits", "default_data_bits")
            if db != "default_data_bits":
                self._setze_conf("data_bits", "7" if db == "seven_data_bits" else "8")
            sb = c.get("CATStopBits", "default_stop_bits")
            if sb != "default_stop_bits":
                self._setze_conf("stop_bits", "1" if sb == "one_stop_bit" else "2")
            hs = c.get("CATHandshake", "handshake_default")
            if hs != "handshake_default":
                self._setze_conf("serial_handshake", {"handshake_none": "None", "handshake_XonXoff": "XONXOFF",
                                                     "handshake_hardware": "Hardware"}.get(hs, "None"))
            if str(c.get("CATForceDTR", "false")) == "true":
                self._setze_conf("dtr_state", "ON" if str(c.get("DTR", "false")) == "true" else "OFF")
            if str(c.get("CATForceRTS", "false")) == "true" and hs != "handshake_hardware":
                self._setze_conf("rts_state", "ON" if str(c.get("RTS", "false")) == "true" else "OFF")
        art = self._ptt_art()
        if art == "PTT_method_CAT":
            self._setze_conf("ptt_type", "RIG")
        elif art in ("PTT_method_DTR", "PTT_method_RTS"):
            pp = c.get("PTTport", "")
            if pp and pp not in ("None", "CAT") and (pp != c.get("CATSerialPort") or modell in NETZ_MODELLE):
                self._setze_conf("ptt_pathname", ("\\\\.\\" + pp) if os.name == "nt" and pp.upper().startswith("COM") else pp)
            self._setze_conf("ptt_type", "DTR" if art == "PTT_method_DTR" else "RTS")
            self._setze_conf("ptt_share", "1")
        else:
            self._setze_conf("ptt_type", "None")
        self._setze_conf("no_xchg", "1")
        self._setze_conf("client", "WSJTX")
        r = L.rig_open(self.rig)
        if r != RIG_OK:
            text = self.h.fehler(r)
            L.rig_cleanup(self.rig)
            self.rig = None
            ort = (c.get("CATNetworkPort") or NETZ_MODELLE[modell]) if modell in NETZ_MODELLE else c.get("CATSerialPort", "")
            hinweis = {2: "\nLäuft rigctld?", 4: "\nLäuft FLRig und ist das Funkgerät dort verbunden?"}.get(modell, "")
            self._status(False, "%s an %s: %s%s" % (name, ort, text, hinweis))
            meldung = "CAT: %s an %s nicht geöffnet: %s" % (name, ort, text)
            if meldung != getattr(self, "_offen_fehler", None):     # alle 10 s ein neuer Versuch – nur einmal notieren
                self._offen_fehler = meldung
                self.log(meldung)
            return False
        # Betriebsart wie WS: Data/Pkt -> USB-D, sonst USB, keine Änderung bei "None"
        dm = c.get("DataMode", "data_mode_none")
        if dm == "data_mode_data":
            L.rig_set_mode(self.rig, RIG_VFO_CURR, RIG_MODE_PKTUSB, RIG_PASSBAND_NOCHANGE)
        elif dm == "data_mode_USB":
            L.rig_set_mode(self.rig, RIG_VFO_CURR, RIG_MODE_USB, RIG_PASSBAND_NOCHANGE)
        self.verbunden = True
        self.kann = 0
        try:
            for lv in (RIG_LEVEL_STRENGTH, RIG_LEVEL_ALC, RIG_LEVEL_SWR, RIG_LEVEL_RFPOWER_METER_WATTS,
                       RIG_LEVEL_RFPOWER_METER):
                if L.rig_has_get_level(self.rig, lv):
                    self.kann |= lv
        except Exception:
            self.kann = 0
        self.modell = modell
        self._status(True, "%s verbunden" % name)
        self._offen_fehler = None
        self.log("CAT: %s (Modell %d) an %s geöffnet" % (name, modell, c.get("CATSerialPort", "")))
        if self.band_wunsch:
            self._band_schalten()
        return True

    def _hamlib_laden(self):
        if self.h is not None:
            return True
        pfad = hamlib_suchen()
        if not pfad:
            if os.name == "nt" and ctypes.sizeof(ctypes.c_void_p) != 8:
                self._status(False, "Hamlib nicht gefunden (die mitgelieferte braucht 64-Bit-Python)")
            elif sys.platform == "darwin":
                self._status(False, "Hamlib nicht gefunden (Terminal: brew install hamlib)")
            else:
                self._status(False, "Hamlib nicht gefunden (Ordner hamlib-win64 fehlt)")
            return False
        try:
            self.h = Hamlib(pfad)
            self.log("CAT: Hamlib geladen: %s" % pfad)
        except OSError as e:
            self._status(False, "Hamlib lässt sich nicht laden: %s" % e)
            return False
        return True

    def _oeffnen_hrd(self, name):
        """Ham Radio Deluxe: TCP-Verbindung zu HRD Rig Control (Einstellungen → Funkgerät → Netzwerkserver)."""
        import dxm_hrd
        c = self.c
        art = self._ptt_art()
        try:
            hrd = dxm_hrd.Hrd(c.get("CATNetworkPort") or "", log=self.log)
        except IOError as e:
            self._status(False, str(e))
            return False
        try:
            hrd.oeffnen()
        except IOError as e:
            hrd.schliessen()
            self._status(False, str(e))
            return False
        if art in ("PTT_method_DTR", "PTT_method_RTS") and not self._ptt_port_oeffnen(art):
            hrd.schliessen()
            return False
        self.hrd = hrd
        dm = c.get("DataMode", "data_mode_none")
        try:
            if dm == "data_mode_data":
                hrd.betriebsart(True)
            elif dm == "data_mode_USB":
                hrd.betriebsart(False)
        except IOError as e:
            self.log("CAT: Betriebsart über HRD nicht gesetzt (%s)" % e)
        if self.split_art() == "split_mode_rig":
            self.log("CAT: Split „Rig“ über HRD arbeitet wie „Fake It“ (Sendefrequenz vor dem Senden einstellen)")
        if art == "PTT_method_CAT" and hrd.b_tx < 0:
            self.log("CAT: HRD kennt für „%s“ keinen Knopf „TX“ – PTT bitte über VOX, DTR oder RTS" % hrd.radio_name)
        self.verbunden = True
        self.kann = 0                   # Messwerte (S-Meter, ALC, SWR) liefert HRD hier nicht
        self._status(True, "%s verbunden (%s)" % (name, hrd.radio_name))
        self.log("CAT: %s an %s:%d, Funkgerät „%s“" % (name, hrd.host, hrd.port, hrd.radio_name))
        return True

    def _ptt_port_oeffnen(self, art):
        """PTT über DTR/RTS an einem eigenen COM-Port, während HRD die Frequenz steuert (Hamlib-Attrappe)."""
        pp = self.c.get("PTTport", "")
        if not pp or pp in ("None", "CAT"):
            self._status(False, "PTT über DTR/RTS braucht einen eigenen COM-Port (Einstellungen → Funkgerät → Port)")
            return False
        if not self._hamlib_laden():
            return False
        L = self.h.lib
        self.rig = L.rig_init(RIG_MODEL_DUMMY)
        if not self.rig:
            self._status(False, "Hamlib kennt Modell %d nicht" % RIG_MODEL_DUMMY)
            return False
        self._setze_conf("ptt_pathname", ("\\\\.\\" + pp) if os.name == "nt" and pp.upper().startswith("COM") else pp)
        self._setze_conf("ptt_type", "DTR" if art == "PTT_method_DTR" else "RTS")
        r = L.rig_open(self.rig)
        if r != RIG_OK:
            text = self.h.fehler(r)
            L.rig_cleanup(self.rig)
            self.rig = None
            self._status(False, "PTT-Port %s: %s" % (pp, text))
            return False
        return True

    def _schliessen(self):
        if self.hrd is not None:
            try:
                if self.senden:
                    self._ptt_setzen(False)
                if self._fake_rx is not None:          # Fake It: Empfangsfrequenz wiederherstellen
                    self.hrd.frequenz_setzen(self._fake_rx)
            except Exception:
                pass
            self.hrd.schliessen()
            self.hrd = None
            self._fake_rx = None
            self._split_an = False
        if self.rig and self.h:
            self._band_aus()
            try:
                self.h.lib.rig_set_ptt(self.rig, RIG_VFO_CURR, RIG_PTT_OFF)
                if self._fake_rx is not None:          # Fake It: Empfangsfrequenz wiederherstellen
                    self.h.lib.rig_set_freq(self.rig, RIG_VFO_CURR, float(self._fake_rx))
            except Exception:
                pass
            self._fake_rx = None
            self._split_an = False
            self.h.lib.rig_close(self.rig)
            self.h.lib.rig_cleanup(self.rig)
        self.rig = None
        self.verbunden = False
        self.modell = 0

    # ---------- Band-Spektrum ----------
    def _band_zeile(self, _rig, z, _arg):
        """Rückruf von Hamlib (in diesem Thread, während einer Abfrage): eine Zeile des Scopes merken."""
        try:
            z = z.contents
            n = int(z.n)
            if 20 <= n <= 4096 and z.daten and z.high > z.low:
                daten = ctypes.string_at(z.daten, n)
                lmax = int(z.lmax) or 160
                spanne_db = float(z.smax - z.smin)
                je_db = (lmax - int(z.lmin)) / spanne_db if spanne_db > 0 else 2.0
                if lmax != 160:                     # auf 0 … 160 wie beim IC-7300
                    daten = bytes(min(160, int(b * 160 / lmax)) for b in daten)
                    je_db *= 160.0 / lmax
                art = {RIG_SPECTRUM_MODE_CENTER: 0, RIG_SPECTRUM_MODE_FIXED: 1, 3: 2, 4: 3}.get(int(z.mode), 0)
                self._band_zeilen.append((int(round(z.low)), int(round(z.high)), daten, art, je_db))
                del self._band_zeilen[:-30]
        except Exception:
            pass
        return 0

    def _band_grund(self):
        """Warum es hier kein Band-Spektrum gibt – oder "" (es geht)."""
        if not self.verbunden:
            return "Kein Funkgerät verbunden – das Band-Spektrum kommt vom Funkgerät."
        if self.hrd is not None:
            return "Über Ham Radio Deluxe gibt es das Band-Spektrum nicht (nur mit Hamlib direkt am COM-Port)."
        if self.modell in NETZ_MODELLE:
            return "Über FLRig oder rigctld gibt es das Band-Spektrum nicht (nur mit Hamlib direkt am COM-Port)."
        if not self.h.spektrum:
            return ("Diese Hamlib-Version (%s) kann kein Band-Spektrum – Einstellungen → Funkgerät → „Hamlib "
                    "aktualisieren“."
                    % (self.h.version or "zu alt"))
        if not self.h.lib.rig_has_set_func(self.rig, RIG_FUNC_SPECTRUM):
            return ("Das Funkgerät „%s“ liefert über Hamlib kein Band-Spektrum (das können z. B. IC-7300, IC-705, "
                    "IC-9700 und IC-7610)." % (self.c.get("Rig") or ""))
        return ""

    def _band_schalten(self):
        """Ausgabe der Scope-Daten so schalten, wie die Oberfläche es wünscht."""
        if not self.band_wunsch:
            if self.band_an:
                self._band_aus()
            self.band_stand.emit(False, "")
            return
        if self.band_an:
            self.band_stand.emit(True, "")
            return
        grund = self._band_grund()
        if grund:
            self.band_stand.emit(False, grund)
            return
        L = self.h.lib
        L.rig_set_spectrum_callback(self.rig, self._band_cb, None)
        r = L.rig_set_func(self.rig, RIG_VFO_CURR, RIG_FUNC_SPECTRUM, 1)
        if r != RIG_OK:
            L.rig_set_spectrum_callback(self.rig, _SPEKTRUM_CB(), None)
            self.log("CAT: Band-Spektrum vom Funkgerät abgelehnt (%s)" % self.h.fehler(r))
            self.band_stand.emit(False, "Das Funkgerät gibt das Spektrum nicht aus (%s). Am IC-7300: MENU → SET → "
                                        "Connectors → CI-V → „CI-V USB Port“ auf „Unlink from [REMOTE]“ und „CI-V USB "
                                        "Baud Rate“ auf 115200 – hier in den Einstellungen dieselbe Baudrate."
                                 % self.h.fehler(r))
            return
        self.band_an = True
        self._band_zeilen = []
        self._band_seit = time.time()
        self._band_t = 0.0
        self._band_hinweis = False
        self._band_ref = None
        self._band_mit_ref = True
        self._band_fehler = 0
        self._band_naechste = 0.0
        self._band_mess = [time.time(), 0, 0]           # Beginn, Zeilen, Abfragen – fürs Protokoll
        tempo = self._level(RIG_LEVEL_SPECTRUM_SPEED, False)
        self._band_tempo = -1 if tempo is None else int(tempo)
        self._band_kurz = [time.time(), 0]                  # die letzten 10 s: für die Anzeige im Bild
        self.log("CAT: Band-Spektrum eingeschaltet (%s, %s Baud, Scope-Tempo am Funkgerät: %s)"
                 % (self.h.version, self.c.get("CATSerialRate", "") or "19200",
                    {0: "SLOW", 1: "MID", 2: "FAST"}.get(tempo, "?")))
        self.band_stand.emit(True, "")

    def _band_aus(self):
        if not self.band_an or not (self.rig and self.h):
            self.band_an = False
            return
        self.band_an = False
        try:
            self.h.lib.rig_set_func(self.rig, RIG_VFO_CURR, RIG_FUNC_SPECTRUM, 0)
            self.h.lib.rig_set_spectrum_callback(self.rig, _SPEKTRUM_CB(), None)
        except Exception:
            pass
        self._band_zeilen = []
        self.log("CAT: Band-Spektrum ausgeschaltet")

    def _band_abholen(self):
        """Eine kurze Abfrage – Hamlib liest dabei die Scope-Zeilen mit, die inzwischen angekommen sind."""
        self._band_naechste = time.time() + BAND_TAKT
        if self._band_mit_ref:
            v = self._level(RIG_LEVEL_SPECTRUM_REF, True)
            if v is None:
                self._band_fehler += 1
                if self._band_fehler >= 3:
                    self._band_mit_ref = False      # REF lässt sich nicht lesen: anders abholen
                    self.log("CAT: REF des Band-Spektrums nicht lesbar – Zeilen über das S-Meter abholen")
            else:
                self._band_fehler = 0
                if self._band_ref is None or abs(v - self._band_ref) >= 0.25:
                    self._band_ref = v
                    self.ref_stand.emit(float(v))
        else:
            f = ctypes.c_double(0)
            if self.kann & RIG_LEVEL_STRENGTH:
                self._level(RIG_LEVEL_STRENGTH, False)
            else:
                self.h.lib.rig_get_freq(self.rig, RIG_VFO_CURR, ctypes.byref(f))
        jetzt = time.time()
        kurz = getattr(self, "_band_kurz", None)
        if kurz is not None:
            kurz[1] += len(self._band_zeilen)
            if jetzt - kurz[0] >= 10.0:
                self.band_rate.emit(kurz[1] / (jetzt - kurz[0]), getattr(self, "_band_tempo", -1))
                self._band_kurz = [jetzt, 0]
        mess = getattr(self, "_band_mess", None)
        if mess is not None:
            mess[1] += len(self._band_zeilen)
            mess[2] += 1
            if jetzt - mess[0] >= 60.0:
                self.log("CAT: Band-Spektrum: %.1f Zeilen/s vom Funkgerät (%d Abfragen in %.0f s)"
                         % (mess[1] / (jetzt - mess[0]), mess[2], jetzt - mess[0]))
                self._band_mess = [jetzt, 0, 0]
        if self._band_zeilen:
            zeilen, self._band_zeilen = self._band_zeilen, []
            self._band_t = jetzt
            self._band_stoerung = 0
            if self._band_hinweis:
                self._band_hinweis = False
                self.band_stand.emit(True, "")
            self.spektrum.emit(zeilen)
        elif not self._band_hinweis and jetzt - max(self._band_t, self._band_seit) > 4.0:
            self._band_hinweis = True
            rate = str(self.c.get("CATSerialRate", "") or "19200")
            self.band_stand.emit(True, BAND_HINWEIS if rate == "115200" else BAND_HINWEIS_BAUD % rate)

    def _band_spanne_setzen(self, hz):
        grund = self._band_grund()
        if grund:
            self.meldung.emit(grund)
            return
        L = self.h.lib
        w = _Wert()
        ctypes.c_int.from_buffer(w).value = RIG_SPECTRUM_MODE_FIXED if not hz else RIG_SPECTRUM_MODE_CENTER
        r = L.rig_set_level(self.rig, RIG_VFO_CURR, RIG_LEVEL_SPECTRUM_MODE, w)
        if r == RIG_OK and hz:
            w = _Wert()
            ctypes.c_int.from_buffer(w).value = int(hz) * 2          # Hamlib: ganze Breite, das Funkgerät: ±
            r = L.rig_set_level(self.rig, RIG_VFO_CURR, RIG_LEVEL_SPECTRUM_SPAN, w)
        if r == RIG_OK:
            self.log("CAT: Band-Spektrum %s" % ("feste Kanten (FIX)" if not hz else "± %g kHz" % (hz / 1000.0)))
        else:
            self.meldung.emit("Das Funkgerät hat die Breite des Band-Spektrums nicht angenommen (%s)." % self.h.fehler(r))

    def _band_ref_setzen(self, db):
        grund = self._band_grund()
        if grund:
            self.meldung.emit(grund)
            return
        if db != "lesen":
            v = max(-20.0, min(20.0, round(float(db) * 2.0) / 2.0))
            w = _Wert()
            ctypes.c_float.from_buffer(w).value = v
            r = self.h.lib.rig_set_level(self.rig, RIG_VFO_CURR, RIG_LEVEL_SPECTRUM_REF, w)
            if r != RIG_OK:
                self.meldung.emit("Das Funkgerät hat den REF-Pegel nicht angenommen (%s)." % self.h.fehler(r))
        v = self._level(RIG_LEVEL_SPECTRUM_REF, True)
        if v is not None:
            self._band_ref = v
            self.ref_stand.emit(float(v))

    def _split_vor_senden(self):
        """Split wie WSJT-X: Fake It stellt die Sendefrequenz ein, Rig schaltet Split mit VFO B."""
        art = self.split_art()
        if self.hrd is not None and art == "split_mode_rig":
            art = "split_mode_emulate"          # über HRD: Sendefrequenz wie bei „Fake It“ einstellen
        tx = self.f_tx or self.f_ist
        if art == "split_mode_emulate":
            if self.f_tx and self.f_ist and self.f_tx != self.f_ist and self._fake_rx is None:
                self._freq_setzen(self.f_tx)
                self._fake_rx = self.f_ist
        elif art == "split_mode_rig" and tx and hasattr(self.h.lib, "rig_set_split_freq"):
            r = self.h.lib.rig_set_split_freq(self.rig, RIG_VFO_CURR, float(tx))
            if r == RIG_OK and not self._split_an:
                r = self.h.lib.rig_set_split_vfo(self.rig, RIG_VFO_CURR, RIG_SPLIT_ON, RIG_VFO_B)
                self._split_an = r == RIG_OK
            if r != RIG_OK:
                self.log("CAT: Split am Funkgerät nicht gesetzt (%s)" % self.h.fehler(r))
        elif art == "split_mode_none" and self._split_an and hasattr(self.h.lib, "rig_set_split_vfo"):
            self.h.lib.rig_set_split_vfo(self.rig, RIG_VFO_CURR, RIG_SPLIT_OFF, RIG_VFO_CURR)
            self._split_an = False

    def _split_nach_senden(self):
        """Fake It: nach dem Senden zurück auf die Empfangsfrequenz."""
        if self._fake_rx is None:
            return
        rx, self._fake_rx = self._fake_rx, None
        self._freq_setzen(rx)
        self.f_ist = rx

    def _freq_setzen(self, hz):
        if self.hrd is not None:
            self.hrd.frequenz_setzen(hz)
            return
        r = self.h.lib.rig_set_freq(self.rig, RIG_VFO_CURR, float(hz))
        if r != RIG_OK:
            raise IOError(self.h.fehler(r))

    def _freq_holen(self):
        if self.hrd is not None:
            return self.hrd.frequenz()
        f = ctypes.c_double(0)
        r = self.h.lib.rig_get_freq(self.rig, RIG_VFO_CURR, ctypes.byref(f))
        if r != RIG_OK:
            raise IOError(self.h.fehler(r))
        return int(round(f.value))

    def _ptt_setzen(self, an):
        hinten = self.c.get("TXAudioSource") == "TX_audio_source_rear"
        if self.hrd is not None and self._ptt_art() == "PTT_method_CAT":
            self.hrd.ptt(an, hinten)
            return
        if not self.rig:
            return
        ein = RIG_PTT_ON_DATA if hinten else RIG_PTT_ON
        r = self.h.lib.rig_set_ptt(self.rig, RIG_VFO_CURR, ein if an else RIG_PTT_OFF)
        if r != RIG_OK:
            raise IOError(self.h.fehler(r))

    def _lesen(self):
        if self.hrd is not None and self.senden and self.hrd.vfos < 2:
            return                      # wie WSJT-X: bei Geräten mit einem VFO beim Senden nicht lesen
        hz = self._freq_holen()
        if self._fake_rx is not None:
            return                      # Fake It: gerade auf der Sendefrequenz – kein Bandwechsel melden
        if hz and hz != self.f_ist:
            self.f_ist = hz
            self.frequenz.emit(hz)

    def _level(self, lv, als_float):
        buf = (ctypes.c_ubyte * 16)()
        r = self.h.lib.rig_get_level(self.rig, RIG_VFO_CURR, lv, ctypes.byref(buf))
        if r != RIG_OK:
            self._level_fehler[lv] = r
            return None
        return (ctypes.c_float if als_float else ctypes.c_int).from_buffer(buf).value

    def _messen(self):
        """S-Meter beim Empfang, ALC/SWR/Leistung beim Senden – nur was das Gerät kann."""
        w = {}
        if self.senden and not getattr(self, "_tx_diag", False) and time.time() - getattr(self, "_tx_seit", 0) > 2.5:
            # einmal je Aussendung ins Protokoll: was liefert das Gerät beim Senden?
            self._tx_diag = True
            self._level_fehler = {}
            werte = {n: self._level(lv, True) for n, lv in (("ALC", RIG_LEVEL_ALC), ("SWR", RIG_LEVEL_SWR),
                                                             ("Po W", RIG_LEVEL_RFPOWER_METER_WATTS),
                                                             ("Po rel", RIG_LEVEL_RFPOWER_METER))}
            self.log("CAT Senden-Messwerte: %s, kann=%x, Fehler=%s" % (werte, self.kann, self._level_fehler))
        if self.senden:
            if self.kann & RIG_LEVEL_ALC:
                w["alc"] = self._level(RIG_LEVEL_ALC, True)
            if self.kann & RIG_LEVEL_SWR:
                w["swr"] = self._level(RIG_LEVEL_SWR, True)
            if self.kann & RIG_LEVEL_RFPOWER_METER_WATTS:
                w["po"] = self._level(RIG_LEVEL_RFPOWER_METER_WATTS, True)
            elif self.kann & RIG_LEVEL_RFPOWER_METER:
                w["po_rel"] = self._level(RIG_LEVEL_RFPOWER_METER, True)
            w["tx"] = True
        elif self.kann & RIG_LEVEL_STRENGTH:
            w["s"] = self._level(RIG_LEVEL_STRENGTH, False)
        # beim Senden immer melden (auch ohne Werte), damit das S-Meter auf „Senden“ umschaltet
        if w.get("tx") or any(v is not None for k, v in w.items() if k != "tx"):
            self.messwerte.emit(w)

    def _schleife(self):
        naechste = 0
        naechste_meter = 0
        fehlversuche = 0
        while self.laeuft:
            try:
                art, wert = self.q.get(timeout=0.04 if self.band_an else 0.2)
            except queue.Empty:
                art, wert = None, None
            try:
                if art == "ende":
                    self._schliessen()
                    return
                if art == "neu":
                    self._oeffnen()
                    self._verbindung_melden()
                    naechste = 0
                    continue
                if art == "band":
                    self.band_wunsch = bool(wert)
                    if self.verbunden or not wert:
                        self._band_schalten()
                    elif not self.aktiv():
                        self.band_stand.emit(False, KEIN_FUNK_EINGESTELLT)
                    elif self._versucht:
                        self.band_stand.emit(False, KEIN_FUNK)
                    # sonst läuft der erste Verbindungsversuch gleich an – das Ergebnis kommt danach
                    continue
                if art in ("spanne", "ref"):
                    if not self.verbunden:
                        self.meldung.emit(KEIN_FUNK)
                    elif art == "spanne":
                        self._band_spanne_setzen(wert)
                    else:
                        self._band_ref_setzen(wert)
                    continue
                if not self.verbunden:
                    if art == "ptt" and self._ptt_art() == "PTT_method_VOX":
                        self.ptt_an.emit(wert)          # VOX: Funkgerät schaltet selbst
                    if self.aktiv() and time.time() > naechste and fehlversuche < 1000:
                        if not self._oeffnen():
                            fehlversuche += 1
                            naechste = time.time() + 10
                        self._verbindung_melden()
                    continue
                if self.band_an and time.time() >= self._band_naechste:
                    self._band_abholen()
                if art == "freq":
                    self._freq_setzen(wert)
                    self.f_ist = wert
                elif art == "txfreq":
                    self.f_tx = wert
                elif art == "ptt":
                    self.senden = bool(wert)
                    if wert:
                        self._tx_seit = time.time()
                        self._tx_diag = False
                        self._split_vor_senden()
                    if self._ptt_art() == "PTT_method_VOX":
                        self.ptt_an.emit(wert)
                        if not wert:
                            self._split_nach_senden()
                        continue
                    self._ptt_setzen(wert)
                    if not wert:
                        self._split_nach_senden()
                    self.ptt_an.emit(wert)
                    self.senden = bool(wert)
                elif self.meter_an and self.kann and time.time() > naechste_meter:
                    self._messen()
                    naechste_meter = time.time() + 0.25
                    if time.time() > naechste:
                        self._lesen()
                        naechste = time.time() + self._abfrage_s()
                elif time.time() > naechste:
                    self._lesen()
                    naechste = time.time() + self._abfrage_s()
                fehlversuche = 0
            except IOError as e:
                self.log("CAT-Fehler: %s" % e)
                self._status(False, "CAT-Fehler: %s" % e)
                band = self.band_an
                self._schliessen()
                naechste = time.time() + 3
                if band and self.band_wunsch:
                    # kommt die Verbindung mit eingeschaltetem Band-Spektrum zweimal durcheinander: ohne weiter
                    self._band_stoerung += 1
                    if self._band_stoerung >= 2:
                        self.band_wunsch = False
                        self.log("CAT: Band-Spektrum ausgeschaltet – die Verbindung kam damit zweimal durcheinander")
                        self.band_stand.emit(False, "Das Band-Spektrum wurde ausgeschaltet: mit den Scope-Daten kam die "
                                                    "CAT-Verbindung durcheinander (%s). Einstellungen → "
                                                    "Funkgerät → „Hamlib aktualisieren“, dann TON und wieder BAND."
                                             % (self.h.version if self.h else "?"))
