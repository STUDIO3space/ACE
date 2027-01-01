# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""hang.py MOVES.pkl REF.pkl OUT.pkl : parts with no points of their own hang from the joint of their scanned neighbour, in the reference's own pose
(whole-body turn and size), never copying that neighbour's full turn. Left and right unscanned parts so get the same turn and size.
Works on any moves.pkl {T, ids, src}; seconds, no refit.
usage: python -m ace.pipeline.level1.hang MOVES.pkl REF.pkl OUT.pkl"""
import sys, pickle, time, numpy as np
from .markers import ref_links, contact, SETTINGS as S
from scipy.spatial import cKDTree


def main(argv):
    t0 = time.time()
    mv = pickle.load(open(argv[0], 'rb')); parts = {p['id']: p for p in pickle.load(open(argv[1], 'rb'))}
    T, ids, src = mv['T'], mv['ids'], mv['src']
    units = {}
    for u in T:
        P = np.vstack([np.asarray(parts[i]['V'], float) for i in ids[u]]); P = P[np.isfinite(P).all(1)]
        units[u] = (ids[u], P[::max(1, int(np.ceil(len(P) / S['max_ref_pts'])))])
    own = [u for u in units if src[u] == 'own points']
    U, _, Vt = np.linalg.svd(sum(T[u][1] for u in own)); R0 = U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt   # the body's mean turn
    s0 = float(np.median([T[u][0] for u in own]))
    nb = {}
    for a, b in ref_links(units): nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
    free = set(units) - set(own); done = set(); alone = 0
    for start in sorted(free):
        if start in done: continue
        group = [start]; done.add(start); q = [start]; offs = []
        while q:
            c = q.pop()
            for n in nb.get(c, []):
                if n in free:
                    if n not in done: done.add(n); group.append(n); q.append(n)
                else:                       # the joint with a scanned neighbour: where that neighbour has it
                    r = contact(units[n][1], units[c][1], cKDTree(units[n][1]), cKDTree(units[c][1]), S['near_ref'], S['near_pad'])
                    if r:
                        s, R, t = T[n]; offs.append(s * R @ r[0] + t - s0 * R0 @ r[0])
        if not offs: alone += len(group); continue      # touches nothing scanned: left as it was
        t = np.mean(offs, 0)
        for c in group: T[c] = (s0, R0, t); src[c] = 'hung from joint'
    pickle.dump(mv, open(argv[2], 'wb'))
    print('hung', sum(v == 'hung from joint' for v in src.values()), 'left as before', alone, 'seconds %.1f' % (time.time() - t0))


if __name__ == '__main__': main(sys.argv[1:])
