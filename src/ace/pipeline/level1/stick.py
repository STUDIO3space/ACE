# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""stick.py - step 3: the stick figure. Reference markers are set to the person's markers along the links.
Tree over the links, root = the unit with most links. Each unit gets one move x -> J + s R (x - J_ref) where J = its joint with the parent:
 - the person's joint marker if measured, else where the parent's move puts the reference joint (joints stay joined);
 - turn and length from the person's markers of that unit (center, ends, other joints) seen from the joint; a unit with none inherits its parent's turn ('neighbour', marked as such).
Output: moves per unit and the figure's markers (measured or from neighbours)."""
import numpy as np
from .markers import kabsch, rot_between, SETTINGS as S
import os
FREE = bool(os.environ.get('STICK_FREE'))     # limits off, only to compare


def _cap_turn(R, R0, deg):
    """R, but no further than deg from R0"""
    D = R @ R0.T; a = float(np.arccos(np.clip((np.trace(D) - 1) / 2, -1, 1))); m = np.radians(deg)
    if a <= m: return R
    v = np.array([D[2, 1] - D[1, 2], D[0, 2] - D[2, 0], D[1, 0] - D[0, 1]]); n = np.linalg.norm(v)
    if n < 1e-9: return R0
    v = v / n; K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return (np.eye(3) + np.sin(m) * K + (1 - np.cos(m)) * K @ K) @ R0


def _apply(T, x): s, R, t = T; return s * (np.asarray(x) @ R.T) + t


def global_fit(refM, perM):
    sh = [m for m in perM if m in refM]
    if len(sh) < 3: return (1.0, np.eye(3), np.zeros(3)), []
    A = np.array([refM[m] for m in sh]); B = np.array([perM[m] for m in sh]); keep = np.ones(len(sh), bool)
    for _ in range(4):          # drop what sits far from the fit (a part in another pose) and fit again
        T = kabsch(A[keep], B[keep], True); d = np.linalg.norm(_apply(T, A) - B, axis=1)
        k2 = d <= max(np.median(d) * 2.5, 5.0)
        if k2.sum() < 3 or (k2 == keep).all(): break
        keep = k2
    return T, [m for m, k in zip(sh, keep) if k]


def stick(ref, perM, root=None):
    """ref: dict links, M (reference markers). perM: {marker: xyz} measured on the person (only 'measured' ones; never the ones to be predicted).
    returns moves {unit: dict(T, parent, source, n)} and figure {marker: (xyz, source)}"""
    refM = ref['M']; units = sorted({m.split(':')[1].split('|')[0] for m in refM} | {u for l in ref['links'] for u in l})
    nb = {}
    for a, b in ref['links']: nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
    T0, used = global_fit(refM, perM)
    jm = lambda a, b: 'J:%s|%s' % (a, b) if 'J:%s|%s' % (a, b) in refM else 'J:%s|%s' % (b, a)
    # root: most links among the units that have a person marker
    have = {m.split(':')[1].split('|')[0] for m in perM}
    cand = [u for u in units if u in have] or units
    root = root or max(cand, key=lambda u: len(nb.get(u, [])))
    moves = {root: dict(T=T0, parent=None, source='global fit on %d markers' % len(used), n=len(used))}
    own = {}
    for m in refM:
        for u in (m.split(':')[1].split('|') if m[0] == 'J' else [m.split(':')[1]]): own.setdefault(u, []).append(m)
    seen = {root}; queue = [root]
    while queue:
        p = queue.pop(0); Tp = moves[p]['T']
        for c in sorted(nb.get(p, [])):
            if c in seen: continue
            seen.add(c); queue.append(c); J = jm(p, c)
            if J not in refM: moves[c] = dict(T=Tp, parent=p, source='neighbour (no joint marker)', n=0); continue
            Jr = refM[J]; Jq = _apply(Tp, Jr); Jp = perM[J] if J in perM else Jq
            if not FREE and np.linalg.norm(Jp - Jq) > S['joint_shift']: Jp = Jq + (Jp - Jq) * S['joint_shift'] / np.linalg.norm(Jp - Jq)
            ms = [m for m in own.get(c, []) if m != J and m in perM and np.linalg.norm(refM[m] - Jr) > 3.0]
            if not ms:
                Rp = Tp[1]; s = Tp[0]; moves[c] = dict(T=(s, Rp, Jp - s * Rp @ Jr), parent=p, source='neighbour', n=0); continue
            a = np.array([refM[m] - Jr for m in ms]); b = np.array([perM[m] - Jp for m in ms])
            Rp = Tp[1]
            if len(ms) >= 2 and np.linalg.svd(a - a.mean(0), compute_uv=False)[1] > 3.0:
                s, R, _ = kabsch(np.vstack([a, [0, 0, 0]]), np.vstack([b, [0, 0, 0]]), True)
            else:       # one line: the turn that lays the parent's turned line on the person's line, twist kept from the parent
                av = a.mean(0); bv = b.mean(0); R = rot_between(Rp @ av, bv) @ Rp; s = float(np.linalg.norm(bv) / max(np.linalg.norm(av), 1e-9))
            if not FREE:
                R = _cap_turn(R, T0[1], S['turn_deg']); s = float(np.clip(s, S['scale_lo'] * T0[0], S['scale_hi'] * T0[0]))
            moves[c] = dict(T=(s, R, Jp - s * R @ Jr), parent=p, source='markers', n=len(ms))
    for u in units:      # a unit the links do not reach (no link at all) keeps the global fit
        if u not in moves: moves[u] = dict(T=T0, parent=None, source='neighbour (not linked)', n=0)
    fig = {}
    for m, x in refM.items():
        us = m.split(':')[1].split('|') if m[0] == 'J' else [m.split(':')[1]]
        u = next((q for q in us if moves[q]['parent'] is not None or q == root), us[-1])
        fig[m] = (_apply(moves[u]['T'], x), 'measured' if m in perM else 'from neighbours')
    return moves, fig
