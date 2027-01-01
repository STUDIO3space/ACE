"""covers.py: a covering layer lies outside what it covers, in the result as in the reference. No part names: a cover is a part whose rule `places` says covers."""
import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree
NEAR = 10.0      # mm: this close under a cover counts as covered by it
AIR = 0.8        # mm kept between the two (or what the reference has, if less)

def normals(V, F):
    N = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); return N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]

def on_triangles(P, A, B, C):
    """nearest point of each P on its triangle: weights of the three corners"""
    ab, ac, ap = B - A, C - A, P - A; d = lambda x, y: (x * y).sum(1)
    d00, d01, d11, d20, d21 = d(ab, ab), d(ab, ac), d(ac, ac), d(ap, ab), d(ap, ac); q = np.maximum(d00 * d11 - d01 * d01, 1e-12)
    v, w = (d11 * d20 - d01 * d21) / q, (d00 * d21 - d01 * d20) / q; W = np.clip(np.stack([1 - v - w, v, w], 1), 0, None); return W / np.maximum(W.sum(1), 1e-12)[:, None]

def is_cover(B, n): return 'covers' in str(B.rule(n, 'places')) and not B.hc[n]

def pairs(B, n, under):
    """(part under it, its triangle, triangle of the cover, corner weights, gap) for every covered triangle of the reference"""
    V, F = B.ref[n]; c = V[F].mean(1); big = cKDTree(c); lo, hi = V.min(0) - NEAR, V.max(0) + NEAR; out = []
    for m in under:
        U, G = B.ref[m]
        if (U.max(0) < lo).any() or (U.min(0) > hi).any(): continue
        a = U[G].mean(1); k = np.where(((a > lo) & (a < hi)).all(1))[0]
        if not len(k): continue
        j = big.query(a[k], k=6)[1]; j = np.minimum(j, len(F) - 1); best = np.full(len(k), 1e9); J = np.zeros(len(k), int); W = np.zeros((len(k), 3))
        for q in range(j.shape[1]):
            T = V[F[j[:, q]]]; w = on_triangles(a[k], T[:, 0], T[:, 1], T[:, 2]); dist = np.linalg.norm((w[:, :, None] * T).sum(1) - a[k], axis=1); s = dist < best; best[s] = dist[s]; J[s] = j[s, q]; W[s] = w[s]
        gap = (((W[:, :, None] * V[F[J]]).sum(1) - a[k]) * normals(U, G)[k]).sum(1); s = (best < NEAR) & (gap > 0.5 * best) & (gap > 0)
        if s.any(): out.append((m, k[s], J[s], W[s], np.minimum(gap[s], AIR)))
    return out

def lay_over(B, D, rounds=40, say=print):
    """push every cover out where something it covers came through; the push is shared with the cover around it, so it stays one smooth sheet"""
    cov = [n for n in B.ref if is_cover(B, n)]; under = [m for m in B.ref if B.cat[m] in ('muscles', 'skeleton') and m not in set(cov)]; before = after = total = 0
    for n in cov:
        L = pairs(B, n, under)
        if not L: continue
        V0, F = B.ref[n]; _, first, inv = np.unique(np.round(V0, 3), axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); m_ = len(first)
        a = np.vstack([D[m][B.ref[m][1][k]].mean(1) for m, k, *_ in L]); N = np.vstack([normals(D[m], B.ref[m][1])[k] for m, k, *_ in L]); J = np.concatenate([x[2] for x in L]); W = np.vstack([x[3] for x in L]); g = np.concatenate([x[4] for x in L])
        T = inv[F[J]]; X = D[n][first].copy(); X0 = X.copy(); e = inv[np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])]; e = e[e[:, 0] != e[:, 1]]
        A = sparse.csr_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (m_, m_)); A.data[:] = 1.0; A = sparse.diags(1.0 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
        lack = lambda: g - (((W[:, :, None] * X[T]).sum(1) - a) * N).sum(1)
        h = lack(); total += len(h); before += (h > g).sum()
        for r in range(rounds):      # push, then let the whole sheet follow: a cover moves as a sheet, never as single points
            h = lack(); s = h > 0
            if s.sum() < 0.002 * len(h): break
            S = np.zeros((m_, 3)); w = np.zeros(m_); q = W[s] * h[s][:, None]
            for i in range(3): np.add.at(S, T[s, i], q[:, i][:, None] * N[s] * h[s][:, None]); np.add.at(w, T[s, i], q[:, i])
            U = X - X0 + 1.4 * S / np.maximum(w, 1e-9)[:, None]
            for _ in range(8 if r < rounds - 6 else 3): U = 0.5 * U + 0.5 * (A @ U)
            X = X0 + U
        after += (lack() > g).sum(); D[n] = X[inv]
    say('covers %d: covered places that came through %d of %d, now %d' % (len(cov), before, total, after))
