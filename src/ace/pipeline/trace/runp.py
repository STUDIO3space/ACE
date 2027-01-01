# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""points -> start placement and compare. The two functions the one run calls: start_from_points (the overall fit) and score_points (distances).
(The original file also held a one-person command line, W/WP bends with a fixed reference path; the one run does not call it and it is not here.)"""
import numpy as np
from scipy.spatial import cKDTree
from .grp import umeyama, mat, ap, even_pts

def start_from_points(parts, ref, log=print):
    def lm(P, bone):
        c = P.mean(0)
        if not bone: return [c]
        k = max(2, int(0.05 * len(P))); xs = np.argsort(P[:, 0]); ys = np.argsort(P[:, 1])
        return [c, P[xs[:k]].mean(0), P[xs[-k:]].mean(0), P[ys[:k]].mean(0), P[ys[-k:]].mean(0)]
    LB, LAs = [], []; use = [a for a, p in parts.items() if len(p['B']) >= 40 and any(r in ref for r in p['refs'])]
    for a in use:
        p = parts[a]; R = np.vstack([even_pts(ref[r]['V'], ref[r]['F'], 800) for r in p['refs'] if r in ref]); bone = p['kind'] == 'bone'
        LB += lm(p['B'], bone); LAs += lm(R, bone)
    LB = np.array(LB); LA0 = np.array(LAs); best = None
    for sx in (1, -1):
        for sy in (1, -1):
            Rs = np.diag([sx, sy, 1.0]); LA = LA0 @ Rs.T
            s, R, t = umeyama(LA, LB); s = float(np.clip(s, 0.6, 1.4)); t = LB.mean(0) - s * R @ LA.mean(0)
            res = np.median(np.linalg.norm(LB - (s * LA @ R.T + t), axis=1))
            if best is None or res < best[0]: best = (res, mat(s, R, t) @ mat(1, Rs, np.zeros(3)))
    M = best[1]
    bones = [a for a in use if parts[a]['kind'] == 'bone']
    if len(bones) >= 4:
        A = np.vstack([even_pts(ref[r]['V'], ref[r]['F'], 400) for a in bones for r in parts[a]['refs'] if r in ref]); Bp = np.vstack([parts[a]['B'] for a in bones]); tB = cKDTree(Bp)
        for _ in range(25):
            Q = ap(M, A); d, i = tB.query(Q); k = d <= np.quantile(d, 0.7); d2, i2 = cKDTree(Q).query(Bp); k2 = d2 <= np.quantile(d2, 0.7)
            AA = np.vstack([Q[k], Q[i2[k2]]]); BB = np.vstack([Bp[i[k]], Bp[k2]]); s, R, t = umeyama(AA, BB); s = float(np.clip(s, 0.9, 1.1)); t = BB.mean(0) - s * R @ AA.mean(0)
            Mn = mat(s, R, t) @ M
            if np.abs(Mn - M).max() < 1e-4: M = Mn; break
            M = Mn
    return M, use

def score_points(parts, placed, ref, fld_neg, fld, shape_mm, M0=None, box=None):
    """compare = a query by AIM number: p95 of the distance between the part's traced points and its placed reference surface (both ways), volume ratio, folds at the part's surface"""
    rows = []
    for a, p in parts.items():
        if a not in placed: continue
        Vs = placed[a]; Bp = p['B']
        S = np.vstack([even_pts(V, F, 3000, seed=5) for V, F in Vs])
        if box is not None:
            k = ((S > box[0]).all(1) & (S < box[1]).all(1))     # only the reference inside the scanned box is compared: the scan cuts the part
            if k.sum() >= 20: S = S[k]
        d1 = cKDTree(S).query(Bp)[0]; d2 = cKDTree(Bp).query(S)[0]
        rows.append(dict(aim=a, part=p['name'], kind=p['kind'], p95=float(np.percentile(np.concatenate([d1, d2]), 95)), med=float(np.median(np.concatenate([d1, d2]))), n=len(Bp)))
    return rows
