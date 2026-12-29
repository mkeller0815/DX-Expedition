# -*- coding: utf-8 -*-
"""Baut dxm_js8 (Empfang und Sendesignal für JS8) aus dem Quelltext von JS8Call.

1. Quelltext holen:   git clone https://github.com/js8call/js8call     (Stand a7ff1be vom 05.12.2025; Ordner lib)
2. Linux:    python bauen_js8.py <js8call>/lib gfortran build/linux
   Windows:  python bauen_js8.py <js8call>/lib x86_64-w64-mingw32-gfortran build/win "-L<Ordner mit libfftw3f-3.dll.a> -lfftw3f-3 -static"
   macOS:    python3 bauen_js8.py <js8call>/lib gfortran build/mac "-static-libgfortran -static-libquadmath -static-libgcc /opt/homebrew/lib/libfftw3f.a"
Die Windows-Fassung braucht libfftw3f-3.dll neben sich (liegt schon im Ordner decoder).

Der Decoder (lib/js8*, lib/ft8) wird in JS8Call selbst nicht mehr gebaut, liegt dort aber noch. Die Dateien werden
in den Ausgabeordner kopiert; zwei Stellen werden berichtigt:
  js8/subtractjs8.f90 – das Filter „cw“ wurde bei jedem Aufruf neu angelegt, aber nur beim ersten Aufruf berechnet.
  Ab der zweiten Subtraktion rechnete der Decoder mit zufälligem Speicherinhalt, die Ergebnisse schwankten von
  Lauf zu Lauf. Jetzt wird es einmal angelegt und behalten.
  js8/syncjs8.f90 – zwei Kandidaten mit benachbarter Frequenz galten als doppelt, auch wenn ihr Zeitversatz ganz
  verschieden war; bei kräftigen Signalen verdrängte so ein Scheinkandidat den richtigen (Näheres unten).
"""
import glob
import os
import re
import shutil
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
# die Quelltexte liegen neben diesem Skript oder im Nachbarordner „Quelltext“
QUELLE = HIER if os.path.isfile(os.path.join(HIER, "crc12.c")) else os.path.join(HIER, "..", "Quelltext")
SRC = os.path.abspath(sys.argv[1])
FC = sys.argv[2] if len(sys.argv) > 2 else "gfortran"
OUT = os.path.abspath(sys.argv[3] if len(sys.argv) > 3 else "build/linux")
LIBS = sys.argv[4].split() if len(sys.argv) > 4 else ["-lfftw3f"]
Q = os.path.join(OUT, "quelle")
if os.path.isdir(Q):
    shutil.rmtree(Q)
os.makedirs(Q)
shutil.copytree(os.path.join(SRC, "js8"), os.path.join(Q, "js8"))
for x in "abce":
    for teil in ("module", "decode"):
        shutil.copy(os.path.join(SRC, "js8%s_%s.f90" % (x, teil)), Q)

# --- erste Berichtigung: Filter der Subtraktion ---
p = os.path.join(Q, "js8", "subtractjs8.f90")
s = open(p, encoding="utf-8", errors="replace").read()
for alt, neu in (("  complex, allocatable :: cref(:),camp(:),cfilt(:),cw(:)\n",
                  "  complex, allocatable, save :: cref(:),camp(:),cfilt(:),cw(:)\n"),
                 ("  allocate(cref(NFRAME))\n  allocate(camp(NMAX))\n  allocate(cfilt(NMAX))\n  allocate(cw(NMAX))\n",
                  "  if(.not.allocated(cw)) then\n    allocate(cref(NFRAME))\n    allocate(camp(NMAX))\n"
                  "    allocate(cfilt(NMAX))\n    allocate(cw(NMAX))\n  endif\n")):
    if s.count(alt) != 1:
        sys.exit("Stelle in subtractjs8.f90 nicht gefunden – passt die Berichtigung noch zum Quelltext?\n" + alt)
    s = s.replace(alt, neu)
open(p, "w", encoding="utf-8").write(s)

# --- zweite Berichtigung: Kandidatensuche ---
# syncjs8.f90 sucht je Frequenz den Zeitversatz mit dem besten Synchronwert und wirft dann von zwei Kandidaten mit
# benachbarter Frequenz den schwächeren weg – ohne auf den Zeitversatz zu sehen. Bei einem kräftigen Signal erreichen
# aber auch Teiltreffer hohe Werte: Datensymbole, die auf einer Nachbarfrequenz und zu einer ganz anderen Zeit zufällig
# einen Teil des Synchronmusters treffen. Gemessen an einem Rahmen in „Schnell“: Der Wert des richtigen Kandidaten
# steigt mit dem Pegel kaum noch (22 → 26), der des stärksten Scheinkandidaten von 12 auf 68. Der Scheinkandidat
# verdrängte so den richtigen, und der Rahmen wurde gar nicht dekodiert – in „Schnell“ ab etwa +10 dB bei 12 von
# 40 Rahmen, immer beim letzten, aufgefüllten Rahmen einer Nachricht. Jetzt gelten zwei Kandidaten nur dann als
# doppelt, wenn auch ihr Zeitversatz übereinstimmt (so macht es auch WSJT-X in lib/ft8/sync8.f90).
p = os.path.join(Q, "js8", "syncjs8.f90")
s = open(p, encoding="utf-8", errors="replace").read()
alt = ("           fdiff=abs(candidate0(1,i))-abs(candidate0(1,j))\n"
       "           if(abs(fdiff).lt.AZ) then")
neu = ("           fdiff=abs(candidate0(1,i))-abs(candidate0(1,j))\n"
       "           tdiff=abs(candidate0(2,i)-candidate0(2,j))\n"
       "           if(abs(fdiff).lt.AZ .and. tdiff.lt.2.0*tstep) then")
if s.count(alt) != 1:
    sys.exit("Stelle in syncjs8.f90 nicht gefunden – passt die Berichtigung noch zum Quelltext?\n" + alt)
open(p, "w", encoding="utf-8").write(s.replace(alt, neu))

# --- übrige Dateien aus dem JS8Call-Quelltext zusammensuchen und übersetzen ---
defs = {}
for d in [SRC + "/ft8", SRC]:
    for f in sorted(glob.glob(d + "/*.f90")):
        t = open(f, errors="ignore").read()
        for m in re.finditer(r"^\s*(?:(?:real|integer|logical|complex|character)\S*\s+)?(?:recursive\s+)?(subroutine|function)\s+(\w+)", t, re.M | re.I):
            defs.setdefault(m.group(2).lower(), f)
defs["genjs8"] = os.path.join(Q, "js8", "genjs8.f90")
files = [SRC + "/crc.f90", SRC + "/fftw3mod.f90", SRC + "/timer_module.f90", SRC + "/packjt.f90"]
files += [os.path.join(Q, "js8%s_module.f90" % x) for x in "abce"] + [os.path.join(Q, "js8%s_decode.f90" % x) for x in "abce"]
files += [os.path.join(QUELLE, "dxm_js8.f90"), os.path.join(QUELLE, "crc12.c")]
FFLAGS = ["-O2", "-fno-second-underscore", "-ffree-line-length-none", "-fno-range-check", "-w",
          "-I" + Q, "-I" + os.path.join(Q, "js8"), "-I" + SRC, "-I" + SRC + "/ft8", "-J" + OUT]
for it in range(40):
    objs = []
    for f in files:
        o = os.path.join(OUT, os.path.basename(f).replace(".f90", ".o").replace(".c", "_c.o"))
        if not os.path.exists(o) or os.path.getmtime(o) < os.path.getmtime(f):
            cmd = [FC.replace("gfortran", "gcc"), "-O2", "-c", f, "-o", o] if f.endswith(".c") else [FC, "-c", f, "-o", o] + FFLAGS
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode:
                print("Übersetzen fehlgeschlagen:", f)
                print(r.stderr[-3000:])
                sys.exit(1)
        objs.append(o)
    exe = os.path.join(OUT, "dxm_js8" + (".exe" if "mingw" in FC else ""))
    r = subprocess.run([FC, "-o", exe] + objs + LIBS, capture_output=True, text=True)
    if r.returncode == 0:
        print("gebaut:", exe, os.path.getsize(exe), "Bytes,", len(files), "Dateien")
        break
    und = set(re.findall(r"undefined reference to `(\w+?)_?'", r.stderr)) | \
        set(re.findall(r'"_(\w+?)_?", referenced from', r.stderr))      # GNU ld bzw. macOS-Linker
    add = []
    for u in sorted(und):
        f = defs.get(u.lower()) or defs.get(u.lower().rstrip("_"))
        if f and f not in files:
            add.append(f)
        elif not f:
            print("nicht gefunden:", u)
    if not add:
        print(r.stderr[-3000:])
        sys.exit(1)
    files += add
open(os.path.join(OUT, "files.txt"), "w").write("\n".join(files))
