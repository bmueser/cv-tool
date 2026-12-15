#!/bin/sh
# Page count before and after (needs LibreOffice):  03-check.sh <before.docx> <after.docx>
ROOT=$(cd "$(dirname "$0")/.." && pwd)
exec "$ROOT/operations/run.sh" check --before "$1" --after "$2"
