#!/bin/sh
# The CV as a PDF from Typst:  08-typst-pdf.sh [data.yml] [out.pdf]
# Default: typst/cv.yml into outputs/typst/cv.pdf. Uses Word's own Garamond when Word is installed.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DATA=$(cd "$(dirname "${1:-$ROOT/typst/cv.yml}")" && pwd)/$(basename "${1:-cv.yml}")
OUT=${2:-$ROOT/outputs/typst/cv.pdf}
TYPST=$(command -v typst || echo /opt/homebrew/bin/typst)
FONTS="/Applications/Microsoft Word.app/Contents/Resources/DFonts"
mkdir -p "$(dirname "$OUT")"
exec "$TYPST" compile --root / --font-path "$FONTS" --input data="$DATA" "$ROOT/typst/cv.typ" "$OUT"
