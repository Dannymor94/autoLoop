#!/bin/bash
# Disposable local pilot, not a production installation.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,12), "Python 3.12+ required"'
VENV="$(mktemp -d "${TMPDIR:-/tmp}/autoloop-local.XXXXXXXX")"
trap 'rm -rf -- "$VENV"' EXIT
"$PYTHON" -m venv "$VENV/venv"
"$VENV/venv/bin/python" -m pip install -r requirements-dev.txt
"$VENV/venv/bin/python" scripts/local_pilot.py "$@"
