#!/bin/sh
# Take the fonts' real character widths and line height from a PDF that Word saved, so the tool counts
# lines as Word lays them out (kept in tool/cvtool/fonts/<Family>.json; a new PDF adds characters it lacked):
#   07-font-metrics.sh <file.pdf>
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT" && PYTHONPATH=tool .venv/bin/python -c '
import sys
from cvtool import fontmetrics
for p in fontmetrics.save(sys.argv[1]): print("wrote", p)' "$1" 2>&1 | grep -v "wrong pointing object"
