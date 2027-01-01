"""carry.py: from the fitted bones, move every soft part from its CLEAN reference shape. No part names."""
import numpy as np, time
from scipy import sparse
from scipy.spatial import cKDTree
from . import geom, warp, cuts
SMALL = 30.0     # mm: a part no longer than this moves as one piece with what it lies on
THIN = 8.0       # mm: a longer part whose two cross sizes are no more than this follows its middle line
H = 12.0         # grid spacing of the field (mm)
SMOOTH = 0.3
SOFT_W = 1.0     # pull of a measured soft part's scan points against a bone point (1.0)
ROUNDS = 6
REACH = 60.0     # mm: how far a measured part pulls what lies around it
NEAR_BONE = 12.0 # mm: below this distance a bone alone decides
TANGENT = 0.2    # share of the sideways pull kept: a surface is drawn along its normal to the points, not dragged along itself

def extent(V):
    X = V - V.mean(0); P = np.linalg.svd(X, full_matrices=False)[2]; return np.ptp(X @ P.T, axis=0)

def one_piece(B, n, D):
    """the part's own reference shape under one turn, shift, size that best follows the field where it touches what it lies on"""
    V0 = B.ref[n][0]; fr = [m for m in B.lieson.get(n, ()) if m in B.ref]; w = np.ones(len(V0))
    if fr:
        d = cKDTree(np.vstack([B.ref[m][0] for m in fr])).query(V0)[0]; w = 1.0 / (1.0 + (d / 3.0) ** 2)
    a, b, M = geom.similarity(V0, D[n], w, 0.6, 1.6); return b + (V0 - a) @ M.T

def smoothed(B, n, D, ok, steps=(2, 4, 8, 16, 32, 64, 128)):
    """a rough part stays where the field put it: only the motion inside it is evened out over its own surface, just enough to pass the check"""
    V0, F = B.ref[n]; _, first, inv = np.unique(np.round(V0, 3), axis=0, return_index=True, return_inverse=True); inv = inv.ravel(); m = len(first)
    e = inv[np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])]; e = e[e[:, 0] != e[:, 1]]
    A = sparse.csr_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (m, m)); A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel(); A = sparse.diags(1.0 / np.maximum(deg, 1)) @ A
    a, b, M = geom.similarity(V0, D[n], np.ones(len(V0)), 0.6, 1.6); rest = b + (V0 - a) @ M.T; U = (D[n] - rest)[first]; done = 0
    for k in steps:
        while done < k: U = np.where(deg[:, None] > 0, 0.5 * U + 0.5 * (A @ U), U); done += 1
        V = rest + U[inv]
        if ok(V): return V
    return None

def whole_part(M, P, rounds=15):
    """a part whose outline has no cut end: centre and size in each direction from the outline, then turn, shift and size by near points, both ways"""
    lo, hi = np.percentile(M, [1, 99], axis=0); a, b = np.percentile(P, [1, 99], axis=0)
    size = (b - a) / np.maximum(hi - lo, 1e-6)
    if size.min() < 0.7 or size.max() > 1.45: return None      # the outline is not the whole part after all (or holds more than it): near points only
    X = (a + b) / 2 + (M - (lo + hi) / 2) * size; tp = cKDTree(P)
    for _ in range(rounds):
        j = cKDTree(X).query(P)[1]; k = tp.query(X)[1]; c, d, G = geom.similarity(np.vstack([X[j], X]), np.vstack([P, P[k]]), np.r_[np.full(len(P), 1.0 / len(P)), np.full(len(X), 1.0 / len(X))], 0.9, 1.1)
        X = d + (X - c) @ G.T
    return X

def part_to_cut(M, P, p, n, step=12.0):
    """a part the scan cuts off once: the seen stretch, from its natural end to the cut, goes whole to its outline, level by level (centre and size of every level, evened out along the part).
    Returns the places before the cut and where each goes, or None"""
    h, g = (M - p) @ n, (P - p) @ n; k = np.where(h < 0)[0]
    if len(k) < 50 or len(P) < 50: return None
    end, end2 = np.percentile(h[k], 1), np.percentile(g, 1)
    if end > -2 * step or end2 > -2 * step or not 0.6 < end2 / end < 1.6: return None
    e1 = np.cross(n, [1.0, 0, 0] if abs(n[0]) < .9 else [0, 1.0, 0]); e1 /= np.linalg.norm(e1); C = np.stack([e1, np.cross(n, e1)], 1)
    hk = h[k] * end2 / end; A, Q = (M[k] - p) @ C, (P - p) @ C; at, box = [], []
    for c in np.arange(end2 + step / 2, 0, step):
        a, q = np.abs(hk - c) < step, np.abs(g - c) < step
        if a.sum() < 8 or q.sum() < 8: continue
        la, ha, lq, hq = (np.percentile(Z, s, axis=0) for Z, s in ((A[a], 3), (A[a], 97), (Q[q], 3), (Q[q], 97)))
        at.append(c); box.append(np.r_[(la + ha) / 2, (lq + hq) / 2, np.clip((hq - lq) / np.maximum(ha - la, 3.0), 0.6, 1.8)])
    if len(at) < 3: return None
    box = np.array(box); box = np.array([np.average(box, axis=0, weights=np.exp(-.5 * ((np.array(at) - c) / step) ** 2)) for c in at])
    b = np.stack([np.interp(hk, at, box[:, i]) for i in range(6)], 1)
    return k, p + hk[:, None] * n + (b[:, 2:4] + (A - b[:, :2]) * b[:, 4:]) @ C.T

def carry(B, bones, say=print):
    move = motion(B, bones, list(zip(B.outlines, B.cuts)), say)
    D = {n: (bones[n] if n in bones else move(V)) for n, (V, F) in B.ref.items()}
    for n in D:
        if B.hc[n] and n not in bones: D[n] = one_piece(B, n, D)      # a hard part without a joint: whole, where the body around it went
    say('soft parts carried %d' % (len(B.ref) - len(bones)))
    return D, move

def with_the_bones(f, ref, bones, say=print):
    """what lies around a bone goes with that bone, as one piece with it (its own turn, shift and size); between bones it is shared by how near each one is. On the grid of the field"""
    nx, ny, nz = f.n; g = f.lo + f.h * np.stack(np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing='ij'), -1).reshape(-1, 3)
    body = np.vstack([V[::max(1, len(V) // 3000)] for V, F in ref.values()]); k = np.where(cKDTree(body).query(g, distance_upper_bound=3 * f.h, workers=-1)[0] < np.inf)[0]
    Z = g[k]; top = np.zeros((len(k), 3)); all_w = np.zeros(len(k))
    for n in bones:
        V = ref[n][0]; a, b, G = geom.similarity(V, bones[n], np.ones(len(V)), 0.5, 2.0); d = cKDTree(V[geom.sample(V, 4.0, 10 ** 9)]).query(Z, workers=-1)[0]
        w = extent(V).max() / (d + NEAR_BONE) ** 4; top += w[:, None] * (b + (Z - a) @ G.T - Z); all_w += w
    U = np.zeros((len(g), 3)); U[k] = top / all_w[:, None]; rest = np.ones(len(g), bool); rest[k] = False
    if rest.any(): U[rest] = U[k][cKDTree(Z).query(g[rest], workers=-1)[1]]
    return lambda X: X + f.weights(X) @ U

def motion(B, bones, outlines, say=print):
    t = time.time(); ref = B.ref
    allV = np.vstack([V for V, F in ref.values()]); lo, hi = allV.min(0), allV.max(0)
    X = np.vstack([ref[n][0] for n in bones]); Y = np.vstack([bones[n] for n in bones]); i = geom.sample(X, 3.0, 10 ** 9); X, Y = X[i], Y[i]
    f = warp.Field(lo, hi, H, SMOOTH, REACH); base = with_the_bones(f, ref, bones, say)      # the field holds only what the scan shows beyond that, and ends REACH away from it: what no scan shows keeps its natural shape on its bone
    U = Y - base(X); w = np.ones(len(X))
    its = f.fit(X, U, w); say('field: grid %s, %d bone points, solved %s, %.0f s' % (f.n.tolist(), len(X), its, time.time() - t))
    move = lambda Z: base(Z) + (f.at(Z) - Z)
    # measured soft parts: scan points pull the field where they are
    soft = [(R, P, c) for (R, P), c in outlines if not any(B.hc[r] for r in R)]
    samp = []
    for R, P, c in soft:
        V0 = np.vstack([ref[r][0] for r in R]); off = np.cumsum([0] + [len(ref[r][0]) for r in R[:-1]]); F = np.vstack([ref[r][1] + o for r, o in zip(R, off)])
        S, tri, bw = geom.surface(V0, F, max(400, min(3000, len(P) // 2))); samp.append((S, P, tri, F, V0, c, move(S)))
    for it in range(int(ROUNDS)):
        XS, US, WS = [], [], []; dist = []
        for S, P, tri, F, V0, ends, M0 in samp:
            if it == 0 and not ends:                       # first the whole part goes to its whole outline, however far that is; the near-point rounds after it only reach a few mm
                T = whole_part(move(S), P)
                if T is not None: XS.append(S); US.append(T - base(S)); WS.append(np.full(len(S), SOFT_W)); dist.append(np.median(cKDTree(move(S)).query(P)[0])); continue
            if it == 0 and len(ends) == 1:                 # cut off once: the same up to the cut
                got = part_to_cut(move(S), P, *ends[0])
                if got is not None: k, T = got; XS.append(S[k]); US.append(T - base(S[k])); WS.append(np.full(len(k), SOFT_W)); dist.append(np.median(cKDTree(move(S)).query(P)[0])); continue
            M = move(S); MV = move(V0); N = np.cross(MV[F[tri, 1]] - MV[F[tri, 0]], MV[F[tri, 2]] - MV[F[tri, 0]]); N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
            d, j = cKDTree(M).query(P); dist.append(np.median(d))
            lim = max(8.0, 30.0 / (it + 1)); k = d < lim
            if k.sum() < 30: continue
            # per matched surface point: mean of the scan points that chose it, so dense tracings do not outweigh bones
            u, inv = np.unique(j[k], return_inverse=True); c = np.bincount(inv)
            T = np.stack([np.bincount(inv, P[k][:, q]) / c for q in range(3)], 1)
            e = T - M[u]; en = (e * N[u]).sum(1)[:, None] * N[u]; T = M[u] + en + TANGENT * (e - en)
            k2, T2 = cuts.seen_pairs(M, P, ends, lim); q = ~np.isin(k2, u); k2, T2 = k2[q], T2[q]      # back: the seen surface, natural ends too, lies on the scan
            if len(k2): e = T2 - M[k2]; en = (e * N[k2]).sum(1)[:, None] * N[k2]; XS.append(S[k2]); US.append(M[k2] + en + TANGENT * (e - en) - base(S[k2])); WS.append(np.full(len(k2), SOFT_W))
            if it and ends:                                # past a cut: on from the cut at the person's own size to the natural end
                k3, T3 = cuts.go_on(M0, M, ends)
                if len(k3): XS.append(S[k3]); US.append(T3 - base(S[k3])); WS.append(np.full(len(k3), SOFT_W * .5))
            XS.append(S[u]); US.append(T - base(S[u])); WS.append(np.full(len(u), SOFT_W))
        its = f.fit(np.vstack([X] + XS), np.vstack([U] + US), np.concatenate([w] + WS))
        say('round %d: %d measured soft outlines, scan to part median %.2f mm before this round, %s, %.0f s' % (it + 1, len(samp), np.median(dist), its, time.time() - t))
    return move

def along_line(V0, move, step=6.0):
    """a thin long part: its middle line (means of slices along its length) is carried by the field, every cross section keeps its shape, turned with the line"""
    m = V0.mean(0); ax = np.linalg.svd(V0 - m, full_matrices=False)[2][0]; t = (V0 - m) @ ax; n = max(3, int(np.ptp(t) / step) + 1)
    k = np.minimum(((t - t.min()) / (np.ptp(t) + 1e-9) * n).astype(int), n - 1); use = np.unique(k)
    c = np.array([V0[k == i].mean(0) for i in use]); tc = np.array([t[k == i].mean() for i in use]); c2 = move(c)
    def tangent(p): d = np.gradient(p, axis=0); return d / np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    a, b = tangent(c), tangent(c2)
    # the turn of the whole part (twist), then at each place the smallest extra turn that lays the old direction on the new one
    _, _, G = geom.similarity(V0, move(V0), np.ones(len(V0)), 0.6, 1.6); U, _, Vt = np.linalg.svd(G); G = U @ Vt
    R = []
    for x, y in zip(a @ G.T, b):
        v = np.cross(x, y); co = float(x @ y); K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); R.append((np.eye(3) + K + K @ K / max(1 + co, 1e-6)) @ G)
    R = np.array(R); P = np.stack([np.interp(t, tc, c[:, q]) for q in range(3)], 1); P2 = np.stack([np.interp(t, tc, c2[:, q]) for q in range(3)], 1)
    Rv = np.stack([np.stack([np.interp(t, tc, R[:, i, j]) for j in range(3)], 1) for i in range(3)], 1)
    return P2 + np.einsum('nij,nj->ni', Rv, V0 - P)

def kept_if_better(B, D, n, V):
    """a shape rule replaces the field's answer for one part only where that part is then no worse: no more turned triangles, no rougher"""
    V0, F = B.ref[n]
    a = geom.check({n: (V0, F)}, {}, {n: D[n]}); b = geom.check({n: (V0, F)}, {}, {n: V})
    if b[1][n] <= a[1][n] and b[2][n] <= max(a[2][n] + 0.02, 1.0): D[n] = V; return True
    return False

def thin_parts(B, D, bones, move, small=SMALL, thin=THIN):
    n_ = 0
    for n, (V0, F) in B.ref.items():
        if n in bones: continue
        e = extent(V0)
        if e.max() > small and np.sort(e)[1] <= thin: n_ += kept_if_better(B, D, n, along_line(V0, move))
    return n_

def small_parts(B, D, bones, small=SMALL):
    n_ = 0
    for n, (V0, F) in B.ref.items():
        if n not in bones and extent(V0).max() <= small: n_ += kept_if_better(B, D, n, one_piece(B, n, D))
    return n_
