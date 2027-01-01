# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""the plug between trace/body.py (level 1) and ace.pipeline.closest: where the person's options and folders are read. Own file so the switch is one place."""
import os
from .. import closest


def run(body, scans0, cfgj):
    v = (cfgj.get('vitals') or {}).get(body.pid) or (cfgj.get('vitals') or {}).get('*') or {}
    vit = closest.parse_vitals(v.get('age'), v.get('height'), v.get('weight'))
    out = os.path.join(body.dir, 'closest')
    new = closest.plug(body.cfg['db'], body.pid, body.sex, body.ref_pkl, out, scans=scans0 or None, vitals=vit,
                       say=lambda m: body.ev.say('closest body', m, level=1), dbpath=cfgj.get('db') or None, exclude=cfgj.get('exclude') or ())
    return new
