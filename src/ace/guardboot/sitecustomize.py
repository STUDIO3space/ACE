# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
# Python reads this file by itself at start (PYTHONPATH holds this folder when the guard is on): the guard then follows every child Python.
import os, sys
if os.environ.get('ACE_GUARD_ROOT'):
    import importlib.util
    _p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'guard.py')
    _s = importlib.util.spec_from_file_location('ace_guard_boot', _p); _m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
    _m.install_from_env()
