# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace page ...: runs ready.py (body in, page folder out, checks, sheet) with the command line given."""
import os, runpy, sys


def main(argv):
    sys.argv = ["ace page"] + list(argv)
    try:
        runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ready.py"), run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, int) or e.code is None: return e.code or 0
        print(e.code, file=sys.stderr); return 2
    return 0
