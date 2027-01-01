# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""stretch.py - place each reference part by its own points matched to the SAME STRETCH of its surface (cut parts included).
python -m ace.pipeline.level1.stretch OUTDIR   (OUTDIR holds report.pkl from run.py)
Start = one whole-body fit. Per unit: nearest reference surface to each point, then one turn + one size + shift (never a bend),
held inside the locks of SETTINGS, joints tied to the neighbours' current place. Units without points take a neighbour's move.
Writes table stretch_move and table stretch_check into OUTDIR/markers.db, prints the comparison."""
import sys, os, pickle, sqlite3, json, collections
import numpy as np
from scipy.spatial import cKDTree
from .markers import kabsch, SETTINGS as S
from .stick import stick, global_fit, _apply, _cap_turn
from .close import close_joints

X = dict(iters=25, keep=0.85, min_pts=40, joint_weight=0.15, sweeps=2, joint_close=1.0)


def surface(parts, ids):
    V = []
    for i in ids:
        p = parts[i]; v = np.asarray(p['V'], float); F = np.asarray(p['F']); V += [v, v[F].mean(1)]
    V = np.vstack(V); return V[np.isfinite(V).all(1)]


def fit(tree, ref_s, P, T0, joints):
    """T = (s,R,t) reference -> person. joints: [(ref point, where the neighbour has it)]"""
    s0, R0, t0 = T0; T = T0
    home = None
    for _ in range(X['iters']):
        s, R, t = T
        d, i = tree.query((P - t) @ R / s)            # points taken back into the reference's frame
        k = d <= np.quantile(d, X['keep'])
        A = ref_s[i[k]]; B = P[k]
        if joints:
            n = max(1, int(X['joint_weight'] * len(B) / len(joints)))
            A = np.vstack([A] + [np.tile(j[0], (n, 1)) for j in joints]); B = np.vstack([B] + [np.tile(j[1], (n, 1)) for j in joints])
        s2, R2, _ = kabsch(A, B, True)
        R2 = _cap_turn(R2, R0, S['turn_deg']); s2 = float(np.clip(s2, S['scale_lo'] * s0, S['scale_hi'] * s0))
        ca = A.mean(0); home = _apply(T0, ca) if True else home
        shift = B.mean(0) - home; L = np.linalg.norm(shift)
        if L > 2 * S['joint_shift']: shift *= 2 * S['joint_shift'] / L
        Tn = (s2, R2, home + shift - s2 * R2 @ ca)
        done = np.abs(Tn[2] - T[2]).max() < 0.05 and np.abs(Tn[1] - T[1]).max() < 1e-4
        T = Tn
        if done: break
    return T


def dist(tree, ref_s, P, T):
    s, R, t = T; return tree.query((P - t) @ R / s)[0] * s


def main(argv):
    out = argv[0]; rep = pickle.load(open(os.path.join(out, 'report.pkl'), 'rb'))
    refs = {}; rows = []; checks = []; keep = {}
    grp = {'thigh bones': ('femur',), 'arms': ('humerus', 'radius', 'ulna', 'scapula', 'clavicle'), 'hips': ('hip_bone', 'sacrum'), 'spine': ('vertebra', 'atlas', 'axis_')}
    for person, r in rep.items():
        pk = r['refpkl']
        if pk not in refs: refs[pk] = {p['id']: p for p in pickle.load(open(pk, 'rb'))}
        parts = refs[pk]; ref = r['ref']; kname = r['kname']
        ids = {k: [int(i) for i in k.split('+')] for k in kname}
        pts = collections.defaultdict(list)
        for U in r['by_scan'].values():
            for k, P in U.items(): pts[k].append(P)
        pts = {k: np.vstack(v) for k, v in pts.items() if k in ids}
        pts = {k: v for k, v in pts.items() if len(v) >= X['min_pts']}
        surf = {k: surface(parts, ids[k]) for k in pts}; tree = {k: cKDTree(v) for k, v in surf.items()}
        T0, _ = global_fit(ref['M'], r['ours'])
        nb = collections.defaultdict(list)
        for a, b in ref['links']:
            J = ref['M'].get('J:%s|%s' % (a, b))
            if J is not None: nb[a].append((b, J)); nb[b].append((a, J))
        order = sorted(pts, key=lambda k: -len(pts[k])); T = {}
        for sweep in range(X['sweeps']):
            for k in order:
                joints = [(J, _apply(T[n], J)) for n, J in nb[k] if n in T]
                T[k] = fit(tree[k], surf[k], pts[k], T0, joints)
        T = close_joints(T, ref['links'], ref['M'], set(pts), X['joint_close'])   # last: neighbours meet (shift only)
        src = {k: 'own points' for k in T}; queue = list(order)
        while queue:
            p = queue.pop(0)
            for n, J in nb[p]:
                if n not in T and n in kname:
                    s, R, t = T[p]; T[n] = T[p]; src[n] = 'neighbour'; queue.append(n)
        for k in kname:
            if k not in T: T[k] = T0; src[k] = 'whole-body fit'
        mv = r['moves']
        ways = {'global': lambda k: T0, 'stick': lambda k: mv[k]['T'] if k in mv else T0, 'stretch': lambda k: T[k]}
        for way, f in ways.items():
            d = {k: dist(tree[k], surf[k], pts[k], f(k)) for k in pts}
            for g, keys in [('all', None)] + list(grp.items()):
                ks = [k for k in pts if keys is None or any(q in kname[k] for q in keys)]
                if not ks: continue
                v = np.concatenate([d[k] for k in ks])
                checks.append((person, way, g, len(ks), round(float(np.median(v)), 2), round(float(np.percentile(v, 95)), 2)))
            gaps = [float(np.linalg.norm(_apply(f(a), J) - _apply(f(b), J))) for a in pts for b, J in nb[a] if b in pts and a < b]
            if gaps: checks.append((person, way, 'joint gap', len(gaps), round(float(np.median(gaps)), 2), round(float(np.percentile(gaps, 95)), 2)))
        turn = lambda R: float(np.degrees(np.arccos(np.clip((np.trace(R @ T0[1].T) - 1) / 2, -1, 1))))
        for k, (s, R, t) in T.items():
            at = turn(R) >= S['turn_deg'] - 0.5 or s / T0[0] <= S['scale_lo'] + 0.005 or s / T0[0] >= S['scale_hi'] - 0.005
            rows.append((person, k, kname[k], src[k], len(pts.get(k, ())), float(s), round(turn(R), 1), int(at), json.dumps(R.tolist()), json.dumps(t.tolist())))
        keep[person] = dict(T=T, T0=T0, src=src, pts=pts, ids=ids, refpkl=pk)
        print(person, 'units with points', len(pts), 'of', len(kname), '| stopped at a lock:', sum(x[7] for x in rows if x[0] == person and x[3] == 'own points'))
    c = sqlite3.connect(os.path.join(out, 'markers.db'))
    for t, cols, data in (('stretch_move', 'person,unit,name,source,points,s,turn_deg,at_lock,R,t', rows), ('stretch_check', 'person,way,grp,n,median_mm,p95_mm', checks)):
        c.execute('drop table if exists %s' % t); c.execute('create table %s (%s)' % (t, cols)); c.executemany('insert into %s values (%s)' % (t, ','.join('?' * len(cols.split(',')))), data)
    c.commit(); c.close()
    pickle.dump(keep, open(os.path.join(out, 'stretch.pkl'), 'wb'))
    for x in checks: print('%-12s %-8s %-12s n=%-4d median %-7s p95 %s' % x)


if __name__ == '__main__': main(sys.argv[1:])
