#!/bin/bash
# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
# ACE viewer, Mac and Linux starter. For education only. Not medical advice.
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3)"
if [ -z "$PY" ]; then echo "Please install Python 3 from https://www.python.org/downloads/ and open this again."; read -r; exit 1; fi
"$PY" look.py "$@"
