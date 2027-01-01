# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""Install the pre-commit hook: the wall test runs before every commit and blocks it if anything private is found."""
import os, stat, sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
hook = os.path.join(root, ".git", "hooks", "pre-commit")
if not os.path.isdir(os.path.join(root, ".git")):
    sys.exit("run `git init` first")
with open(hook, "w", newline="\n") as f:
    f.write('#!/bin/sh\ncd "$(git rev-parse --show-toplevel)" || exit 1\n'
            'PY=python3; command -v python3 >/dev/null 2>&1 || PY=python\n'
            '$PY tests/no_private.py || { echo "ACE: commit blocked by tests/no_private.py"; exit 1; }\n')
os.chmod(hook, os.stat(hook).st_mode | stat.S_IEXEC)
print("pre-commit hook installed")
