# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""No hidden or invisible characters in code or docs (zero-width, bidi controls, byte-order marks, odd control characters)."""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\u00ad\u180e\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def test_no_invisible_characters():
    bad = []
    for d, ds, fs in os.walk(ROOT):
        # what install.py and the runs make inside the folder (materials, tools with their own Python environments, state, work) is not ours to check
        ds[:] = [x for x in ds if x not in (".git", "ace-work", "__pycache__", ".pytest_cache", "materials", "state", "work") and not x.startswith(".venv")]
        if os.path.exists(os.path.join(d, "pyvenv.cfg")): ds[:] = []
        for f in fs:
            if f.endswith((".py", ".md", ".json", ".toml", ".tsv", ".txt", ".html")):
                text = open(os.path.join(d, f), encoding="utf-8").read()
                if BAD.search(text):
                    bad.append(os.path.relpath(os.path.join(d, f), ROOT))
    assert not bad, bad
