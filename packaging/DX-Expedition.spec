# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Bauplan für DX Expedition – eine Datei für macOS und Windows.
# Aufruf über packaging/build_mac.sh bzw. packaging/build_windows.ps1 (nicht direkt).
#
# macOS:   „DX Expedition.app“ (Apple Silicon, ab macOS 15) mit Python, PyQt5, numpy,
#          sounddevice (PortAudio), Hamlib (aus Homebrew) und dem selbst gebauten Decoder.
# Windows: Ordner „DX Expedition“ mit „DX Expedition.exe“, Decoder (.exe) und Hamlib.
# WSJT-X selbst wird nicht eingepackt: jt9/wsprd für die Modi außer FT8 kommen weiter aus der
# installierten WSJT-X- bzw. WS-Version.
import glob
import os
import sys

WURZEL = os.path.abspath(os.path.join(SPECPATH, ".."))
MAC = sys.platform == "darwin"
NAME = "DX Expedition"

ns = {}
exec(open(os.path.join(WURZEL, "version.py"), encoding="utf-8").read(), ns)
VERSION = ns["VERSION"]


def w(*teile):
    return os.path.join(WURZEL, *teile)


# Daten, die das Programm neben seinen Modulen erwartet (HIER = Ordner der Module)
datas = [(w(f), ".") for f in ("cfgmap.json", "cty.dat", "dxcc_flaechen.json", "freqs.json", "meta.json",
                                "modi_freq.json", "rigs.json", "world110.json", "flags.zip", "version.py",
                                "LICENSE", "README.md", "Versionen.txt", "dxmonitor.ico")]
for ordner in ("flags", "i18n", "sounds", "ui"):
    datas.append((w(ordner), ordner))

binaries = []
if MAC:
    # Decoder für macOS (build_mac.sh baut ihn statisch nach packaging/build/decoder)
    dec = os.environ.get("DXM_DECODER_DIR") or os.path.join(SPECPATH, "build", "decoder")
    for name in ("dxm_ft8", "dxm_ft8tx", "dxm_tx", "dxm_lq", "dxm_js8", "dxm_jtty"):
        binaries.append((os.path.join(dec, name), "decoder"))
    # Hamlib aus Homebrew; PyInstaller holt die Abhängigkeiten (libusb) mit und biegt die Pfade um
    binaries.append((os.environ.get("DXM_HAMLIB_DYLIB", "/opt/homebrew/lib/libhamlib.4.dylib"), "."))
else:
    for f in glob.glob(w("decoder", "*.exe")) + glob.glob(w("decoder", "*.dll")):
        binaries.append((f, "decoder"))
# für beide: Wörterbuch für JS8-Text, Lizenz der LQ8-Bibliothek, Beschreibung der Decoder
for f in ("js8_woerter.dat", "Lizenz-lq_lib.txt", "LIESMICH.txt"):
    if os.path.isfile(w("decoder", f)):
        datas.append((w("decoder", f), "decoder"))
    # Hamlib für Windows als ganzer Ordner (wird per Pfad geladen, nicht über den Import)
    datas.append((w("hamlib-win64"), "hamlib-win64"))

# widgets.* lädt uic beim Öffnen der .ui-Dateien selbst (<header>widgets/….h</header>) – für PyInstaller unsichtbar
hiddenimports = ["widgets"] + ["widgets." + os.path.basename(f)[:-3] for f in sorted(glob.glob(w("widgets", "*.py")))
                               if not f.endswith("__init__.py")] + ["PyQt5.uic", "PyQt5.QtPrintSupport", "sounddevice"]

a = Analysis(
    [w("DX Expedition.pyw")],
    pathex=[WURZEL],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "PyQt5.QtWebEngine", "PyQt5.QtWebEngineWidgets", "PyQt5.QtQml", "PyQt5.QtQuick",
              "PyQt5.Qt3DCore", "PyQt5.QtBluetooth", "PyQt5.QtLocation", "PyQt5.QtSql", "PyQt5.QtTest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=False,
    icon=os.environ.get("DXM_ICON") or w("dxmonitor.ico"),
    target_arch="arm64" if MAC else None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME)

if MAC:
    app = BUNDLE(
        coll,
        name=NAME + ".app",
        icon=os.environ.get("DXM_ICON"),
        bundle_identifier="org.amateurfunk-gruppe.dx-expedition",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": NAME,
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "15.0",
            "NSHighResolutionCapable": True,
            # ohne diesen Text verweigert macOS der App das Mikrofon – und damit die Soundkarte (Empfang)
            "NSMicrophoneUsageDescription":
                "DX Expedition empfängt FT8 & Co. über die Soundkarte des Funkgeräts (z. B. USB Audio CODEC).",
            "NSAppleEventsUsageDescription":
                "Zum Stellen der Mac-Uhr fragt macOS nach dem Administrator-Kennwort.",
        },
    )
