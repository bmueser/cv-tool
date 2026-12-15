#!/bin/sh
# Read a CV into data:  01-extract.sh [cv.docx] [data.yml]
# Default: the synthetic CV into outputs/synth-cv.yml, so inputs/cv-data.yml is never touched by accident.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CV=${1:-$ROOT/inputs/fixtures/synth-cv.docx}
YML=${2:-$ROOT/outputs/synth-cv.yml}
exec "$ROOT/operations/run.sh" extract "$CV" --out "$YML"
