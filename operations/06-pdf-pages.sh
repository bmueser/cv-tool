#!/bin/sh
# Draw each page of a PDF (e.g. one saved from Word) as page-N.png, with macOS's own PDFKit:
#   06-pdf-pages.sh <file.pdf> [folder]     default folder: outputs/<pdf name> pages/
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${2:-$ROOT/outputs/$(basename "$1" .pdf) pages}
mkdir -p "$OUT" && swift "$ROOT/operations/pdf-pages.swift" "$1" "$OUT" && echo "pages in $OUT"
