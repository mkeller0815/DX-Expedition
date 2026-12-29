#!/bin/bash
# WSJT-X DX Expedition als macOS-App bauen: dist/WSJT-X DX Expedition.app und eine .dmg zum Weitergeben.
#
# Voraussetzungen (einmalig):  brew install gcc fftw hamlib python@3.12
# Aufruf:                      packaging/build_mac.sh
# Der WSJT-X-Quelltext (für den Decoder) wird geholt, falls WSJTX_LIB nicht gesetzt ist.
set -euo pipefail

HIER="$(cd "$(dirname "$0")" && pwd)"
WURZEL="$(cd "$HIER/.." && pwd)"
BAU="$HIER/build"
DIST="$HIER/dist"
NAME="WSJT-X DX Expedition"
BREW="$(brew --prefix)"
PY="${PYTHON:-$BREW/bin/python3.12}"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$WURZEL/version.py")"

echo "== WSJT-X DX Expedition $VERSION für macOS ($(uname -m))"
mkdir -p "$BAU"

# ---- 1. Decoder (statisch: braucht auf dem Ziel-Mac weder Homebrew noch gfortran) ----
if [ -z "${WSJTX_LIB:-}" ]; then
  if [ ! -d "$BAU/wsjtx/lib" ]; then
    git clone -q --depth 1 --branch v3.0.2 https://github.com/WSJTX/wsjtx.git "$BAU/wsjtx"
  fi
  export WSJTX_LIB="$BAU/wsjtx/lib"
fi
LIBS="-static-libgfortran -static-libquadmath -static-libgcc $BREW/lib/libfftw3f.a"
mkdir -p "$BAU/decoder"
for s in resolve resolve_tx resolve_tx_alle; do
  (cd "$WURZEL/decoder/bauen" && "$PY" "$s.py" gfortran "$BAU/obj/$s" "$LIBS" | grep -E "LINK|FAIL|UNRESOLVED" || true)
done
cp "$BAU/obj/resolve/dxm_ft8" "$BAU/obj/resolve_tx/dxm_ft8tx" "$BAU/obj/resolve_tx_alle/dxm_tx" "$BAU/decoder/"
for f in "$BAU"/decoder/*; do
  if otool -L "$f" | tail -n +2 | grep -qv /usr/lib/; then echo "FEHLER: $f hängt an fremden Bibliotheken"; exit 1; fi
done

# ---- 2. Python-Umgebung nur für den Bau ----
if [ ! -x "$BAU/venv/bin/python" ]; then "$PY" -m venv "$BAU/venv"; fi
"$BAU/venv/bin/pip" install -q --upgrade pip
"$BAU/venv/bin/pip" install -q PyQt5 numpy sounddevice pyinstaller

# ---- 3. Symbol (.icns) aus dxmonitor.ico ----
IC="$BAU/icon.iconset"; rm -rf "$IC"; mkdir -p "$IC"
sips -s format png "$WURZEL/dxmonitor.ico" --out "$BAU/icon.png" >/dev/null
for g in 16 32 64 128 256 512; do
  sips -z $g $g "$BAU/icon.png" --out "$IC/icon_${g}x${g}.png" >/dev/null
  sips -z $((g * 2)) $((g * 2)) "$BAU/icon.png" --out "$IC/icon_${g}x${g}@2x.png" >/dev/null
done
iconutil -c icns "$IC" -o "$BAU/dxmonitor.icns"

# ---- 4. App bauen ----
rm -rf "$DIST/$NAME.app" "$DIST/$NAME"
DXM_DECODER_DIR="$BAU/decoder" DXM_ICON="$BAU/dxmonitor.icns" DXM_HAMLIB_DYLIB="$BREW/lib/libhamlib.4.dylib" \
  "$BAU/venv/bin/pyinstaller" --noconfirm --clean --log-level WARN \
  --distpath "$DIST" --workpath "$BAU/pyinstaller" "$HIER/WSJT-X-DX-Expedition.spec"
rm -rf "$DIST/$NAME"                     # Zwischenordner, die App liegt in $NAME.app

# ---- 5. Prüfen: nichts darf mehr auf Homebrew zeigen ----
APP="$DIST/$NAME.app"
if find "$APP" -type f \( -name "*.dylib" -o -name "*.so" -o -perm +111 \) -print0 | xargs -0 otool -L 2>/dev/null \
   | grep -E "^\s+$BREW/" ; then
  echo "FEHLER: die App verweist noch auf Homebrew (siehe oben)"; exit 1
fi
codesign --verify --deep "$APP" && echo "Signatur (ad hoc) in Ordnung"

# ---- 6. DMG zum Weitergeben ----
DMG="$DIST/WSJT-X-DX-Expedition-$VERSION-macOS-arm64.dmg"
rm -f "$DMG"; rm -rf "$BAU/dmg"; mkdir -p "$BAU/dmg"
cp -R "$APP" "$BAU/dmg/"
ln -s /Applications "$BAU/dmg/Programme"
hdiutil create -quiet -volname "$NAME $VERSION" -srcfolder "$BAU/dmg" -ov -format UDZO "$DMG"
echo "== fertig: $APP"
echo "==         $DMG"
