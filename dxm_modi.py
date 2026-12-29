# -*- coding: utf-8 -*-
"""Alle Betriebsarten: Takt, Decoder-Aufruf, Sendesignal.

Empfang: FT8 mit unserem eigenen Decoder (decoder/dxm_ft8.exe), LQ8 mit decoder/dxm_lq.exe, JS8 mit decoder/dxm_js8.exe,
alle anderen mit dem Original-Decoder jt9 aus der installierten WS- bzw. WSJT-X-Version (jt9 -5 FT4, -6 JT65, -9 JT9,
-4 JT4, -3 Q65, -k MSK144, -7 FST4, -W FST4W), WSPR mit wsprd.
Senden: decoder/dxm_tx.exe – baut das Signal mit den WSJT-X-Routinen (genft4, gen65, genq65 …)
genau wie widgets/mainwindow.cpp und Modulator/Modulator.cpp; LQ8 und JS8 mit ihren eigenen Programmen.
"""
import glob
import os
import re
import shutil
import sys

HIER = os.path.dirname(os.path.abspath(__file__))

# name: Perioden (s), Vorgabe, jt9-Schalter, Zeichen in der Liste, Untermodi, Ton-Start (s), Signaldauer je Periode
MODI = {
    "FT8":    {"perioden": [15], "periode": 15, "jt9": None, "zeichen": "~", "sub": [], "start": 0.5},
    "FT4":    {"perioden": [7.5], "periode": 7.5, "jt9": ["-5"], "zeichen": "+", "sub": [], "start": 0.3},
    # FT2 (WSJT-X Improved 3.1 / WS): wie FT4, doppelt so schnell; Decoder nur in deren jt9
    "FT2":    {"perioden": [3.75], "periode": 3.75, "jt9": ["--ft2"], "zeichen": "+", "sub": [], "start": 0.5},
    # LQ8 (HB9IPH, lq8.org): Ton und Takt wie FT8, QSO in vier Schritten; Decoder und Sender decoder/dxm_lq.exe
    "LQ8":    {"perioden": [15], "periode": 15, "jt9": None, "zeichen": "~", "sub": [], "start": 0.5},
    # JS8 (JS8Call): freier Text; vier Geschwindigkeiten = vier Perioden; Decoder und Sender decoder/dxm_js8.exe
    "JS8":    {"perioden": [15, 10, 6, 30], "periode": 15, "jt9": None, "zeichen": "~", "sub": [], "start": 0.5},
    "FST4":   {"perioden": [15, 30, 60, 120, 300, 900, 1800], "periode": 60, "jt9": ["-7"], "zeichen": "`",
               "sub": [], "start": 1.0},
    "FST4W":  {"perioden": [120, 300, 900, 1800], "periode": 120, "jt9": ["-W"], "zeichen": "`", "sub": [], "start": 1.0},
    "Q65":    {"perioden": [15, 30, 60, 120, 300], "periode": 60, "jt9": ["-3"], "zeichen": ":",
               "sub": ["A", "B", "C", "D", "E"], "start": 1.0},
    "JT65":   {"perioden": [60], "periode": 60, "jt9": ["-6"], "zeichen": "#", "sub": ["A", "B", "C"], "start": 1.0},
    "JT9":    {"perioden": [60], "periode": 60, "jt9": ["-9"], "zeichen": "@", "sub": [], "start": 1.0},
    "JT4":    {"perioden": [60], "periode": 60, "jt9": ["-4"], "zeichen": "$",
               "sub": ["A", "B", "C", "D", "E", "F", "G"], "start": 1.0},
    "MSK144": {"perioden": [5, 10, 15, 30], "periode": 15, "jt9": ["-k"], "zeichen": "&", "sub": [], "start": 0.0},
    "WSPR":   {"perioden": [120], "periode": 120, "jt9": None, "zeichen": "", "sub": [], "start": 1.0},
    # ohne Zeittakt (dxm_frei): durchgehender Empfang, gesendet wird sofort; die Periode gilt nur für Uhr und Wasserfall
    "JTTY":   {"perioden": [15], "periode": 15, "jt9": None, "zeichen": "", "sub": [], "start": 0.0},
    "PSK31":  {"perioden": [15], "periode": 15, "jt9": None, "zeichen": "", "sub": [], "start": 0.0},
    "RTTY":   {"perioden": [15], "periode": 15, "jt9": None, "zeichen": "", "sub": [], "start": 0.0},
    "SSTV":   {"perioden": [15], "periode": 15, "jt9": None, "zeichen": "", "sub": [], "start": 0.0},
}
REIHENFOLGE = ["FT8", "FT4", "FT2", "LQ8", "JS8", "MSK144", "Q65", "JT65", "JT9", "JT4", "FST4", "FST4W", "WSPR", "JTTY", "PSK31",
               "RTTY", "SSTV"]

# Betriebsarten ohne Zeittakt: Schreiben von Hand und Bilder (dxm_frei)
FREI = ("JTTY", "PSK31", "RTTY", "SSTV")

# Betriebsarten, die im selben 15-Sekunden-Takt laufen und sich gleichzeitig dekodieren lassen („Mitlesen“)
GLEICHER_TAKT = ("FT8", "LQ8", "JS8")

# Kurzname für die Spalte „Betriebsart“ in Bandaktivität und Rx-Frequenz (drei Zeichen)
KURZ = {"FT8": "FT8", "FT4": "FT4", "FT2": "FT2", "LQ8": "LQ8", "JS8": "JS8", "MSK144": "MSK", "Q65": "Q65", "JT65": "J65",
        "JT9": "JT9", "JT4": "JT4", "FST4": "FS4", "FST4W": "FSW", "WSPR": "WSP", "JTTY": "JTY", "PSK31": "PSK",
        "RTTY": "RTY", "SSTV": "STV"}
_VON_KURZ = {v: k for k, v in KURZ.items()}
# frühere Schreibweise der Spalte (Zeichen wie in WSJT-X) – wird beim Lesen einer Zeile weiter verstanden
_VON_ZEICHEN = {"~": "FT8", "+": "FT4", "#": "JT65", "@": "JT9", "$": "JT4", ":": "Q65", "&": "MSK144", "`": "FST4"}
SPALTE = r"(?:[A-Z][A-Z0-9]{2}|[~+#@$:&`^]{1,2})"
ANZEIGE_RE = re.compile(r"^(\d\d:?\d\d:?\d\d)\s+(-?\d+)\s+(-?[\d.]+)\s+(\d+)\s+(" + SPALTE + r")\s+(.*)$")


# Farbe je Betriebsart (wie die Anzeige unten links in WSJT-X/WS; LQ8 und JS8 eigene Farben)
FARBE = {"FT8": "#ff6699", "FT4": "#ff0099", "FT2": "#ffb000", "LQ8": "#ffe066", "JS8": "#66ccff", "MSK144": "#ff6666",
         "Q65": "#99ff33", "JT65": "#66ff66", "JT9": "#6699ff", "JT4": "#cc99ff", "FST4": "#99ff66", "FST4W": "#6699ff",
         "WSPR": "#ff66ff", "JTTY": "#5eead4", "PSK31": "#fdba74", "RTTY": "#c4b5fd", "SSTV": "#fca5a5"}


def farbe(mode):
    return FARBE.get(mode, "#ff6699")


def kurz(mode):
    return KURZ.get(mode) or (str(mode or "FT8") + "   ")[:3]


def von_spalte(text, vorgabe="FT8"):
    """Betriebsart aus der Spalte einer angezeigten Zeile („JS8“, „LQ8“ … oder das frühere Zeichen)."""
    t = (text or "").strip()
    return _VON_KURZ.get(t) or vorgabe          # frühere Zeichen (~ + # …): die gewählte Betriebsart


def zeile(zeit, snr, dt, df, mode, msg):
    """Eine Zeile für Bandaktivität / Rx-Frequenz: Zeit, dB, DT, Frequenz, Betriebsart, Nachricht."""
    return "%s%4d%5.1f%5d %-3s %s" % (zeit, int(snr), float(dt), int(df), kurz(mode), msg)


def tx_zeile(zeit, df, mode, msg):
    """Zeile für eine eigene Aussendung."""
    return "%s  Tx      %4d %-3s %s" % (zeit, int(df), kurz(mode), msg)

# Standardfrequenzen aus WSJT-X (models/FrequencyList.cpp, IARU Region 1), je Betriebsart und Band (Hz)
try:
    import json as _json
    FREQ = _json.load(open(os.path.join(HIER, "modi_freq.json"), encoding="utf-8"))
except (OSError, ValueError):
    FREQ = {}


def frequenz(mode, band):
    """Dial-Frequenz für Betriebsart und Band oder None: aus den Arbeitsfrequenzen (Einstellungen → Frequenzen),
    solange dort nichts geändert ist, die Standardfrequenz wie bisher."""
    vorgabe = (FREQ.get(mode) or {}).get(band) or (FREQ.get("JT65", {}).get(band) if mode == "JT4" else None)
    try:
        import dxm_frequenzen
        return dxm_frequenzen.waehlen(mode, band, vorgabe)
    except Exception:
        return vorgabe


def info(mode):
    return MODI.get(mode, MODI["FT8"])


def bandbreite(mode, periode=15.0):
    """Breite des Signals in Hz (für „Freie Stelle suchen“): acht Töne; JS8 je nach Geschwindigkeit."""
    if mode == "JS8":
        return {15.0: 50, 10.0: 80, 6.0: 160, 30.0: 25}.get(float(periode or 15.0), 50)
    return 50


def signaldauer(mode, periode):
    """Länge des Sendesignals in Sekunden (wie WSJT-X)."""
    if mode in ("FT8", "LQ8"):
        return 79 * 1920 / 12000.0
    if mode == "JS8":
        import dxm_js8
        return 79 * dxm_js8.tempo(periode)["nsps"] / 12000.0
    if mode == "FT4":
        return 105 * 576 / 12000.0
    if mode == "FT2":
        return 105 * 288 / 12000.0
    if mode in ("FST4", "FST4W"):
        nsps = {15: 720, 30: 1680, 60: 3888, 120: 8200, 300: 21504, 900: 66560, 1800: 134400}.get(int(periode), 3888)
        return 162 * nsps / 12000.0
    if mode == "Q65":
        nsps = {15: 1800, 30: 3600, 60: 7200, 120: 16000, 300: 41472}.get(int(periode), 7200)
        return 85 * nsps / 12000.0
    if mode == "JT65":
        return 126 * 4096 / 11025.0
    if mode == "JT9":
        return 85 * 6912 / 12000.0
    if mode == "JT4":
        return 206 * 2520 / 11025.0
    if mode == "WSPR":
        return 162 * 8192 / 12000.0
    if mode == "MSK144":
        return periode - 0.5
    return periode - 1


def ton_start(mode, periode):
    """Wann der Ton in der Periode beginnt (Modulator.cpp delay_ms)."""
    if mode == "FST4" and int(periode) == 15:
        return 0.5
    if mode == "Q65" and int(periode) <= 30:
        return 0.5
    if mode == "JS8":
        import dxm_js8
        return dxm_js8.tempo(periode)["start"]
    return info(mode)["start"]


def decode_nach(mode, periode):
    """Sekunden nach Periodenbeginn, ab denen decodiert wird: kurz nach Signalende, damit die Antwort
    noch in die nächste Periode passt."""
    if mode in ("FT8", "LQ8"):
        return 14.3
    if mode == "JS8":
        # Normal im selben Augenblick wie FT8 und LQ8 (eine Aufnahme für alle drei); die anderen kurz vor Periodenende
        return 14.3 if float(periode) == 15.0 else float(periode) - 0.4
    if mode == "FT2":
        return 3.3                      # Signal endet bei 3,02 s; Antwort muss in die nächste Periode passen
    return min(periode - 0.25, ton_start(mode, periode) + signaldauer(mode, periode) + 0.6)


# ---------------------------------------------------------------------------
# Decoder finden
# ---------------------------------------------------------------------------
def _ws_bin_ordner():
    kand = []
    for basis in (r"C:\WS", r"C:\WSJT", r"C:\Program Files\WSJT-X", r"C:\Program Files (x86)\WSJT-X"):
        kand += sorted(glob.glob(os.path.join(basis, "*", "bin")), reverse=True)
        kand.append(os.path.join(basis, "bin"))
    if sys.platform == "darwin":            # macOS: jt9/wsprd liegen im Programmpaket (wsjtx.app/Contents/MacOS)
        for basis in ("/Applications", os.path.expanduser("~/Applications")):
            for muster in ("wsjtx*.app", "WSJT-X*.app", "WSJTX*.app", "WS*.app"):
                kand += sorted(glob.glob(os.path.join(basis, muster, "Contents", "MacOS")), reverse=True)
    return list(dict.fromkeys(k for k in kand if os.path.isdir(k)))


def programm(name):
    """Pfad zu jt9 / wsprd: eigener Ordner decoder, dann WS/WSJT-X-Installation, dann PATH."""
    if os.environ.get("DXM_" + name.upper()):
        return os.environ["DXM_" + name.upper()]
    exe = name + (".exe" if os.name == "nt" else "")
    for ordner in [os.path.join(HIER, "decoder")] + _ws_bin_ordner():
        p = os.path.join(ordner, exe)
        if os.path.isfile(p):
            return p
    return shutil.which(name) or ""


def lq_exe():
    return programm("dxm_lq")


def js8_exe():
    return programm("dxm_js8")


def jtty_exe():
    return programm("dxm_jtty")


def decoder_vorhanden(mode):
    if mode == "JTTY":
        return bool(jtty_exe())
    if mode == "FT8" or mode in FREI:
        return True
    if mode == "LQ8":
        return bool(lq_exe())
    if mode == "JS8":
        return bool(js8_exe())
    if mode == "WSPR":
        return bool(programm("wsprd"))
    return bool(programm("jt9"))


def jt9_aufruf(mode, periode, sub, e, wav, ordner):
    """Kommandozeile für jt9 im Dateimodus."""
    m = info(mode)
    args = [programm("jt9")] + m["jt9"] + ["-p", ("%g" % periode), "-d", str(max(1, min(3, int(e.get("tiefe", 3))))),
                                          "-f", str(int(e.get("rx_df", 1500))), "-L", str(int(e.get("fmin", 200))),
                                          "-H", str(int(e.get("fmax", 4000))), "-a", ordner, "-t", ordner]
    if m["sub"]:
        args += ["-b", m["sub"][max(0, min(len(m["sub"]) - 1, int(sub)))]]
    # Frequenz-Toleranz um die Rx-Frequenz (WSJT-X „F Tol“); JT4 decodiert nur dort
    ftol = int(e.get("ftol", 0) or 0) or {"Q65": 50, "JT4": 100, "JT65": 100, "JT9": 100, "MSK144": 100}.get(mode, 0)
    if ftol:
        args += ["-F", str(ftol)]
    if e.get("call"):
        args += ["-c", e["call"]]
    if e.get("grid"):
        args += ["-G", e["grid"][:6]]
    if e.get("dx_call"):
        args += ["-x", e["dx_call"]]
        if e.get("dx_grid"):
            args += ["-g", e["dx_grid"][:6]]
    return args + [wav]


ZEILE = re.compile(r"^\s*(\d{4,6}|\*{4,6})\s+(-?\d+)\s+(-?\d+(?:\.\d+)?)\s+(\d+)\s+(\S{1,2})\s+(.+?)\s*$")


def jt9_zeilen(text):
    """(snr, dt, df, nachricht, zusatz) aus der Ausgabe von jt9."""
    out = []
    for z in text.splitlines():
        if z.startswith("<Decode") or "EOF" in z:
            continue
        m = ZEILE.match(z)
        if not m:
            continue
        rest = m.group(6)
        teile = re.split(r"\s{2,}", rest.strip(), maxsplit=1)
        msg = teile[0].strip()
        zusatz = teile[1].strip() if len(teile) > 1 else ""
        if not msg:
            continue
        out.append((int(m.group(2)), float(m.group(3)), int(m.group(4)), msg, zusatz))
    return out


def wsprd_zeilen(text, dial):
    """wsprd: „hhmm snr dt freqMHz drift nachricht“ → (snr, dt, df, nachricht, zusatz)."""
    out = []
    for z in text.splitlines():
        t = z.split()
        if len(t) < 6 or not t[0].isdigit():
            continue
        try:
            snr, dt, f = int(t[1]), float(t[2]), float(t[3])
        except ValueError:
            continue
        df = int(round(f * 1e6 - dial))
        out.append((snr, dt, df, " ".join(t[5:]), "drift %s" % t[4]))
    return out


# ---------------------------------------------------------------------------
# FT8-Mehrkern-Decoder (MTD) aus WS bzw. WSJT-X 3.x: jt9 -8 -M
# ---------------------------------------------------------------------------
# Vorgaben wie im Menü Decode → Parameters von WS; start 4 („Late“): die ganze Periode auswerten
MTD_VORGABE = {"threads": 0, "zyklen": 3, "rx_empf": 2, "empf": 3, "start": 4, "breit_dx": False, "dupes_aus": True}
_mtd_cache = {}


def jt9_mit_mtd(pfad):
    """Kann dieses jt9 den Mehrkern-Decoder (Schalter -M)? Ältere Versionen (WSJT-X 2.x) können es nicht."""
    if not pfad or not os.path.isfile(pfad):
        return False
    try:
        schluessel = (pfad, os.path.getsize(pfad), os.path.getmtime(pfad))
    except OSError:
        return False
    if schluessel not in _mtd_cache:
        try:
            with open(pfad, "rb") as f:
                _mtd_cache[schluessel] = b"multithreadft8" in f.read()
        except OSError:
            _mtd_cache[schluessel] = False
    return _mtd_cache[schluessel]


def jt9_mtd():
    """Pfad zum ersten jt9 mit Mehrkern-Decoder (eigener Ordner decoder, WS, WSJT-X) oder „“."""
    if os.environ.get("DXM_JT9"):
        return os.environ["DXM_JT9"] if jt9_mit_mtd(os.environ["DXM_JT9"]) else ""
    exe = "jt9" + (".exe" if os.name == "nt" else "")
    for ordner in [os.path.join(HIER, "decoder")] + _ws_bin_ordner():
        p = os.path.join(ordner, exe)
        if jt9_mit_mtd(p):
            return p
    p = shutil.which("jt9") or ""
    return p if jt9_mit_mtd(p) else ""


def allcall7(prog):
    """ALLCALL7.TXT (Rufzeichenliste gegen Fehldecodes) liegt bei WS/WSJT-X neben jt9.exe oder unter share."""
    basis = os.path.dirname(prog)
    for p in (os.path.join(basis, "ALLCALL7.TXT"),
              os.path.join(basis, "..", "share", "wsjtx", "ALLCALL7.TXT"),
              os.path.join(basis, "..", "share", "ALLCALL7.TXT")):
        if os.path.isfile(p):
            return os.path.normpath(p)
    return ""


def ft8_mtd_aufruf(prog, e, wav, ordner, m=None):
    """Kommandozeile für den Mehrkern-Decoder (jt9 -8 -M) im Dateimodus.

    e: Empfangseinstellungen (tiefe, rx_df, fmin, fmax, call, grid, dx_call, dx_grid, ap, fortschritt),
    m: Parameter wie im WS-Menü Decode → Parameters (siehe MTD_VORGABE)."""
    p = dict(MTD_VORGABE)
    p.update(m or {})

    def zahl(k, lo, hi):
        try:
            return str(max(lo, min(hi, int(p.get(k, MTD_VORGABE[k])))))
        except (TypeError, ValueError):
            return str(MTD_VORGABE[k])

    args = [prog, "-8", "-M", "-N", zahl("threads", 0, 12), "-C", zahl("zyklen", 1, 3), "-R", zahl("rx_empf", 1, 3),
            "-E", zahl("empf", 1, 3), "-D", zahl("start", 0, 4),
            "-p", "15", "-d", str(max(1, min(3, int(e.get("tiefe", 3) or 3)))),
            "-f", str(int(e.get("rx_df", 1500))), "-L", str(int(e.get("fmin", 200))), "-H", str(int(e.get("fmax", 4000))),
            "-a", ordner, "-t", ordner, "-e", os.path.dirname(prog)]
    if p.get("dupes_aus", True):
        args.append("-U")
    if not p.get("breit_dx", True):
        args.append("-Z")
    # jt9 dekodiert im Dateimodus immer mit AP. „Enable AP“ aus heißt hier: eigenes Rufzeichen und
    # DX-Rufzeichen nicht übergeben – dann gibt es keine AP-Decodes für diese beiden.
    if int(e.get("ap", 1)):
        call = (e.get("call") or "").strip().upper()
        if call:
            args += ["-c", call[:12]]
            grid = (e.get("grid") or "").strip().upper()
            if len(grid) >= 4:
                args += ["-G", grid[:6]]
        dx = ((e.get("dx_call") or "").split() or [""])[0].upper()
        if dx:
            args += ["-x", dx[:12]]
            dxg = (e.get("dx_grid") or "").strip().upper()
            if len(dxg) >= 4:
                args += ["-g", dxg[:6]]
        args += ["-Q", str(max(0, min(5, int(e.get("fortschritt", 0) or 0))))]
    return args + [wav]


def ft8_mtd_zeilen(text):
    """Ausgabe von jt9 -8 (-M): „hhmmss snr  dt freq ~  Nachricht(37 Zeichen) aN“.

    → (snr, dt, df, nachricht, ap, unsicher). ap: Nummer der AP-Art (a1 … a9) oder 0;
    unsicher: AP-Decode mit geringer Güte (jt9 setzt dann „?“ an Stelle 37 der Nachricht)."""
    out = []
    for z in text.splitlines():
        z = z.rstrip("\r\n")
        m = ZEILE.match(z)
        if not m or m.group(5) != "~":
            continue
        rest = z[m.start(6):]
        msg37, annot = rest[:37], rest[37:].strip()
        if len(rest) < 37:
            msg37, annot = rest, ""
        unsicher = msg37.endswith("?") and len(msg37) >= 37
        msg = " ".join((msg37[:36] if unsicher else msg37).split())
        if not msg:
            continue
        ap = int(annot[1]) if len(annot) == 2 and annot[0] == "a" and annot[1].isdigit() else 0
        out.append((int(m.group(2)), float(m.group(3)), int(m.group(4)), msg, ap, unsicher))
    return out


# ---------------------------------------------------------------------------
# Senden
# ---------------------------------------------------------------------------
def tx_exe():
    if os.environ.get("DXM_TXEXE"):
        return os.environ["DXM_TXEXE"]
    for name in ("dxm_tx", "dxm_ft8tx"):
        p = os.path.join(HIER, "decoder", name + (".exe" if os.name == "nt" else ""))
        if os.path.isfile(p):
            return p
    return ""
