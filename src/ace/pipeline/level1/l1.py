# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""l1.py POINTS.db PERSON REF.pkl OUTDIR : level 1 for one person - every part with points (and the skeleton) moved, turned, sized. No bending.
Needs numpy, scipy. Result: OUTDIR/moves.pkl {T: {unit: (s,R,t)} reference->person, v' = s*v@R.T+t; ids: {unit: [reference part ids]}; src}
and OUTDIR/check.txt: PASS/FAIL (no mirror, turn and size inside the locks).
usage: python -m ace.pipeline.level1.l1 POINTS.db PERSON REF.pkl OUTDIR"""
import sys, os, pickle, numpy as np
from . import run, gate, stretch
from .markers import SETTINGS as S


def main(argv):
    db, person, ref, out = argv[0], argv[1], argv[2], argv[3]
    a, b = os.path.join(out, 'markers'), os.path.join(out, 'gated')
    run.main([db, a, person + ':' + ref]); gate.main([a, b, db]); stretch.main([b])
    s = pickle.load(open(os.path.join(b, 'stretch.pkl'), 'rb'))[person]
    pickle.dump(dict(T=s['T'], ids=s['ids'], src=s['src']), open(os.path.join(out, 'moves.pkl'), 'wb'))
    s0, R0, _ = s['T0']; turns = []; sizes = []; mirrored = 0
    for u, (sc, R, t) in s['T'].items():
        mirrored += np.linalg.det(R) < 0
        turns.append(np.degrees(np.arccos(np.clip((np.trace(R @ R0.T) - 1) / 2, -1, 1)))); sizes.append(sc / s0)
    whole = np.degrees(np.arccos(np.clip((np.trace(R0) - 1) / 2, -1, 1)))
    ok = mirrored == 0 and np.linalg.det(R0) > 0 and max(turns) <= S['turn_deg'] + 0.1 and min(sizes) >= S['scale_lo'] - 1e-3 and max(sizes) <= S['scale_hi'] + 1e-3 and whole < 30 and 0.6 < s0 < 1.4
    txt = '%s %s parts %d mirrored %d | whole body turn %.1f deg size %.3f | part turn max %.1f deg, size %.3f-%.3f of whole body' % (
        'PASS' if ok else 'FAIL', person, len(s['T']), mirrored, whole, s0, max(turns), min(sizes), max(sizes))
    open(os.path.join(out, 'check.txt'), 'w').write(txt + '\n'); print(txt)


if __name__ == '__main__': main(sys.argv[1:])
