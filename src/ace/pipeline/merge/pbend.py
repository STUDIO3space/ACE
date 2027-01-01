# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""merge-group, built from POINTS only (no image or label volume in the bend).
points of a person = outline points per traced part (tid = AIM number), each with a weight (sharpness = 1 / voxel size).
The reference body, placed by the start, is bent ONCE by all points at once: a smooth field, built by composing small smooth steps
(each step has a gradient below 1, so no folds); parts with no points move with the body (the field carries all reference parts).
Then each part is finished on its own points (small field, same method), W then WP."""
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

class Field:
    """displacement field U on a grid (mm); phi(x) = x + U(x)"""
    def __init__(self, lo, hi, h):
        self.h = h; self.lo = np.asarray(lo, float); self.shape = tuple(np.ceil((np.asarray(hi) - self.lo) / h).astype(int) + 1)
        self.U = np.zeros((3,) + self.shape, np.float32)
    def sample(self, P, U=None):
        U = self.U if U is None else U; c = ((np.asarray(P) - self.lo) / self.h).T
        return np.stack([ndi.map_coordinates(U[k], c, order=1, mode='nearest') for k in range(3)], 1)
    def push(self, P): return np.asarray(P) + self.sample(P)
    def compose(self, S):
        """U <- U + S(x + U(x)): new field = step after current"""
        idx = np.indices(self.shape).astype(np.float32); c = idx + self.U / self.h
        for k in range(3): self.U[k] += ndi.map_coordinates(S[k], c, order=1, mode='nearest')
    def jac_neg(self):
        g = [np.gradient(self.U[k], self.h) for k in range(3)]
        J = np.zeros(self.shape, np.float32)
        a = [[g[i][j] + (1 if i == j else 0) for j in range(3)] for i in range(3)]
        J = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0]) + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
        return J <= 0
    def neg_at(self, P, neg):
        i = np.clip(np.rint((np.asarray(P) - self.lo) / self.h).astype(int), 0, np.array(self.shape) - 1); return neg[tuple(i.T)]

def forces(Q, A_t, B, w_B, d0, box=None, fade=0.0):
    """for one part: current placed reference points Q (n,3) and traced points B (m,3): pull both ways (nearest same-part point), robust weights"""
    out = []
    d, i = cKDTree(B).query(Q); r = B[i] - Q; w = w_B[i] / (1 + (d / d0) ** 2)
    if box is not None:
        if fade > 0: w = w * np.clip(np.minimum(Q - box[0], box[1] - Q).min(1) / fade, 0, 1)   # the pull fades out toward the edge of what was scanned, it does not stop at it
        else: w = w * ((Q > box[0]).all(1) & (Q < box[1]).all(1))
    out.append((Q, r, w))
    d2, j = cKDTree(Q).query(B); r2 = B - Q[j]; w2 = w_B / (1 + (d2 / d0) ** 2); out.append((Q[j], r2, w2))
    return out

def step_field(fld, items, sigma_mm, alpha=0.6, tau_rel=0.02):
    """normalized-convolution average of the residuals (sparse forces -> smooth step), capped so the step has gradient < 0.6"""
    Pq = np.vstack([p for p, r, w in items]); R = np.vstack([r for p, r, w in items]); W = np.concatenate([w for p, r, w in items])
    idx = np.clip(np.rint((Pq - fld.lo) / fld.h).astype(int), 0, np.array(fld.shape) - 1); flat = np.ravel_multi_index(idx.T, fld.shape); n = int(np.prod(fld.shape))
    den = np.bincount(flat, W, n).reshape(fld.shape).astype(np.float32); sg = sigma_mm / fld.h
    Gd = ndi.gaussian_filter(den, sg, mode='constant'); tau = tau_rel * Gd.max() + 1e-9
    S = np.empty_like(fld.U)
    for k in range(3):
        num = np.bincount(flat, W * R[:, k], n).reshape(fld.shape).astype(np.float32)
        S[k] = alpha * ndi.gaussian_filter(num, sg, mode='constant') / (Gd + tau)
    mag = np.sqrt((S ** 2).sum(0)); cap = 0.5 * sigma_mm
    f = np.minimum(1.0, cap / np.maximum(mag, 1e-9)); S *= f
    for _ in range(6):                      # the step itself must not fold: scale it down until the smallest Jacobian of the step is above 0.4
        g = [np.gradient(S[k], fld.h) for k in range(3)]; a = [[g[i][j] + (1 if i == j else 0) for j in range(3)] for i in range(3)]
        J = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0]) + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
        if J.min() > 0.4: break
        S *= 0.6
    return S, float(np.median(mag[Gd > 0.2 * Gd.max()])) if (Gd > 0.2 * Gd.max()).any() else 0.0

def bend_whole(parts, lo, hi, h=6.0, sched=((48, 5), (32, 5), (22, 5), (15, 5), (10, 5)), log=print):
    """parts: dict tid -> (A placed reference surface points (n,3), B traced points (m,3), w (m,), box, fade). returns Field"""
    fld = Field(lo, hi, h)
    for sg, its in sched:
        for it in range(its):
            items = []
            for t, (A, B, w, box, fade) in parts.items():
                items += forces(fld.push(A), A, B, w, d0=1.5 * sg + 6, box=box, fade=fade)
            S, m = step_field(fld, items, sg); fld.compose(S)
        log('sigma %d mm: median step %.2f mm' % (sg, m))
    return fld

def finish_part(V_pl, A, B, w, box=None, fade=0.0, M0=None, wM=0.0, h=4.0, sched=((12, 3), (8, 3), (5, 2)), pad=30):
    """one part on its own points: small field around the part, same method. returns pushed vertices and folds counted at the part's points"""
    allp = np.vstack([V_pl, B]); lo = allp.min(0) - pad; hi = allp.max(0) + pad
    fld = Field(lo, hi, h)
    for sg, its in sched:
        for _ in range(its):
            it = forces(fld.push(A), A, B, w, d0=1.5 * sg + 4, box=box, fade=fade)
            if M0 is not None and len(M0): Q = fld.push(M0); it.append((Q, M0 - Q, np.full(len(M0), wM)))     # the contact places with its neighbours stay where the bend put them
            S, _m = step_field(fld, it, sg); fld.compose(S)
    neg = fld.jac_neg()
    return fld.push(V_pl), int(fld.neg_at(A, neg).sum()), fld
