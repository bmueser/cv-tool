#!/bin/sh
# Write the synthetic CVs used by the tests into inputs/fixtures/.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT" && PYTHONPATH=tool .venv/bin/python -c '
from pathlib import Path
from cvtool.fixtures import synth_cv, synth_cv_two_column
f = Path("inputs/fixtures")
print(synth_cv(f / "synth-cv.docx")); print(synth_cv_two_column(f / "synth-cv-two-column.docx"))'
