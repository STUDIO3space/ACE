# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""python -m ace.pipeline.trace.after_cut BODYDIR PERSON REF.pkl MOVES.pkl : level 1 AFTER the cut matching (l1-stretch moves: per unit scale s, turn R, shift t; v' = s*v@R.T+t).
Writes BODYDIR/PERSON/body-L1-cut.pkl {reference name: (V, F)} and placed-cut.pkl {placedS: {unit: [(V, F)]}, kinds, M} for the sheet. Reference parts of no unit follow the overall fit (placed.pkl M)."""
import sys, os, pickle, numpy as np
KIND = {'skeleton': 'bone', 'muscles': 'muscle', 'viscera': 'organ', 'cardiovascular': 'vessel', 'joints': 'disc', 'nervous': 'nerve', 'lymphoid': 'organ'}
if __name__ == '__main__':
    body, person, refpkl, movesf = sys.argv[1:5]
    d = pickle.load(open(os.path.join(body, person, 'placed.pkl'), 'rb')); M = d['M']
    parts = pickle.load(open(refpkl, 'rb')); mv = pickle.load(open(movesf, 'rb'))
    unit_of = {int(i): u for u, ids in mv['ids'].items() for i in ids}
    out = {}; placed = {}; kinds = {}; n_unit = n_follow = 0
    for p in parts:
        if p['V'] is None: continue
        V = np.asarray(p['V'], float); u = unit_of.get(int(p['id']))
        if u is not None and u in mv['T']:
            s, R, t = mv['T'][u]; W = s * V @ np.asarray(R).T + np.asarray(t); n_unit += 1
            if p.get('cat') != 'skin': placed.setdefault(u, []).append((W, p['F'])); kinds[u] = KIND.get(p.get('cat'), 'organ')
        else: W = V @ M[:3, :3].T + M[:3, 3]; n_follow += 1
        out[p['name'].lower()] = (W, p['F'])
    pickle.dump(out, open(os.path.join(body, person, 'body-L1-cut.pkl'), 'wb'))
    pickle.dump(dict(placedS=placed, kinds=kinds, M=M, names={u: u for u in placed}), open(os.path.join(body, person, 'placed-cut.pkl'), 'wb'))
    print(person, 'parts moved by their own unit', n_unit, ', following the overall fit', n_follow)
