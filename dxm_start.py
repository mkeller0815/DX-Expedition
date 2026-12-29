# -*- coding: utf-8 -*-
"""Startprüfung: Warum startet DX Expedition auf diesem Rechner nicht?

Aufruf über „Start pruefen.bat“, am Ende von „Installieren.bat“ oder vom Programmstart selbst, wenn das Programm
gleich wieder endet. Geprüft wird Schritt für Schritt, jeder Schritt in einem eigenen Prozess: Stürzt einer hart ab,
läuft die Prüfung weiter und weiß, wo es war. Das Ergebnis steht in EINER Textdatei, die man dort speichert, wo man
möchte (Vorschlag: Desktop):

  DX-Expedition-Startbericht.txt

Verschickt wird nichts. Kennwörter, Schlüssel und der Name des Windows-Kontos stehen nicht darin.
Fehlende oder beschädigte Bibliotheken und Programmdateien holt die Prüfung auf Wunsch neu (Knopf „Reparieren“).
Stürzt das Programm später im Betrieb ab, erscheint dasselbe Fenster mit einem Absturzbericht.
Diese Datei braucht nur Python selbst (kein PyQt5, kein numpy) und keine anderen Programmteile."""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import shutil
import tempfile
import threading
import time
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
BERICHT = "DX-Expedition-Startbericht.txt"
STARTDATEIEN = ("DX Expedition.pyw", "WSJT-X DX Expedition.pyw")
NOETIG = ("version.py", "dxmonitor.py", "cty.dat", "ui", "widgets", "i18n", "decoder")
MINDESTENS = (3, 8)
WINDOWS = os.name == "nt"
WARTEN = 25                         # s: so lange wird der echte Programmstart beobachtet
PROJEKTE = ("Amateurfunk-Gruppe/DX-Expedition", "Amateurfunk-Gruppe/WSJT-X-DX-Expedition")
QT_UMGEBUNG = ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH")     # von anderen Qt-Programmen gesetzt: Qt sucht dann falsch

ABSTURZCODES = {
    0xC0000005: "Zugriffsverletzung (harter Absturz in einer Bibliothek)",
    0xC0000409: "Qt oder eine Bibliothek hat das Programm abgebrochen",
    0xC0000135: "eine DLL fehlt",
    0xC0000139: "eine DLL passt nicht zur anderen (falsche Version)",
    0xC000007B: "32-Bit- und 64-Bit-Dateien gemischt",
    0xC000001D: "der Prozessor kennt einen Befehl nicht",
    0xC0000142: "eine DLL ließ sich nicht starten",
    3: "abgebrochen (abort)",
}


def geheim_weg(text):
    """Kennwörter, Schlüssel und den Kontonamen aus einem Text nehmen."""
    w = r"password|passwd|passwort|kennwort|pwd|pw|api_key|apikey|key|token|secret|seed"
    text = re.sub(r"(?i)\b(" + w + r")=([^&\s\"'<>]+)", r"\1=***", text)
    text = re.sub(r"(?i)([\"'](?:" + w + r")[\"']\s*:\s*[\"'])[^\"']*", r"\1***", text)
    text = re.sub(r"(?:dpapi|b64):[A-Za-z0-9+/=_-]+", "***", text)
    text = re.sub(r"(https?://)[^/\s@]+@", r"\1***@", text)
    heim = os.path.basename(os.path.expanduser("~"))
    if len(heim) > 1 and heim.lower() not in ("root", "home", "users"):
        text = re.sub(r"(?i)([\\/]+Users[\\/]+|/home/)" + re.escape(heim), lambda m: m.group(1) + "…", text)
    text = re.sub(r"(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/\r\n\"'<>|:*?]+(?=[\\/])", lambda m: m.group(1) + "…", text)
    return re.sub(r"(/home/)[^/\s\"']+", r"\1…", text)


def code_text(rc):
    if rc is None:
        return "läuft"
    if rc < 0 and not WINDOWS:
        return "durch Signal %d beendet (harter Absturz)" % -rc
    u = rc & 0xFFFFFFFF
    name = ABSTURZCODES.get(u)
    return ("0x%08X" % u if u > 255 else str(rc)) + (" – " + name if name else "")


def umgebung(**mehr):
    e = dict(os.environ)
    if WINDOWS:
        for n in QT_UMGEBUNG:
            e.pop(n, None)
    e["PYTHONIOENCODING"] = "utf-8"
    e["PYTHONFAULTHANDLER"] = "1"
    e.update(mehr)
    return e


def _drucken(text):
    if sys.stdout is not None:
        print(text)
        sys.stdout.flush()


def daten_ordner():
    wurzel = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    neu, alt = os.path.join(wurzel, "DX Expedition"), os.path.join(wurzel, "WSJT-X DX Expedition")
    return alt if not os.path.isdir(neu) and os.path.isdir(alt) else neu


def desktop():
    if WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                p = os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0])
            if os.path.isdir(p):
                return p
        except Exception:
            pass
    p = os.path.join(os.path.expanduser("~"), "Desktop")
    return p if os.path.isdir(p) else os.path.expanduser("~")


def dateiende(pfad, zeichen):
    try:
        with open(pfad, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - zeichen))
            return f.read().decode("utf-8", "replace").strip()
    except OSError:
        return ""


def lauf(befehl, zeit=60, env=None):
    """Befehl ausführen: (Rückgabewert oder None bei Zeitüberschreitung, Ausgabe)."""
    if getattr(sys, "frozen", False) and befehl and befehl[0] == sys.executable:
        return -1, "(fertige App: kein eigenes Python)"   # sys.executable ist dort die App – sie startete sich selbst
    try:
        x = subprocess.run(befehl, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=HIER,
                           timeout=zeit, env=env or umgebung(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return x.returncode, x.stdout.decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired as e:
        return None, ((e.stdout or b"").decode("utf-8", "replace") + "\n(keine Antwort nach %d s)" % zeit).strip()
    except OSError as e:
        return -1, str(e)


# ---------------------------------------------------------------------------
# Fenster eines Prozesses (Windows)
# ---------------------------------------------------------------------------
def fenster_von(pid):
    """[(Klasse, Titel, Text der Unterfenster)] der sichtbaren Fenster des Prozesses; None = nicht feststellbar."""
    if not WINDOWS:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32")
        art = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.argtypes = [art, wintypes.LPARAM]
        u.EnumChildWindows.argtypes = [wintypes.HWND, art, wintypes.LPARAM]
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.GetClassNameW.argtypes = u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        aus = []

        def lesen(funktion, h):
            b = ctypes.create_unicode_buffer(4000)
            funktion(h, b, 4000)
            return b.value

        def eins(h, _):
            p = wintypes.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and u.IsWindowVisible(h):
                klasse, texte = lesen(u.GetClassNameW, h), []
                if klasse == "#32770":              # Meldungsfenster von Windows: was steht darin?
                    def kind(k, _):
                        texte.append(lesen(u.GetWindowTextW, k))
                        return True
                    u.EnumChildWindows(h, art(kind), 0)
                aus.append((klasse, lesen(u.GetWindowTextW, h), "\n".join(t for t in texte if t)))
            return True

        u.EnumWindows(art(eins), 0)
        return aus
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Die Prüfschritte
# ---------------------------------------------------------------------------
def version_hier():
    try:
        with open(os.path.join(HIER, "version.py"), encoding="utf-8") as f:
            return re.search(r'VERSION\s*=\s*"([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError, ValueError):
        return ""


def _zahlen(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def _netz(url, zeit=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "DX-Expedition-Startpruefung"}), timeout=zeit) as r:
        return r.read()


def _abdruck(daten):
    return hashlib.sha1(b"blob %d\0" % len(daten) + daten).hexdigest()


class Dateien:
    """Programmdateien mit dem Stand bei GitHub vergleichen und abweichende neu holen."""
    def __init__(self):
        self.text = ""                      # Ergebnis in Worten
        self.fehlt, self.anders = [], []    # Pfade im Projekt
        self.abdruck = {}
        self.version = self.raw = ""

    def vergleichen(self):
        letzter = None
        for projekt in PROJEKTE:
            try:
                stand = json.loads(_netz("https://api.github.com/repos/%s/commits/main" % projekt).decode("utf-8"))["sha"]
                baum = json.loads(_netz("https://api.github.com/repos/%s/git/trees/%s?recursive=1" % (projekt, stand)).decode("utf-8"))
                self.raw = "https://raw.githubusercontent.com/%s/%s/" % (projekt, stand)
                self.version = re.search(r'VERSION\s*=\s*"([^"]+)"', _netz(self.raw + "version.py").decode("utf-8")).group(1)
                break
            except Exception as e:
                letzter = e
        else:
            self.text = "Vergleich mit GitHub nicht möglich: %s" % letzter
            return False
        self.abdruck = {b["path"]: b["sha"] for b in baum["tree"] if b["type"] == "blob"}
        for pfad, sha in self.abdruck.items():
            if not self._erlaubt(pfad):
                continue
            try:
                with open(os.path.join(HIER, *pfad.split("/")), "rb") as f:
                    d = f.read()
            except OSError:
                self.fehlt.append(pfad)
                continue
            # Zeilenenden dürfen abweichen (Windows/GitHub)
            lf = d.replace(b"\r\n", b"\n")
            if sha not in (_abdruck(d), _abdruck(lf), _abdruck(lf.replace(b"\n", b"\r\n"))):
                self.anders.append(pfad)
        hier = version_hier()
        self.neuer_hier = bool(hier) and _zahlen(hier) > _zahlen(self.version)
        self.text = "Fassung hier: v%s, bei GitHub: v%s · fehlend: %d, abweichend: %d" % (
            hier or "?", self.version, len(self.fehlt), len(self.anders))
        namen = self.fehlt + self.anders
        if namen:
            self.text += "\n" + "\n".join(namen[:40]) + ("\n… und %d weitere" % (len(namen) - 40) if len(namen) > 40 else "")
        return True

    @staticmethod
    def _erlaubt(pfad):
        teile = pfad.split("/")
        return ".." not in teile and "" not in teile and ":" not in pfad and "\\" not in pfad

    def noetig(self):
        """Lohnt sich das Nachholen? Ist die Fassung hier neuer als die bei GitHub, würde es zurückdrehen."""
        return bool(self.fehlt or self.anders) and not self.neuer_hier

    def holen(self, melden):
        """Erst alles laden und nachrechnen, dann ersetzen; die bisherigen Dateien kommen in die Sicherung."""
        namen = self.fehlt + self.anders
        lager = tempfile.mkdtemp(prefix="dxe_")
        try:
            for i, pfad in enumerate(namen):
                if i % 10 == 0:
                    melden("  … Datei %d von %d" % (i + 1, len(namen)))
                d = _netz(self.raw + urllib.request.quote(pfad), 120)
                if _abdruck(d) != self.abdruck[pfad]:
                    raise ValueError("%s kam beschädigt an" % pfad)
                with open(os.path.join(lager, str(i)), "wb") as f:
                    f.write(d)
            sicherung = os.path.join(HIER, "_update_sicherung", "Reparatur " + time.strftime("%Y-%m-%d %H-%M-%S"))
            for i, pfad in enumerate(namen):
                ziel = os.path.join(HIER, *pfad.split("/"))
                os.makedirs(os.path.dirname(ziel), exist_ok=True)
                if os.path.isfile(ziel):
                    alt = os.path.join(sicherung, *pfad.split("/"))
                    os.makedirs(os.path.dirname(alt), exist_ok=True)
                    shutil.copy2(ziel, alt)
                shutil.copyfile(os.path.join(lager, str(i)), ziel + ".neu")
                os.replace(ziel + ".neu", ziel)
            return "%d Programmdateien neu geholt (v%s)." % (len(namen), self.version)
        except Exception as e:
            return "Programmdateien ließen sich nicht holen: %s" % e
        finally:
            shutil.rmtree(lager, ignore_errors=True)


class Pruefung:
    def __init__(self, melden=None):
        self.melden = melden or _drucken
        self.dateien = None                 # Dateien-Vergleich, wenn etwas am Programm selbst nicht stimmt
        self.schritte = []                  # [(gut?, Name, Einzelheiten)]
        self.ursachen = []                  # [(was, Abhilfe)]
        self.reparieren = None              # Pakete, die neu installiert werden sollten

    def schritt(self, gut, name, text=""):
        self.schritte.append((gut, name, text))
        self.melden("  [%s] %s" % ("ok" if gut else "FEHLER", name))
        return gut

    def ursache(self, was, abhilfe):
        if (was, abhilfe) not in self.ursachen:
            self.ursachen.append((was, abhilfe))

    def python(self):
        v = sys.version_info
        bit = 64 if sys.maxsize > 2 ** 32 else 32
        self.schritt(v[:2] >= MINDESTENS, "Python %s (%d Bit)" % (platform.python_version(), bit), sys.executable)
        if v[:2] < MINDESTENS:
            self.ursache("Python %s ist zu alt, nötig ist mindestens %d.%d." % ((platform.python_version(),) + MINDESTENS),
                         "Python 3.12 von https://www.python.org/downloads/ installieren, danach Installieren.bat starten.")

    def ordner(self):
        gut = True
        fehlt = [n for n in NOETIG if not os.path.exists(os.path.join(HIER, n))]
        self.start = next((os.path.join(HIER, n) for n in STARTDATEIEN if os.path.isfile(os.path.join(HIER, n))), None)
        if self.start is None:
            fehlt.append(STARTDATEIEN[0])
        if fehlt:
            gut = False
            self.ursache("Im Programmordner fehlt: " + ", ".join(fehlt),
                         "Die ZIP-Datei von GitHub vollständig in einen eigenen Ordner entpacken (nicht aus dem geöffneten ZIP "
                         "heraus starten) und dort Installieren.bat starten.")
        probe = os.path.join(HIER, "_schreibprobe.tmp")
        try:
            with open(probe, "w") as f:
                f.write("x")
            os.remove(probe)
        except OSError as e:
            fehlt.append("Schreiben im Ordner nicht möglich: %s" % e)
        self.schritt(gut, "Programmordner vollständig", HIER + ("\n" + "\n".join(fehlt) if fehlt else ""))
        return gut

    def code(self, name, code, zeit=60, **env):
        rc, aus = lauf([sys.executable, "-X", "faulthandler", "-c", "import sys; sys.path.insert(0, %r)\n%s" % (HIER, code)],
                       zeit, umgebung(**env))
        gut = rc == 0
        self.schritt(gut, name, aus if gut else "Ergebnis: %s\n%s" % (code_text(rc), aus))
        return gut, rc, aus

    def bibliotheken(self):
        gut = True
        for name, mod in (("Qt-Bibliothek (PyQt5)", "PyQt5.QtCore"), ("Qt-Fenster", "PyQt5.QtWidgets"),
                          ("Qt-Netzwerk", "PyQt5.QtNetwork"), ("Qt-Baupläne", "PyQt5.uic"), ("numpy", "numpy")):
            zeige = "print(numpy.__version__)" if mod == "numpy" else \
                "print(PyQt5.QtCore.PYQT_VERSION_STR, 'Qt', PyQt5.QtCore.QT_VERSION_STR)" if mod == "PyQt5.QtCore" else ""
            if not gut and mod.startswith("PyQt5"):
                continue                    # die übrigen Qt-Teile scheitern aus demselben Grund
            ok, rc, aus = self.code(name + " lässt sich laden", "import %s\n%s" % (mod, zeige))
            if ok:
                continue
            gut = False
            paket = "numpy" if mod == "numpy" else "PyQt5"
            if "baseline" in aus.lower() or (rc or 0) & 0xFFFFFFFF == 0xC000001D:
                self.ursache("Die neueste Fassung von %s läuft auf diesem Prozessor nicht." % paket,
                             "Eine ältere Fassung installieren (bietet diese Prüfung an).")
                self.reparieren = ["numpy<2.4"] if paket == "numpy" else ["PyQt5"]
            elif "No module named" in aus:
                self.ursache("%s ist für dieses Python nicht installiert (oder für ein anderes Python auf dem Rechner)." % paket,
                             "Jetzt installieren (bietet diese Prüfung an) oder Installieren.bat starten.")
                self.reparieren = (self.reparieren or []) + [paket]
            else:
                self.ursache("%s ist installiert, lässt sich aber nicht laden." % paket,
                             "Neu installieren (bietet diese Prüfung an). Hilft das nicht, fehlt meist die Microsoft-Laufzeit: "
                             "https://aka.ms/vs/17/release/vc_redist.x64.exe")
                self.reparieren = (self.reparieren or []) + [paket]
        return gut

    def fenster(self):
        code = "from PyQt5.QtWidgets import QApplication, QLabel\na = QApplication(['x'])\nw = QLabel('x')\nw.show()\n" \
               "a.processEvents()\nprint(a.platformName())"
        gut, rc, aus = self.code("Qt kann ein Fenster öffnen", code)
        if not gut:
            _rc, mehr = lauf([sys.executable, "-c", code], 60, umgebung(QT_DEBUG_PLUGINS="1"))
            self.schritte[-1] = (False, self.schritte[-1][1], self.schritte[-1][2] + "\n--- ausführlich ---\n" + mehr[-6000:])
            self.ursache("Qt startet, kann aber kein Fenster öffnen%s." % (" (Plattform-Plugin)" if "plugin" in aus.lower() else ""),
                         "PyQt5 neu installieren (bietet diese Prüfung an). Hilft das nicht: Grafiktreiber aktualisieren.")
            self.reparieren = ["PyQt5"]
        return gut

    def programm_laden(self):
        gut, rc, aus = self.code("Programmteile lassen sich laden", "import dxmonitor\nprint('v' + dxmonitor.VERSION)", 90)
        if not gut:
            m = re.search(r"No module named '([^']+)'", aus)
            if m:
                self.ursache("Es fehlt der Programmteil „%s“." % m.group(1),
                             "Den Programmordner neu und vollständig von GitHub entpacken.")
            else:
                self.ursache("Beim Laden des Programms tritt ein Fehler auf.", "Den Startbericht schicken – darin steht, wo.")
        return gut

    def programm_starten(self):
        """Der echte Start, so wie beim Doppelklick. Läuft das Programm, bleibt es offen."""
        self.melden("  … DX Expedition wird gestartet (bis zu %d s) …" % WARTEN)
        exe = sys.executable
        if WINDOWS:
            w = os.path.join(os.path.dirname(exe), "pythonw.exe")
            exe = w if os.path.isfile(w) else exe
        aus_datei = os.path.join(tempfile.gettempdir(), "DX-Expedition-Startprobe.txt")
        with open(aus_datei, "wb") as f:
            p = subprocess.Popen([exe, self.start, "--direkt"], cwd=HIER, stdin=subprocess.DEVNULL, stdout=f, stderr=f,
                                 env=umgebung())
        ende = time.time() + WARTEN
        fenster, dialog = None, ""
        while time.time() < ende and p.poll() is None:
            time.sleep(0.5)
            fenster = fenster_von(p.pid)
            dialog = "\n".join(t for k, _, t in fenster or [] if k == "#32770" and t)
            if dialog or (WINDOWS and fenster and time.time() > ende - WARTEN + 12):
                break
        rc = p.poll()
        aus = dateiende(aus_datei, 20000)
        if rc is not None:
            gut = rc == 0
            text = "Programm endete von selbst, Ergebnis: %s\n%s" % (code_text(rc), aus)
            if gut:
                text = "Programm wurde während der Prüfung geschlossen."
        elif dialog:
            gut, text = False, "Fehlermeldung des Programms:\n%s\n%s" % (dialog, aus)
        elif fenster == []:
            gut, text = False, "Das Programm läuft, zeigt aber kein Fenster.\n" + aus
        else:
            gut, text = True, "läuft, Fenster: " + ", ".join(t for _, t, _ in fenster or [] if t) if fenster else "läuft"
        self.schritt(gut, "DX Expedition startet und bleibt offen", text)
        if not gut:
            self.ursache("DX Expedition %s." % ("läuft, zeigt aber kein Fenster" if fenster == [] and rc is None else
                                                "bricht beim Start ab"),
                         "Den Startbericht schicken – darin steht, an welcher Stelle.")
        return gut

    def alles(self):
        self.python()
        if not self.schritte[-1][0]:
            return False
        programm_gut = self.ordner()
        if programm_gut:
            if not (self.bibliotheken() and self.fenster()):
                return False
            programm_gut = self.programm_laden() and self.programm_starten()
        if not programm_gut:
            self.melden("  … Programmdateien werden mit GitHub verglichen …")
            self.dateien = d = Dateien()
            if d.vergleichen():
                self.schritt(not (d.fehlt or d.anders), "Programmdateien wie bei GitHub", d.text)
                if d.noetig():
                    self.ursache("%d Programmdateien fehlen oder weichen von GitHub ab." % len(d.fehlt + d.anders),
                                 "Neu holen (bietet diese Prüfung an). Die bisherigen Dateien kommen in „_update_sicherung“.")
            else:
                self.schritt(False, "Programmdateien wie bei GitHub", d.text)
        return self.gut()

    def reparierbar(self):
        """Was der Knopf „Reparieren“ tun würde, in Worten; leer = nichts."""
        aus = []
        if self.reparieren:
            aus.append("Bibliotheken neu installieren: " + ", ".join(sorted(set(self.reparieren))))
        if self.dateien is not None and self.dateien.noetig():
            aus.append("%d Programmdateien von GitHub holen (v%s)" % (len(self.dateien.fehlt + self.dateien.anders), self.dateien.version))
        return aus

    def reparatur(self):
        aus = ["Vor der Reparatur: " + "; ".join(u[0] for u in self.ursachen)]
        if self.reparieren:
            namen = [x for k in sorted(set(self.reparieren)) for x in ((k, "PyQt5-Qt5", "PyQt5-sip") if k == "PyQt5" else (k,))]
            self.melden("  Installiere %s – das dauert ein paar Minuten …" % ", ".join(namen))
            rc, t = lauf([sys.executable, "-m", "pip", "install", "--user", "--force-reinstall", "--no-cache-dir",
                          "--disable-pip-version-check"] + namen, 900)
            aus += [", ".join(namen), "Ergebnis: " + code_text(rc), t[-5000:]]
            self.melden("  Bibliotheken: " + ("installiert" if rc == 0 else "Installation fehlgeschlagen"))
        if self.dateien is not None and self.dateien.noetig():
            t = self.dateien.holen(self.melden)
            aus.append(t)
            self.melden("  " + t)
        return "\n".join(aus)

    def gut(self):
        return all(s[0] for s in self.schritte)


# ---------------------------------------------------------------------------
# Bericht
# ---------------------------------------------------------------------------
def windows_text():
    if not WINDOWS:
        return platform.platform()
    v = sys.getwindowsversion()
    return "Windows %s, Build %d, %s" % ("11" if v.build >= 22000 else v.major, v.build,
                                         os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE"))


def bericht_text(p, extra="", absturz=None):
    """p: Pruefung oder None (Absturz im Betrieb, dann steht in „absturz“, was bekannt ist)."""
    z = ["DX Expedition – " + ("Startbericht" if p else "Absturzbericht"), time.strftime("%d.%m.%Y %H:%M"), ""]
    z.append("Programm: v" + (version_hier() or "?"))
    z += ["System:   " + windows_text(), "Prozessor: " + (os.environ.get("PROCESSOR_IDENTIFIER") or platform.processor() or "?"), ""]
    if absturz:
        z += ["ABSTURZ: " + absturz]
    if p:
        z.append("ERGEBNIS: " + ("alles in Ordnung" if p.gut() else "Fehler gefunden"))
        for was, abhilfe in p.ursachen:
            z += ["  Ursache: " + was, "  Abhilfe: " + abhilfe]
        z += ["", "PRÜFSCHRITTE"]
        for gut, name, text in p.schritte:
            z.append("[%s] %s" % ("ok" if gut else "FEHLER", name))
            z += ["       " + t for t in text.splitlines()]
    if extra:
        z += ["", "REPARATUR", extra]

    def abschnitt(titel, text):
        z.extend(["", titel, "-" * len(titel), text or "(nichts)"])

    # nur, was das Programm braucht – was sonst auf dem Rechner installiert ist, geht niemanden etwas an
    pakete = lauf([sys.executable, "-m", "pip", "list", "--disable-pip-version-check"])[1].splitlines()
    abschnitt("Installierte Pakete (nur die für das Programm)",
              "\n".join(x for x in pakete if x.lower().startswith(("pyqt", "numpy", "pip "))) or "\n".join(pakete[-3:]))
    if WINDOWS:
        abschnitt("Alle Python auf dem Rechner", lauf(["py", "-0p"])[1])
        # was Windows selbst über den Absturz weiß (welche DLL)
        frage = "*[System[Provider[@Name='Application Error'] and TimeCreated[timediff(@SystemTime) <= 604800000]]]"
        rc, t = lauf(["wevtutil", "qe", "Application", "/c:40", "/rd:true", "/f:text", "/q:" + frage])
        bloecke = [b for b in re.split(r"(?m)^(?=Event\[)", t) if "python" in b.lower()][:3]
        abschnitt("Abstürze von Python laut Windows (7 Tage)", "\n".join(bloecke))
    abschnitt("Umgebung", "\n".join("%s=%s" % (k, v) for k, v in sorted(os.environ.items())
                                    if k.upper().startswith(("QT_", "PYTHON", "QML"))))
    d = daten_ordner()
    for name, menge in (("DX-Expedition-Start.txt", 6000), ("DX-Expedition-Absturz.txt", 8000), ("DX-Expedition.log", 12000)):
        abschnitt(name + " (Ende)", dateiende(os.path.join(d, name), menge))
    return geheim_weg("\n".join(z)) + "\n"


def bericht_schreiben(text, name=BERICHT):
    """Ohne Fenster: auf den Desktop, ersatzweise in den Programmordner."""
    for ordner in (desktop(), HIER, tempfile.gettempdir()):
        pfad = os.path.join(ordner, name)
        try:
            datei_schreiben(pfad, text)
            return pfad
        except OSError:
            continue
    return ""


def datei_schreiben(pfad, text):
    with open(pfad, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(text)


# ---------------------------------------------------------------------------
# Das Fenster (tkinter gehört zu Python; fehlt es, geht alles im Konsolenfenster)
# ---------------------------------------------------------------------------
def reparieren_bis_gut(p, melden=None, extra=""):
    """Reparieren und erneut prüfen, höchstens fünfmal und nie zweimal dasselbe: (letzte Prüfung, was getan wurde)."""
    getan = set()
    for _ in range(5):
        was = "|".join(p.reparierbar())
        if not was or was in getan:
            break
        getan.add(was)
        extra = (extra + "\n" + p.reparatur()).strip()
        p.melden("\nPrüfe noch einmal:")
        p = Pruefung(melden)
        p.alles()
    return p, extra


class Fenster:
    """absturz: None = Startprüfung, sonst der Text zum Absturz im Betrieb."""
    def __init__(self, absturz=None, vorspann=""):
        import queue
        import tkinter as tk
        from tkinter import ttk
        self.absturz, self.post = absturz, queue.Queue()
        self.pruefung, self.bericht, self.ergebnis, self.extra = None, "", 1, ""
        self.neu_starten = self.beschaeftigt = False
        self.w = w = tk.Tk()
        w.title("DX Expedition – " + ("Absturz" if absturz else "Startprüfung"))
        try:
            w.iconbitmap(os.path.join(HIER, "dxmonitor.ico"))
        except Exception:
            pass
        w.geometry("760x520")
        w.minsize(620, 380)
        self.kopf = ttk.Label(w, font=("Segoe UI", 13, "bold"), wraplength=720, justify="left")
        self.kopf.pack(fill="x", padx=14, pady=(12, 4))
        leiste = ttk.Frame(w)
        leiste.pack(side="bottom", fill="x", padx=14, pady=12)
        self.k_reparieren = ttk.Button(leiste, text="Reparieren", command=self.reparieren)
        self.k_neu = ttk.Button(leiste, text="Neu starten" if absturz else "Noch einmal prüfen", command=self.noch_einmal)
        self.k_speichern = ttk.Button(leiste, text="Bericht speichern …", command=self.speichern)
        self.k_zu = ttk.Button(leiste, text="Schließen", command=self.schliessen)
        for k in (self.k_speichern, self.k_reparieren, self.k_neu):
            k.pack(side="left", padx=(0, 8))
        self.k_zu.pack(side="right")
        rahmen = ttk.Frame(w)
        rahmen.pack(fill="both", expand=True, padx=14)
        self.feld = tk.Text(rahmen, wrap="word", font=("Segoe UI", 10), state="disabled")
        rolle = ttk.Scrollbar(rahmen, command=self.feld.yview)
        self.feld.configure(yscrollcommand=rolle.set)
        rolle.pack(side="right", fill="y")
        self.feld.pack(side="left", fill="both", expand=True)
        w.protocol("WM_DELETE_WINDOW", self.schliessen)
        if absturz:
            self.kopf["text"] = "DX Expedition ist abgestürzt."
            self.zeile("%s\n\nDer Bericht hilft, den Fehler zu finden. Er enthält das Ende des Protokolls, aber keine Kennwörter. "
                       "Verschickt wird nichts.\n" % absturz)
            self.arbeite(self._absturz_lauf)
        else:
            if vorspann:
                self.zeile(vorspann + "\n")
            self.arbeite(self._pruef_lauf)
        self.wecker = w.after(100, self._post_lesen)
        w.after(200, w.lift)

    def zeile(self, text):
        self.feld.configure(state="normal")
        self.feld.insert("end", text + "\n")
        self.feld.see("end")
        self.feld.configure(state="disabled")

    def arbeite(self, was):
        self.beschaeftigt = True
        for k in (self.k_reparieren, self.k_speichern) + (() if self.absturz else (self.k_neu,)):
            k.state(["disabled"])
        if not self.absturz:
            self.kopf["text"] = "Die Startprüfung läuft …"

        def lauf_():
            try:
                was()
            except Exception as e:
                self.post.put(("text", "  Fehler in der Prüfung selbst: %s: %s" % (type(e).__name__, e)))
            self.post.put(("fertig", ""))
        threading.Thread(target=lauf_, daemon=True).start()

    def _melden(self, text):
        self.post.put(("text", text))

    def _absturz_lauf(self):
        self.bericht = bericht_text(None, absturz=self.absturz)

    def _pruef_lauf(self):
        self.pruefung = Pruefung(self._melden)
        self.pruefung.alles()
        self._melden("  … Bericht wird zusammengestellt …")
        self.bericht = bericht_text(self.pruefung, self.extra)

    def _reparatur_lauf(self):
        # manches zeigt sich erst, wenn das Vorige in Ordnung ist: weiter, solange etwas Neues zu reparieren ist
        self.pruefung, self.extra = reparieren_bis_gut(self.pruefung, self._melden, self.extra)
        self._melden("  … Bericht wird zusammengestellt …")
        self.bericht = bericht_text(self.pruefung, self.extra)

    def _post_lesen(self):
        while not self.post.empty():
            art, text = self.post.get()
            if art == "text":
                self.zeile(text)
            else:
                self._fertig()
        self.wecker = self.w.after(100, self._post_lesen)

    def _fertig(self):
        self.beschaeftigt = False
        if self.bericht:
            self.k_speichern.state(["!disabled"])
        if self.absturz:
            return
        self.k_neu.state(["!disabled"])
        p = self.pruefung
        if p is None:
            return
        self.ergebnis = 0 if p.gut() else 1
        if p.gut():
            self.kopf["text"] = "Alles in Ordnung: DX Expedition läuft."
            return
        self.kopf["text"] = "DX Expedition startet nicht. Die Ursache steht unten."
        for was, abhilfe in p.ursachen:
            self.zeile("\nUrsache: %s\nAbhilfe: %s" % (was, abhilfe))
        if p.reparierbar():
            self.k_reparieren.state(["!disabled"])
            self.zeile("\n„Reparieren“ würde jetzt:\n  – " + "\n  – ".join(p.reparierbar()))
        self.zeile("\nMit „Bericht speichern …“ entsteht eine Textdatei. Bitte an den schicken, von dem du das Programm hast.")

    def reparieren(self):
        self.zeile("\nReparatur:")
        self.arbeite(self._reparatur_lauf)

    def noch_einmal(self):
        if self.absturz:
            self.neu_starten = True
            self.zu()
        else:
            self.zeile("\nPrüfe noch einmal:")
            self.arbeite(self._pruef_lauf)

    def speichern(self):
        from tkinter import filedialog, messagebox
        name = ("DX-Expedition-Absturzbericht " if self.absturz else "DX-Expedition-Startbericht ") + time.strftime("%Y-%m-%d %H-%M") + ".txt"
        pfad = filedialog.asksaveasfilename(parent=self.w, title="Bericht speichern", initialdir=desktop(), initialfile=name,
                                            defaultextension=".txt", filetypes=[("Textdatei", "*.txt")])
        if not pfad:
            return
        try:
            datei_schreiben(pfad, self.bericht)
            self.zeile("\nBericht gespeichert: " + pfad)
        except OSError as e:
            messagebox.showerror("DX Expedition", "Der Bericht ließ sich dort nicht speichern:\n%s" % e, parent=self.w)

    def schliessen(self):
        if self.beschaeftigt and not self.absturz:
            from tkinter import messagebox
            if not messagebox.askyesno("DX Expedition", "Die Prüfung läuft noch. Trotzdem schließen?", parent=self.w):
                return
        self.zu()

    def zu(self):
        self.w.after_cancel(self.wecker)
        self.w.destroy()

    def zeigen(self):
        self.w.mainloop()
        return self.ergebnis


def fenster_zeigen(absturz=None, vorspann=""):
    """Fenster zeigen; None, wenn es auf diesem Rechner nicht geht (tkinter fehlt)."""
    try:
        f = Fenster(absturz, vorspann)
    except Exception:
        return None
    f.zeigen()
    return f


def konsole(arg):
    """Prüfung im Konsolenfenster – ohne Fenster, der Bericht kommt auf den Desktop."""
    p = Pruefung()
    p.alles()
    extra = ""
    if p.reparierbar() and "ohne-fragen" not in arg:
        print("\n  " + "\n  ".join(p.reparierbar()))
        try:
            ja = input("\n  Soll ich das jetzt reparieren? [j/n] ").strip().lower().startswith("j")
        except EOFError:
            ja = False
        if ja or "reparieren" in arg:
            p, extra = reparieren_bis_gut(p)
    for was, abhilfe in p.ursachen:
        print("\n  Ursache: %s\n  Abhilfe: %s" % (was, abhilfe))
    print("\n  Der Bericht liegt hier:\n  %s" % (bericht_schreiben(bericht_text(p, extra)) or "(konnte nicht gespeichert werden)"))
    return 0 if p.gut() else 1


def main(arg):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="replace")
        except Exception:
            pass
    if "ohne-fragen" not in arg and "konsole" not in arg:
        f = fenster_zeigen()
        if f is not None:
            return f.ergebnis
    return konsole(arg)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
