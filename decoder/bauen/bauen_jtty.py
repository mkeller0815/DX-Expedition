# -*- coding: utf-8 -*-
"""Baut dxm_jtty (Empfang und Tonfolge für JTTY) aus dem Quelltext von WSJT-X.

1. Quelltext holen:   git clone --depth 1 -b v3.3.0-beta14 https://github.com/WSJTX/wsjtx.git   (Ordner lib)
2. Linux:    python bauen_jtty.py <wsjtx>/lib gfortran build/linux
   Windows:  python bauen_jtty.py <wsjtx>/lib x86_64-w64-mingw32-gfortran build/win "<Ordner>/libfftw3f-3.dll.a -static -s"
   Die Windows-Fassung braucht libfftw3f-3.dll neben sich (liegt schon im Ordner decoder).
   macOS:    python3 bauen_jtty.py <wsjtx>/lib gfortran build/mac "-static-libgfortran -static-libquadmath -static-libgcc /opt/homebrew/lib/libfftw3f.a"
Der Quelltext von WSJT-X wird unverändert übersetzt; dazu kommen nur dxm_jtty.f90 und dxm_lesen.c.
"""
import glob
import os
import re
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
QUELLE = HIER if os.path.isfile(os.path.join(HIER, "dxm_jtty.f90")) else os.path.join(HIER, "..", "Quelltext")
SRC = os.path.abspath(sys.argv[1])
FC = sys.argv[2] if len(sys.argv) > 2 else "gfortran"
OUT = os.path.abspath(sys.argv[3] if len(sys.argv) > 3 else "build/linux")
LIBS = sys.argv[4].split() if len(sys.argv) > 4 else ["-lfftw3f"]
os.makedirs(OUT, exist_ok=True)

# Module und Unterprogramme im Quelltext finden
module, teile = {}, {}
for ordner in ("jtty", "77bit", "ft8", "."):
    for f in sorted(glob.glob(os.path.join(SRC, ordner, "*.f90"))):
        t = open(f, encoding="utf-8", errors="ignore").read()
        if re.search(r"^\s*program\s+\w+", t, re.M | re.I):
            continue
        im_modul = False
        for z in t.splitlines():
            m = re.match(r"\s*module\s+(?!procedure)(\w+)\s*$", z, re.I)
            if m:
                module.setdefault(m.group(1).lower(), f)
                im_modul = True
                continue
            if re.match(r"\s*end\s*module", z, re.I):
                im_modul = False
            m = re.match(r"\s*(?:(?:real|integer|logical|complex|character|recursive|pure|elemental)\S*(?:\s*\([^)]*\))?\s+)*(?:subroutine|function)\s+(\w+)", z, re.I)
            if m and not im_modul:
                teile.setdefault(m.group(1).lower(), f)


def braucht(f):
    t = open(f, encoding="utf-8", errors="ignore").read()
    return [m.lower() for m in re.findall(r"^\s*use\s+(?:,\s*intrinsic\s*::\s*)?(\w+)", t, re.M | re.I) if m.lower() in module]


reihe = []


def dazu(f, spur=()):
    if f in reihe or f in spur:
        return
    for m in braucht(f):
        if module[m] != f:
            dazu(module[m], spur + (f,))
    reihe.append(f)


def uebersetzen(f):
    o = os.path.join(OUT, re.sub(r"\.(f90|c|cpp)$", "", os.path.basename(f)) + ("_c.o" if not f.endswith(".f90") else ".o"))
    if os.path.exists(o) and os.path.getmtime(o) > os.path.getmtime(f):
        return o
    if f.endswith(".f90"):
        cmd = [FC, "-c", os.path.basename(f), "-o", o, "-O2", "-fmax-array-constructor=1000000", "-ffree-line-length-none", "-fno-second-underscore", "-w", "-J" + OUT,
               "-I" + OUT, "-I" + SRC]
    else:
        cmd = [FC.replace("gfortran", "gcc"), "-O2", "-c", os.path.basename(f), "-o", o]
    r = subprocess.run(cmd, cwd=os.path.dirname(f), capture_output=True, text=True)
    if r.returncode:
        sys.exit("Übersetzen fehlgeschlagen: %s\n%s" % (f, r.stderr[-3000:]))
    return o


haupt = os.path.join(QUELLE, "dxm_jtty.f90")
exe = os.path.join(OUT, "dxm_jtty" + (".exe" if "mingw" in FC else ""))
dazu(haupt)
for _ in range(20):
    objekte = [uebersetzen(f) for f in reihe] + [uebersetzen(os.path.join(QUELLE, "dxm_lesen.c"))]
    r = subprocess.run([FC, "-o", exe] + objekte + LIBS, capture_output=True, text=True)
    if r.returncode == 0:
        print("gebaut:", exe, os.path.getsize(exe), "Bytes aus", len(reihe) + 1, "Dateien")
        break
    fehlt = re.findall(r"undefined reference to `(\w+?)_?'", r.stderr) + \
        re.findall(r'"_(\w+?)_?", referenced from', r.stderr)                   # GNU ld bzw. macOS-Linker
    neu = [n for n in {teile.get(u.lower()) for u in fehlt} if n and n not in reihe]
    if not neu:
        sys.exit(r.stderr[-3000:])
    for f in sorted(neu):
        dazu(f)
