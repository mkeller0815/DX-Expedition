# -*- coding: utf-8 -*-
"""DX Expedition starten (Doppelklick). Ohne Konsolenfenster.

Der Start läuft in zwei Stufen: Diese Datei startet das eigentliche Programm als eigenen Prozess und wartet, bis es
zu Ende ist. Endet es durch einen Fehler – auch durch einen harten Absturz, bei dem es selbst nichts mehr melden
kann –, erscheint ein Fenster: beim Start mit der Startprüfung, später mit einem Absturzbericht (dxm_start.py)."""
import os
import subprocess
import sys
import time
import traceback

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
STARTZEIT = 30                      # s: endet das Programm früher, gilt es als „startet nicht“
# kein Absturz: Windows wird beendet oder jemand schließt das Konsolenfenster
KEIN_ABSTURZ = (0, 0x40010004, 0xC000013A)


def meldung(text):
    """Nur wenn das Fenster nicht geht: einfache Meldung von Windows."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "DX Expedition", 0x40)
    except Exception:
        if sys.stderr is not None:
            print(text, file=sys.stderr)


def programm():
    """Zweite Stufe: das Programm selbst."""
    sys.argv = [a for a in sys.argv if a != "--direkt"]         # nach einem Update wieder mit Beobachtung starten
    try:
        import faulthandler
        faulthandler.enable()
    except Exception:
        pass
    # Die Aufzeichnung gilt nur für diesen Prozess. Bliebe die Variable gesetzt, erbte sie jeder Prozess, den das
    # Programm startet – und ein Python ohne Ausgabe (der Helfer für den Neustart) bricht damit schon beim Start ab.
    os.environ.pop("PYTHONFAULTHANDLER", None)
    import dxmonitor
    try:
        return dxmonitor.main()
    except SystemExit:
        raise
    except Exception:
        dxmonitor.log("Startfehler: " + traceback.format_exc())
        raise


def starten():
    """Erste Stufe: das Programm als eigenen Prozess starten."""
    import dxm_start
    datei = os.path.join(dxm_start.daten_ordner(), "DX-Expedition-Start.txt")
    os.makedirs(os.path.dirname(datei), exist_ok=True)
    with open(datei, "wb") as f:
        return datei, subprocess.Popen([sys.executable, os.path.abspath(__file__), "--direkt"] + sys.argv[1:],
                                       cwd=HIER, stdin=subprocess.DEVNULL, stdout=f, stderr=f, env=dxm_start.umgebung())


def abwarten(datei, p):
    """Auf das Ende des Programms warten und bei einem Absturz das Fenster zeigen. True = noch einmal starten."""
    import dxm_start
    beginn = time.monotonic()
    rc = p.wait() & 0xFFFFFFFF
    dauer = time.monotonic() - beginn
    if rc in KEIN_ABSTURZ:
        return False
    text = dxm_start.dateiende(datei, 3000)
    if dauer > STARTZEIT and rc == 1 and "Traceback" not in text:
        return False                    # von Hand beendet (Task-Manager)
    letzte = "\n".join([z for z in text.splitlines() if z.strip()][-4:])
    grund = "Ergebnis: %s\n%s" % (dxm_start.code_text(p.returncode), letzte)
    if dauer <= STARTZEIT:
        fenster = dxm_start.fenster_zeigen(vorspann="DX Expedition ist beim Start abgebrochen.\n" + grund)
    else:
        grund = "Nach %d Minuten Laufzeit. %s" % (dauer / 60, grund)
        fenster = dxm_start.fenster_zeigen(absturz=grund)
    if fenster is None:
        pfad = dxm_start.bericht_schreiben(dxm_start.bericht_text(None, absturz=grund))
        meldung("DX Expedition ist abgebrochen.\n\n%s\n\nDer Bericht liegt hier:\n%s" % (grund, pfad))
        return False
    return fenster.neu_starten


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        # Fertige App (macOS-.app, Windows-Ordner mit .exe): sys.executable ist hier die App selbst, kein Python.
        # Die Beobachtung über einen zweiten Prozess und die Startprüfung (python -c …, pip) gelten nur für die
        # Installation aus dem Quelltext – sonst startete die App sich immer wieder selbst. Also gleich das Programm.
        for a in [a for a in sys.argv if a.startswith("--warten=")]:     # Neustart (dxm_update.neu_starten)
            sys.argv.remove(a)
            time.sleep(float(a.split("=", 1)[1] or 0))
        sys.exit(programm())
    if "--direkt" in sys.argv:
        sys.exit(programm())
    while True:
        try:
            lauf = starten()
        except Exception:               # die Beobachtung selbst darf den Start nie verhindern
            sys.exit(programm())
        if not abwarten(*lauf):
            break
