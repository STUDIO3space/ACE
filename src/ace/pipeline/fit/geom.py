"""geom.py: small shared geometry and the per-part checks of the fit step. No part names."""
import numpy as np
from scipy.spatial import cKDTree

NODE = 10.0


def sample(V, spacing=4.0, cap=3000):
    """vertex numbers, about one per spacing-sized cell"""
    _, i = np.unique(np.floor(V / spacing).astype(np.int64), axis=0, return_index=True)
    if len(i) > cap: i = np.random.default_rng(3).choice(i, cap, False)
    return np.sort(i)


def similarity(A, B, w, lo=0.7, hi=1.4):
    """weighted similarity A -> B: (centre A, centre B, sR)"""
    w = w / w.sum(); a = w @ A; b = w @ B; X = A - a; Y = B - b
    U, S, Vt = np.linalg.svd((Y * w[:, None]).T @ X); d = np.array([1.0, 1.0, np.sign(np.linalg.det(U @ Vt)) or 1.0])
    R = (U * d) @ Vt; var = float((w * (X ** 2).sum(1)).sum()); s = float((S * d).sum() / var) if var > 1e-9 else 1.0
    return a, b, R * min(max(s, lo), hi)


def neighbours(ref, contacts, encl, gap=3.0):
    """friends {n: parts it touches, covers or holds}, inner {n: parts it encloses} from the contacts and encl tables"""
    friends, inner = {}, {}
    for (a, b), d in contacts.items():
        if a in ref and b in ref and d['gap'] < gap: friends.setdefault(a, set()).add(b); friends.setdefault(b, set()).add(a)
    for n, lst in encl.items():
        for m, share in lst:
            if share >= .5 and n in ref and m in ref: inner.setdefault(m, set()).add(n)
    for m, i in inner.items(): friends.setdefault(m, set()).update(i)
    return friends, inner


def order_of(rule, inner):
    """covering families after everything else, then the system order, an enclosing part after what it holds"""
    return lambda n: ('covers' in str(rule(n, 'places')), int(rule(n, 'order')), n in inner)


def lies_on(ref, friends, inner, hc, order):
    """what a part lies on: a soft part on its hard neighbours and on what comes before it or what it holds"""
    return {n: {m for m in friends.get(n, ()) if (hc[m] and not hc[n]) or order(m) < order(n) or m in inner.get(n, ())} for n in ref}


def topo(F):
    E = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); t = np.tile(np.arange(len(F)), 3); o = np.lexsort((E[:, 1], E[:, 0])); E, t = E[o], t[o]
    s = (E[1:] == E[:-1]).all(1); return t[:-1][s], t[1:][s]


def fnorm(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def lies_table(ref, lieson):
    """per part: its sample vertices, the other part and vertex under each, the reference distance"""
    rng = np.random.default_rng(2); T = {}
    for n, (V, F) in ref.items():
        fr = sorted(m for m in lieson.get(n, ()) if m in ref)
        if not fr: continue
        i = rng.choice(len(V), min(len(V), 300), False); P = np.vstack([ref[m][0] for m in fr])
        who = np.concatenate([np.full(len(ref[m][0]), k) for k, m in enumerate(fr)]); num = np.concatenate([np.arange(len(ref[m][0])) for m in fr])
        d, j = cKDTree(P).query(V[i]); s = d < 12
        if s.sum() >= 5: T[n] = (i[s], fr, who[j[s]], num[j[s]], d[s])
    return T


def check(ref, T, D, parts=None):
    lies, turned, rough = {}, {}, {}
    for n, (V0, F) in ref.items():
        if n not in D or len(D[n]) != len(V0) or (parts is not None and n not in parts): continue
        V = D[n]; a, b = topo(F); n0, n1 = fnorm(V0, F), fnorm(V, F)
        turned[n] = float(((n0 * n1).sum(1) < 0).mean())
        g0 = np.arccos(np.clip((n0[a] * n0[b]).sum(1), -1, 1)); g1 = np.arccos(np.clip((n1[a] * n1[b]).sum(1), -1, 1))
        rough[n] = float((g1.mean() + .02) / (g0.mean() + .02)) if len(a) else 1.0
        if n in T:
            i, fr, w, num, d0 = T[n]
            if all(m in D for m in fr):
                Q = np.empty((len(i), 3))
                for k, m in enumerate(fr):
                    s = w == k
                    if s.any(): Q[s] = D[m][num[s]]
                lies[n] = float(np.percentile(np.abs(np.linalg.norm(V[i] - Q, axis=1) - d0), 95))
    return lies, turned, rough


def summary(c):
    lies, turned, rough = c; L = np.array(list(lies.values()))
    return 'parts %d; off >3 mm from what they lie on %d of %d (median %.1f); turned triangles %.4f; rougher than 1.3x %d' % (
        len(turned), (L > 3).sum(), len(L), np.median(L) if len(L) else 0, np.mean(list(turned.values())), sum(v > 1.3 for v in rough.values()))


def surface(V, F, n, seed=1):
    """n points on the surface: (points, triangle number, barycentric)"""
    a = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1); rng = np.random.default_rng(seed)
    t = rng.choice(len(F), n, p=a / a.sum()); u = rng.random((n, 2)); k = u.sum(1) > 1; u[k] = 1 - u[k]
    w = np.stack([1 - u.sum(1), u[:, 0], u[:, 1]], 1); return np.einsum('nk,nki->ni', w, V[F[t]]), t, w
