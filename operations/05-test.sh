#!/bin/sh
# Run the tool's tests.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT" && PYTHONPATH=tool exec .venv/bin/python -m pytest -q tool/tests "$@"
