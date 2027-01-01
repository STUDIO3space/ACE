"""checks.py: the checks that run inside the fit step, on any person, no part names. Each returns (passed, total, worst-text).
round: every soft part lying on or over a hard part keeps its height over the nearest hard part (head, knees, shoulders alike, also with other soft parts between); joints: gap kept within 2 mm of the reference;
chain: hard parts that touch in the reference keep their centre spacing (vertebrae, ribs, limb bones are chains by contact); even: left and right mirror hard parts
stay as even in length as the reference; whole: no torn (turned) or folded (rough) part."""
import numpy as np
from scipy.spatial import cKDTree
from . import geom, flesh

HEIGHT_MM = 3.0; SCAN_MM = 8.0; GAP_MM = 2.0; SPACING = 0.08; EVEN = 0.03
SOFT_NEAR = 12.0    # SCAN_MM is the fit's own limit (median scan distance of a part); a soft part lies over a hard part where its reference vertices are this close to it (mm)


class _res(tuple):
    """(passed, total, worst-text) that also says which parts (or pairs) failed: .bad"""
    def __new__(cls, a, b, w, bad): o = tuple.__new__(cls, (a, b, w)); o.bad = list(bad); return o


def _length(V):
    c = V - V.mean(0); u, s, vt = np.linalg.svd(c[::max(1, len(c) // 4000)], full_matrices=False); return float(np.ptp(c @ vt[0]))


def scan_fit(B, D, scans):
    """{part: worst median distance (mm) of the scan points of the groups it belongs to, to those parts' surface in D}; scans = [(part names, points)]"""
    out = {}
    for R, P in scans or ():
        if not R or any(r not in D or r not in B.ref for r in R) or P is None or not len(P): continue
        off, Vs, Fs = 0, [], []
        for r in R: Vs.append(np.asarray(D[r], float)); Fs.append(B.ref[r][1] + off); off += len(Vs[-1])
        S = geom.surface(np.vstack(Vs), np.vstack(Fs), 8000)[0]; m = float(np.median(cKDTree(S).query(np.asarray(P, float))[0]))
        for r in R: out[r] = max(out.get(r, 0.0), m)
    return out


def _soft_table(B):
    """per soft part: sample vertices, the nearest hard vertex (part, number) under each, the reference distance; cached on B. Hard = as the rules say, no names."""
    if getattr(B, '_soft_tab', None) is not None: return B._soft_tab
    hard = sorted(n for n in B.ref if B.hc.get(n)); P = np.vstack([B.ref[m][0] for m in hard])
    who = np.concatenate([np.full(len(B.ref[m][0]), k) for k, m in enumerate(hard)]); num = np.concatenate([np.arange(len(B.ref[m][0])) for m in hard]); tree = cKDTree(P)
    rng = np.random.default_rng(2); T = {}
    for n, (V, F) in B.ref.items():
        if B.hc.get(n): continue
        i = rng.choice(len(V), min(len(V), 300), False); d, j = tree.query(V[i]); s = d < SOFT_NEAR
        if s.sum() >= 5: T[n] = (i[s], hard, who[j[s]], num[j[s]], d[s])
    B._soft_tab = T; return T


def soft_heights(B, D):
    """per soft part lying on or over a hard part: 95th percentile change of its height over the nearest hard part (mm)"""
    out = {}
    for n, (i, hard, w, num, d0) in _soft_table(B).items():
        if n not in D or len(D[n]) != len(B.ref[n][0]): continue
        s = np.array([hard[k] in D for k in w])
        if s.sum() < 5: continue
        Q = np.empty((int(s.sum()), 3)); ww, nn = w[s], num[s]
        for k in np.unique(ww): t = ww == k; Q[t] = np.asarray(D[hard[k]])[nn[t]]
        out[n] = float(np.percentile(np.abs(np.linalg.norm(np.asarray(D[n])[i[s]] - Q, axis=1) - d0[s]), 95))
    return out


def rounds(B, D, scans=None):
    """a soft part the scan measured is judged against its own scan points (SCAN_MM); every other soft part on or over a hard part by its height (HEIGHT_MM)"""
    sc = scan_fit(B, D, scans); h = soft_heights(B, D)
    soft = {n: v for n, v in sc.items() if not B.hc.get(n)}
    own = {n: (v, SCAN_MM) for n, v in soft.items()}; own.update({n: (v, HEIGHT_MM) for n, v in h.items() if n not in sc})
    bad = [n for n, (v, lim) in own.items() if v > lim]
    return _res(len(own) - len(bad), len(own), 'worst %.1f mm (%d judged on their scan, %d on height)' % (max([v for v, _ in own.values()] or [0]), len(soft), len(own) - len(soft)), bad)


def joints(gaps):
    bad = [(x, y) for x, y, a, b in gaps if abs(a - b) > GAP_MM]
    return _res(len(gaps) - len(bad), len(gaps), 'worst %.1f mm' % max([abs(a - b) for _, _, a, b in gaps] or [0]), bad)


def chain(B, D, scans=None):
    """hard parts that touch keep their centre spacing (SPACING); where the scan measured both, each is judged against its own scan points (SCAN_MM) instead"""
    sc = scan_fit(B, D, scans)
    hard = [n for n in D if B.hc.get(n) and n in B.ref]; cen0 = {n: B.ref[n][0].mean(0) for n in hard}; cen1 = {n: D[n].mean(0) for n in hard}
    seen, bad, worst, onscan = set(), [], 0.0, 0
    for n in hard:
        for m in B.friends.get(n, ()):
            if m not in cen0 or (m, n) in seen: continue
            seen.add((n, m))
            if n in sc and m in sc:
                onscan += 1
                if max(sc[n], sc[m]) > SCAN_MM: bad.append((n, m))
                continue
            d0 = np.linalg.norm(cen0[n] - cen0[m]); d1 = np.linalg.norm(cen1[n] - cen1[m])
            if d0 < 1e-6: continue
            r = abs(d1 / d0 - 1); worst = max(worst, r)
            if r > SPACING: bad.append((n, m))
    return _res(len(seen) - len(bad), len(seen), 'worst %.1f%% on the reference spacing; %d pairs judged on their scan' % (100 * worst, onscan), bad)


def even(B, D):
    seen, bad, worst = set(), [], 0.0
    for a, b in getattr(B, 'mirror', {}).items():
        if (b, a) in seen or a not in D or b not in D or not (B.hc.get(a) and B.hc.get(b)): continue
        seen.add((a, b)); l0 = abs(_length(B.ref[a][0]) / max(_length(B.ref[b][0]), 1e-6) - 1); l1 = abs(_length(D[a]) / max(_length(D[b]), 1e-6) - 1)
        worst = max(worst, l1 - l0)
        if (l1 - l0) > EVEN: bad.append((a, b))
    return _res(len(seen) - len(bad), len(seen), 'worst %.1f%% beyond the reference' % (100 * worst), bad)


def whole(B, D, turned=None, rough=None):
    if turned is None: _, turned, rough = geom.check(B.ref, B.T, D)
    bad = [n for n in turned if turned[n] > 0.05 or rough[n] > 1.3]
    return _res(len(turned) - len(bad), len(turned), 'turned max %.3f, rough max %.2f' % (max(turned.values() or [0]), max(rough.values() or [1])), bad)


def shown(B, D, tol=0.5):
    """everything the picture shows of the body is in the result, in its place"""
    L = flesh.covered(B.db, B.person, D) if getattr(B, 'db', None) else []; bad = [z for z, s in L if s > tol]
    return _res(len(L) - len(bad), len(L), 'worst %.0f%% of a piece without a part%s' % (100 * max([s for _, s in L] or [0]), ' at heights ' + ', '.join('%d' % z for z in bad[:12]) if bad else ''), bad)


def all_checks(B, D, gaps):
    lies, turned, rough = geom.check(B.ref, B.T, D)
    return {'round': rounds(B, D, B.outlines), 'joints': joints(gaps), 'chain': chain(B, D, B.outlines), 'even': even(B, D), 'whole': whole(B, D, turned, rough), 'shown': shown(B, D)}


def table(res):
    return 'check\tpassed\ttotal\tworst\n' + ''.join('%s\t%d\t%d\t%s\n' % (k, a, b, w) for k, (a, b, w) in res.items())
