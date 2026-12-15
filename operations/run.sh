#!/bin/sh
# Run the CV tool from anywhere:  operations/run.sh <command> [options]   (e.g. sections, suggest, add, check)
# Paths default to this folder's inputs/cv-data.yml and outputs/.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT" && PYTHONPATH=tool LANG=en_US.UTF-8 exec .venv/bin/python -m cvtool "$@"
