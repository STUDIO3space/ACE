# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""A study = one folder on the user's own computer (default ./ace-work/NAME). Plain files only."""
import json, os


class Study:
    def __init__(self, folder):
        self.dir = os.path.abspath(folder)
        os.makedirs(self.dir, exist_ok=True)

    def path(self, *p):
        full = os.path.join(self.dir, *p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def load(self, name, default=None):
        p = os.path.join(self.dir, name)
        if not os.path.isfile(p):
            return default
        with open(p, encoding="utf-8") as f:
            return json.load(f)

    def save(self, name, obj):
        with open(self.path(name), "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, sort_keys=True)
        return self.path(name)
