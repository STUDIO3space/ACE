"""cuts.py: ONE RULE FOR EVERY TRACED PART (bone, muscle, organ, vessel): where the scan cuts a part, and which of its ends are its natural ones. No part names.
A cut is a place and the way out of the scan (table `cut` of points.db, state open = no other scan of the person goes on there).
  inside every open cut   = seen: the part's surface has to lie on its scan points BOTH ways, so its natural ends come to lie where the scan shows them
  beyond an open cut      = not seen: nothing there is matched to the scan; the part goes on from the cut at the person's own size to its natural end (its joint or attachment)"""
import numpy as np
from scipy.spatial import cKDTree
EDGE = 3.0       # mm: this close to a cut counts as the cut itself
BAND = 25.0      # mm before a cut that say how the person differs there
TRIM = 80        # percent of the seen surface that must be answered by scan points (a tracing has holes)


def read(db, person):
    """{outline number: [(place, way out)]} of the open cuts; the same cut seen in several scans is one"""
    out = {}
    if db is None or not db.execute("select 1 from sqlite_master where name='cut'").fetchone(): return out
    for aim, x, y, z, a, b, c in db.execute("select aim,x,y,z,nx,ny,nz from cut where person=? and state='open' order by aim,scan,cut_no", (person,)):
        p, n = np.array([x, y, z], float), np.array([a, b, c], float); n /= max(np.linalg.norm(n), 1e-9)
        L = out.setdefault(aim, [])
        for i, (p0, n0) in enumerate(L):
            if n0 @ n > .9 and np.linalg.norm(p - p0) < 40:
                if (p - p0) @ n > 0: L[i] = (p, n)      # the scan that goes on furthest
                break
        else: L.append((p, n))
    return out


def beyond(X, cuts):
    """mm past the nearest open cut (negative = seen)"""
    return np.max([(X - p) @ n for p, n in cuts], axis=0) if cuts else np.full(len(X), -1e9)


def seen_pairs(M, P, cuts, lim=None):
    """the seen surface places and the scan point each has to lie on"""
    k = np.where(beyond(M, cuts) < -EDGE)[0]
    if len(k) < 20: return k[:0], M[:0]
    d, j = cKDTree(P).query(M[k]); q = d <= (np.percentile(d, TRIM) if lim is None else min(lim, np.percentile(d, TRIM)))
    return k[q], P[j[q]]


def go_on(M0, M, cuts):
    """places past a cut: where the bones alone would put them (M0) plus what the person showed at the cut (M - M0 there), fading out toward the natural end"""
    K, T = [], []
    for p, n in cuts:
        h = (M0 - p) @ n; past = np.where(h > 0)[0]; near = np.where((h <= 0) & (h > -BAND))[0]
        if len(past) < 5 or len(near) < 10: continue
        flat = lambda X: X - ((X - p) @ n)[:, None] * n
        b = (h[past] // 10).astype(int); mid = np.array([flat(M0[past][np.abs(b - i) <= 1]).mean(0) for i in range(b.max() + 1)])
        q = flat(M0[past]) - mid[b]; q0 = flat(M0[near]) - flat(M0[near]).mean(0); r = np.linalg.norm(q0, axis=1).mean() / max(np.linalg.norm(q, axis=1).mean(), 1e-6)
        d, j = cKDTree(q0).query(q * min(r, 3.0), k=min(6, len(near))); E = (M[near] - M0[near])[j].mean(1); E = E - (E @ n)[:, None] * n      # thickness and side only: a slip along the part is no size
        K.append(past); T.append(M0[past] + E * (1 - h[past] / max(h[past].max(), 1e-6))[:, None])
    return (np.concatenate(K), np.vstack(T)) if K else (np.zeros(0, int), np.zeros((0, 3)))
