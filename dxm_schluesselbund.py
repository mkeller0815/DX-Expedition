# -*- coding: utf-8 -*-
"""Kennwörter und API-Schlüssel im macOS-Schlüsselbund (Anmelde-Schlüsselbund des Benutzers).

Gegenstück zu DPAPI unter Windows (dxm_qrz._dpapi, dxm_lotw._dpapi): In der Einstellungsdatei steht
nur, DASS ein Eintrag im Schlüsselbund liegt, nicht das Kennwort selbst.
Benutzt das Programm „security“ (in jedem macOS enthalten). Das Kennwort geht über die Standardeingabe
an „security -i“, nicht als Befehlszeilen-Argument, damit es nicht in der Prozessliste auftaucht.
In der App „Schlüsselbundverwaltung“ stehen die Einträge unter „DX Expedition“ (Programmname aus dxm_ordner.py)."""
import subprocess
import sys

import dxm_ordner

DIENST = dxm_ordner.NAME
DIENST_FRUEHER = dxm_ordner.NAME_FRUEHER    # Einträge aus der Zeit vor der Umbenennung


def verfuegbar():
    return sys.platform == "darwin"


def _zitat(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def speichern(konto, geheim):
    """Eintrag anlegen oder ersetzen. True, wenn es geklappt hat."""
    if not verfuegbar():
        return False
    if not geheim:
        loeschen(konto)
        return True
    befehl = "add-generic-password -U -s %s -a %s -l %s -w %s\n" % (
        _zitat(DIENST), _zitat(konto), _zitat("%s: %s" % (DIENST, konto)), _zitat(geheim))
    try:
        r = subprocess.run(["security", "-i"], input=befehl.encode("utf-8"), capture_output=True, timeout=30)
    except Exception:
        return False
    return r.returncode == 0 and not r.stderr.strip() and lesen(konto) == geheim


def lesen(konto):
    """Das gespeicherte Geheimnis oder „“ (kein Eintrag, Zugriff abgelehnt). Ein Eintrag noch unter dem früheren
    Programmnamen wird einmal unter den neuen übernommen und der alte gelöscht."""
    if not verfuegbar():
        return ""
    geheim = _lesen(DIENST, konto)
    if not geheim:
        geheim = _lesen(DIENST_FRUEHER, konto)
        if geheim and speichern(konto, geheim):
            _entfernen(DIENST_FRUEHER, konto)
    return geheim


def _lesen(dienst, konto):
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", dienst, "-a", konto, "-g"],
                           capture_output=True, timeout=30)
    except Exception:
        return ""
    if r.returncode != 0:
        return ""
    # -g schreibt nach stderr: password: "klartext"  – oder bei Umlauten & Co.: password: 0xC384… "\303\204…"
    # (-w gäbe Umlaut-Kennwörter nur als Hex aus, ohne Kennzeichen – nicht unterscheidbar von einem Hex-Kennwort)
    for zeile in r.stderr.decode("utf-8", "replace").splitlines():
        if not zeile.startswith("password:"):
            continue
        wert = zeile[len("password:"):].strip()
        if wert.startswith("0x"):
            hexteil = wert[2:].split(" ", 1)[0]
            try:
                return bytes.fromhex(hexteil).decode("utf-8")
            except ValueError:
                return ""
        if len(wert) >= 2 and wert[0] == '"' and wert[-1] == '"':
            return wert[1:-1]
        return ""
    return ""


def loeschen(konto):
    if not verfuegbar():
        return
    _entfernen(DIENST, konto)
    _entfernen(DIENST_FRUEHER, konto)


def _entfernen(dienst, konto):
    try:
        subprocess.run(["security", "delete-generic-password", "-s", dienst, "-a", konto],
                       capture_output=True, timeout=30)
    except Exception:
        pass
