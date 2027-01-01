#!/bin/bash
# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
# ACE intake, Mac and Linux starter. For education only. Not medical advice.
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3)"
if [ -z "$PY" ]; then echo "Please install Python 3 from https://www.python.org/downloads/ and open this again."; read -r; exit 1; fi
VENV="${ACE_VENV:-$HOME/.ace/venv}"
if ! "$VENV/bin/python" -c "import pydicom" 2>/dev/null; then
  echo "First start: adding pydicom (needs the internet once)..."
  "$PY" -m venv "$VENV" && "$VENV/bin/python" -m pip install --quiet pydicom || { echo "Could not add pydicom. Check the internet and try again."; read -r; exit 1; }
fi
# if the program on disk is broken, go back to the last one that worked
if ! "$VENV/bin/python" ace.py --self-check >/dev/null 2>&1 && [ -f ace.py.prior ] && "$VENV/bin/python" ace.py.prior --self-check >/dev/null 2>&1; then
  cp ace.py.prior ace.py && echo "Went back to the last working version."
fi
"$VENV/bin/python" ace.py "$@"
