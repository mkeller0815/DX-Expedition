# -*- coding: utf-8 -*-
"""Baut dxm_lq (Empfang und Sendesignal für LQ8, LQ4, LQ2, LQ16).

1. Bibliothek holen:   git clone https://github.com/lquesada/lq_lib
2. Linux:    python bauen_lq.py <Ordner lq_lib> g++ build/linux
   Windows:  python bauen_lq.py <Ordner lq_lib> x86_64-w64-mingw32-g++-posix build/win
   macOS:    python3 bauen_lq.py <Ordner lq_lib> clang++ build/mac
Die Windows-Fassung wird statisch gebunden und braucht keine weiteren DLLs.
"""
import glob
import os
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
# die Quelltexte liegen neben diesem Skript oder im Nachbarordner „Quelltext“
QUELLE = HIER if os.path.isfile(os.path.join(HIER, "lq_ergaenzung.py")) else os.path.join(HIER, "..", "Quelltext")
lib = os.path.abspath(sys.argv[1])
cxx = sys.argv[2] if len(sys.argv) > 2 else "g++"
aus = os.path.abspath(sys.argv[3] if len(sys.argv) > 3 else "build/linux")
os.makedirs(aus, exist_ok=True)
r = subprocess.run([sys.executable, os.path.join(QUELLE, "lq_ergaenzung.py"), lib, aus])
if r.returncode:
    sys.exit(r.returncode)
quellen = [q for q in sorted(glob.glob(os.path.join(lib, "src", "*.cpp"))) if os.path.basename(q) != "transport.cpp"]
quellen += [os.path.join(aus, "transport_dxm.cpp"), os.path.join(QUELLE, "dxm_lq.cpp")]
win = "mingw" in cxx
exe = os.path.join(aus, "dxm_lq" + (".exe" if win else ""))
cmd = [cxx, "-O2", "-std=c++17", "-I" + os.path.join(lib, "include"), "-I" + QUELLE] + quellen + ["-o", exe]
cmd += ["-static", "-s"] if win else ["-lpthread"]
r = subprocess.run(cmd, capture_output=True, text=True)
fehler = [z for z in r.stderr.splitlines() if "error" in z.lower() or "undefined" in z.lower()]
if r.returncode:
    print("\n".join(fehler[:30]) or r.stderr[-3000:])
    sys.exit(1)
print("gebaut:", exe, os.path.getsize(exe), "Bytes")
