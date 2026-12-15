#!/bin/sh
# Write a copy of the CV with the entries added in the data file, into outputs/:  02-render.sh [cv.docx] [data.yml] [--reflow]
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CV=${1:-$ROOT/inputs/fixtures/synth-cv.docx}
YML=${2:-$ROOT/outputs/synth-cv.yml}
shift 2 2>/dev/null
exec "$ROOT/operations/run.sh" render --cv "$YML" --source "$CV" --out "$ROOT/outputs" "$@"
