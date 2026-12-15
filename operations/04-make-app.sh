#!/bin/sh
# Build the "Add CV Line" app into ~/Applications (or the path given), pointed at this CV folder:
#   04-make-app.sh [path.app]
# It edits the Typst CV, typst/cv.yml (earlier copies in typst/.earlier/), and makes outputs/typst/cv.pdf.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
[ -f "$ROOT/typst/cv.yml" ] || { echo "no typst/cv.yml; run: .venv/bin/python typst/import_word_data.py" >&2; exit 1; }
SRC="$ROOT/operations/add-line/Add CV Line.applescript"
APP="${1:-$HOME/Applications/Add CV Line.app}"
TMP=$(mktemp -t addcvline).applescript
sed -e "s|__ROOT__|$ROOT|" "$SRC" > "$TMP"
mkdir -p "$(dirname "$APP")"
osacompile -o "$APP" "$TMP"
rm -f "$TMP"

# The icon: a scroll with "CV" (add-line/make_icon.py), in place of the script-app icon.
ICONSET=$(mktemp -d)/applet.iconset
mkdir -p "$ICONSET"
PNG="$ICONSET/icon_512x512@2x.png"
"$ROOT/.venv/bin/python" "$ROOT/operations/add-line/make_icon.py" "$PNG"
for n in 16 32 128 256 512; do
  sips -z $n $n "$PNG" --out "$ICONSET/icon_${n}x${n}.png" >/dev/null
  [ $n -lt 512 ] && sips -z $((n*2)) $((n*2)) "$PNG" --out "$ICONSET/icon_${n}x${n}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/applet.icns"
rm -rf "$(dirname "$ICONSET")" "$APP/Contents/Resources/Assets.car"
/usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$APP/Contents/Info.plist" 2>/dev/null || true
codesign --force --sign - "$APP" 2>/dev/null
touch "$APP"
echo "built $APP"
