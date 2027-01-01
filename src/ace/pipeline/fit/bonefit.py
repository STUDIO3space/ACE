"""bonefit.py: every bone moves WHOLE from its clean reference shape: turn, shift, size in its own axes. Scanned bones lie on their scan points;
bones without points take turn and size from the neighbour at the joint and sit at the reference joint gap. A group of the rules table (or parts traced as one outline) is one unit. No part names."""
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from scipy.spatial import cKDTree
from . import geom, cuts, flesh
TRIM = 98      # percent of scan points kept in each step
PRIOR = 0.15   # pull of each size toward the body's common size (share of the mean spread of the matched points)
BAND = 0.3    # a bone's size may leave the common size by this much

def units_of(B):
    par = {n: n for n in B.ref if B.hc[n]}
    def find(x):
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    def join(a, b): par[find(a)] = find(b)
    grp = {}
    for n in par:
        g = B.rule(n, 'group')
        if g: join(n, grp.setdefault(g, n))
    for R, P in B.outlines:
        if all(B.hc[r] for r in R):
            for r in R[1:]: join(R[0], r)
    U = {}
    for n in sorted(par): U.setdefault(find(n), []).append(n)
    units = list(U.values()); of = {n: k for k, u in enumerate(units) for n in u}
    pts = [[] for _ in units]
    for R, P in B.outlines:
        if all(B.hc[r] for r in R): pts[of[R[0]]].append(P)
    ends = [[] for _ in units]
    for (R, P), c in zip(B.outlines, B.cuts):
        if all(B.hc[r] for r in R): ends[of[R[0]]] += c
    return units, of, [np.vstack(p) if p else None for p in pts], ends

class Unit:
    def __init__(s, B, names):
        s.names = names; off = 0; Vs, Fs = [], []
        for n in names:
            V, F = B.ref[n]; Vs.append(V); Fs.append(F + off); s.__dict__.setdefault('off', {})[n] = off; off += len(V)
        s.V = np.vstack(Vs); F = np.vstack(Fs)
        S, t, w = geom.surface(s.V, F, 6000); s.S = S; s.F = F; s.tri = t
        nr = np.cross(s.V[F[t, 1]] - s.V[F[t, 0]], s.V[F[t, 2]] - s.V[F[t, 0]]); s.N = nr / np.maximum(np.linalg.norm(nr, axis=1), 1e-12)[:, None]
        s.a = S.mean(0); _, _, vt = np.linalg.svd(S - s.a, full_matrices=False); P = vt.T
        if np.linalg.det(P) < 0: P[:, 2] *= -1
        s.P = P; s.b = s.a.copy(); s.R = np.eye(3); s.s = np.ones(3)
    def M(s): return s.R @ np.diag(s.s) @ s.P.T
    def go(s, X): return s.b + (X - s.a) @ s.M().T

def solve(u, X, Y, w, s0, free=True, iters=8):
    """weighted fit of b, R, s (own axes) with X -> Y; sizes pulled to s0 and held within BAND of it"""
    w = w / w.sum(); xa = w @ X; ya = w @ Y; Xp = (X - xa) @ u.P; Yc = Y - ya
    if free:
        var = (w[:, None] * Xp * Xp).sum(0); lam = PRIOR * var.mean()
        for _ in range(iters):
            U, _, Vt = np.linalg.svd((Yc * w[:, None]).T @ (Xp * u.s)); d = np.array([1, 1, np.sign(np.linalg.det(U @ Vt)) or 1.0]); u.R = (U * d) @ Vt
            Z = Yc @ u.R; u.s = np.clip(((w[:, None] * Z * Xp).sum(0) + lam * s0) / (var + lam), s0 * (1 - BAND), s0 * (1 + BAND))
    u.b = ya - (xa - u.a) @ u.M().T

def global_fit(U, pts):
    """one turn, size, shift for the whole body from the centres of the scanned units (worst quarter left out in a second pass)"""
    k = [i for i in range(len(U)) if pts[i] is not None]
    A = np.array([U[i].a for i in k]); B = np.array([(pts[i].max(0) + pts[i].min(0)) / 2 for i in k]); A = np.array([(U[i].S.max(0) + U[i].S.min(0)) / 2 for i in k])
    w = np.ones(len(k))
    for it in range(3):
        a, b, M = geom.similarity(A, B, w, 0.6, 1.6); r = np.linalg.norm(b + (A - a) @ M.T - B, axis=1); w = (r <= np.percentile(r, 70)).astype(float) + 1e-6
    return a, b, M

def joints_of(B, units, of, reach=8.0):
    """bone-to-bone joints of the reference: (unit a, unit c, vertex numbers in a, in c)"""
    tr = {}; J = []
    def vert(n, P):
        if n not in tr: tr[n] = cKDTree(B.ref[n][0])
        return tr[n].query(P)[1]
    for (a, c), d in B.contacts.items():
        if a in of and c in of and of[a] != of[c] and d['gap'] < reach:
            i = vert(a, d['Pa']); j = vert(c, d['Pb']); J.append((of[a], of[c], a, c, i, j, d['gap']))
    return J

def is_ball(P, tol=0.12, spread=0.5):
    """a contact patch that lies on a sphere and wraps round it: such a joint holds a place, not a turn. Returns the centre or None"""
    if len(P) < 12: return None
    A = np.c_[2 * P, np.ones(len(P))]; x = np.linalg.lstsq(A, (P * P).sum(1), rcond=None)[0]; c = x[:3]; r = np.linalg.norm(P - c, axis=1); R = r.mean()
    if R > 60 or np.std(r) > tol * R: return None
    return c if np.linalg.norm(((P - c) / r[:, None]).mean(0)) < 1 - spread * 0.5 else None

def rot(ax, deg):
    t = np.radians(deg); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K

def score(u, P, tp):
    """how badly unit and points disagree, both ways: scan points to the surface, and the surface to scan points where the scan has any (catches a bone lying the wrong way round)"""
    S = u.go(u.S[::3]); d = cKDTree(S).query(P[::2])[0]; lo, hi = P.min(0) - 5, P.max(0) + 5
    S2 = S[((S > lo) & (S < hi)).all(1)]; out = 1 - len(S2) / len(S)
    e = tp.query(S2)[0] if len(S2) > 30 else np.array([50.0])
    return float(np.minimum(d, np.percentile(d, 90)).mean() + 0.5 * np.minimum(e, np.percentile(e, 80)).mean()), out

def search(u, P, gR, g):
    """start poses: the body's turn tilted and twisted, and the points' own main axes; a short one-size fit of each; the best is kept"""
    tp = cKDTree(P); mid = (P.max(0) + P.min(0)) / 2; Q = P - P.mean(0); vq = np.linalg.svd(Q, full_matrices=False)[2].T
    if np.linalg.det(vq) < 0: vq[:, 2] *= -1
    g0 = gR @ u.P; starts = [g0]
    for ax in range(3):
        for deg in (-45, -20, 20, 45): starts.append(rot(vq[:, ax], deg) @ g0)
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        R = vq @ np.diag([sx, sy, sx * sy]) @ u.P.T
        if np.trace(R @ g0.T) > 0.0: starts.append(R)
    trials = []
    for R in starts:
        u.R = R.copy(); u.s = np.full(3, g); S = u.go(u.S); u.b = u.b + mid - (S.max(0) + S.min(0)) / 2
        for it in range(18):
            S = u.go(u.S); d, j = cKDTree(S).query(P[::3]); keep = d <= np.percentile(d, 85); j = j[keep]; Y = P[::3][keep]; X = u.S[j]
            w = np.full(len(j), 1.0 / len(j)); xa = w @ X; ya = w @ Y; Xp = (X - xa) @ u.P
            U_, _, Vt = np.linalg.svd(((Y - ya) * w[:, None]).T @ Xp); dd = np.array([1, 1, np.sign(np.linalg.det(U_ @ Vt)) or 1.0]); u.R = (U_ * dd) @ Vt
            u.b = ya - (xa - u.a) @ u.M().T
        trials.append((score(u, P, tp)[0] + 0.02 * np.degrees(np.arccos(np.clip((np.trace(u.R @ g0.T) - 1) / 2, -1, 1))), u.R.copy(), u.b.copy()))
    _, u.R, u.b = min(trials, key=lambda t: t[0])

def fit_bones(B, iters=60, say=print):
    units, of, pts, ends = units_of(B); U = [Unit(B, u) for u in units]
    J = joints_of(B, units, of)
    ga, gb, gM = global_fit(U, pts); g = np.cbrt(np.linalg.det(gM)); gR = gM / g
    for u in U:
        u.R = gR @ u.P; u.s = np.full(3, g); u.b = gb + (u.a - ga) @ gM.T
    scanned = [k for k in range(len(U)) if pts[k] is not None]
    say('bones: %d units from %d parts, %d with scan points, %d joints; common size %.3f' % (len(U), len(of), len(scanned), len(J), g))
    # links of each unit: (other unit, my reference vertices, its reference vertices)
    link = [[] for _ in U]
    for a, c, na, nc, i, j, gap in J:
        ia, jc = U[a].off[na] + i, U[c].off[nc] + j
        link[a].append((c, ia, jc)); link[c].append((a, jc, ia))
    ball = {}
    for a, c, na, nc, i, j, gap in J:
        x = is_ball(U[a].V[U[a].off[na] + i]); y = is_ball(U[c].V[U[c].off[nc] + j])
        if x is not None and y is not None and np.linalg.norm(x - y) < 6: ball[a, c] = ball[c, a] = (x + y) / 2
    say('bones: ball joints (hold a place, give no turn): %d (%s)' % (len(ball) // 2, ', '.join(sorted(U[a].names[0] + '-' + U[c].names[0] for a, c in ball if a < c))))
    def scan_pairs(k):
        u, P = U[k], pts[k]; S = u.go(u.S); d, j = cKDTree(S).query(P); keep = (d <= np.percentile(d, TRIM))
        j = j[keep]; p = P[keep]; m = S[j]; Mi = np.linalg.inv(u.M()); n = u.N[j] @ Mi; n /= np.linalg.norm(n, axis=1)[:, None]
        e = p - m; en = (e * n).sum(1)[:, None] * n; Y = m + en + 0.35 * (e - en)      # mostly along the surface normal, so a shaft does not stick while sliding
        w = np.full(len(j), 1.0 / len(j)); k2, T = cuts.seen_pairs(S, P, ends[k])      # and back: its seen surface, natural ends too, lies on the scan
        if len(k2): e = T - S[k2]; n2 = u.N[k2] @ Mi; n2 /= np.linalg.norm(n2, axis=1)[:, None]; en = (e * n2).sum(1)[:, None] * n2; j = np.r_[j, k2]; Y = np.vstack([Y, S[k2] + en + 0.35 * (e - en)]); w = np.r_[w, np.full(len(k2), 1.0 / len(k2))]
        return u.S[j], Y, w
    # A SCANNED BONE FOLLOWS ITS SCAN ALONE: place, angle and size come from its own points, no neighbour and no joint pulls on it. Joints place only the bones without points.
    def alone(k):
        search(U[k], pts[k], gR, g)
        for it in range(40 + iters): solve(U[k], *scan_pairs(k), g)
    with ThreadPoolExecutor(8) as ex: list(ex.map(alone, scanned))
    # units without points: out from the scanned ones along the joints
    done = set(scanned); order = []; parent = {}
    while True:
        front = [(k, o) for k in range(len(U)) if k not in done for o, i, j in link[k] if o in done]
        if not front: break
        take = {}
        for k, o in front: take.setdefault(k, {}).setdefault(o, 0); take[k][o] += 1
        for k, os_ in take.items(): parent[k] = max(os_, key=os_.get); order.append(k)
        done |= set(take)
    rest = [k for k in range(len(U)) if k not in done]
    def hang(k, only):
        u = U[k]; X, Y = [], []
        for o, i, j in link[k]:
            if o not in only: continue
            v = U[o]; d = v.V[j] - u.V[i]; X.append(u.V[i]); Y.append(v.go(v.V[j]) - d @ u.M().T)
        X, Y = np.vstack(X), np.vstack(Y); u.b = Y.mean(0) - (X.mean(0) - u.a) @ u.M().T
    def inherit(k, o):
        u, v = U[k], U[o]; u.R = v.R @ v.P.T @ u.P; u.s = np.full(3, g)      # turn from the neighbour, size from the whole body: a small neighbour's own size is too uncertain to pass on
    def settle(k, only):
        """turn and place of a bone without points from ALL its joints at once; its size stays"""
        u = U[k]; X, Y, w = [], [], []
        for o, i, j in link[k]:
            if o not in only: continue
            v = U[o]
            if (k, o) in ball: c = ball[k, o][None]; X.append(c); Y.append(v.go(c)); w.append([np.sqrt(len(i))])
            else:
                d = v.V[j] - u.V[i]; X.append(u.V[i]); Y.append(v.go(v.V[j]) - d @ v.M().T); w.append(np.full(len(i), len(i) ** -0.5))
        X, Y, w = np.vstack(X), np.vstack(Y), np.concatenate(w)
        if len(X) >= 6: solve(u, X, Y, w, u.s, free=False); w = w / w.sum(); xa, ya = w @ X, w @ Y; W, _, Vt = np.linalg.svd(((Y - ya) * w[:, None]).T @ (((X - xa) @ u.P) * u.s)); d = np.array([1, 1, np.sign(np.linalg.det(W @ Vt)) or 1.0]); u.R = (W * d) @ Vt; u.b = ya - (xa - u.a) @ u.M().T
        else: hang(k, only)
    placed = set(scanned)
    for k in order:
        firm = {}
        for o, i, j in link[k]:
            if o in placed and (k, o) not in ball: firm[o] = firm.get(o, 0) + len(i)
        inherit(k, max(firm, key=firm.get) if firm else parent[k]); hang(k, placed); placed.add(k)
    for it in range(60):
        for k in order: settle(k, placed - {k})
    for k in rest:      # no joint at all: a start only; it holds nothing, the motion of the whole body carries it as one piece
        o = min(placed, key=lambda o: cKDTree(U[o].S).query(U[k].S)[0].min()); u, v = U[k], U[o]; inherit(k, o); u.b = v.go(u.a[None])[0]
    firm = holds(B, U, of, order, parent, link, scanned, gR, g, say=say)      # what lies inside a bone places it
    if firm:      # the bones between it and the rest share the new distance
        for it in range(60):
            for k in order:
                if k not in firm: settle(k, placed - {k})
    flesh.follow(B, U, of, order, parent, link, scanned, flesh.sections(B.db, B.person) if getattr(B, 'db', None) else [], say=say, firm=firm)      # what the pictures show without a name still places them
    say('bones: %d hung on a neighbour, %d without any joint' % (len(order), len(rest)))
    out = {}
    for k, u in enumerate(U):
        if k in rest: continue
        Vn = u.go(u.V)
        for n in u.names: out[n] = Vn[u.off[n]:u.off[n] + len(B.ref[n][0])]
    return out, dict(U=U, pts=pts, J=J, units=units, of=of, size=g)

def outside(X, mm=4.0, deg=5.0):
    """the outermost points as seen from the middle: folds inside a part say nothing about how it lies"""
    c = (X.max(0) + X.min(0)) / 2; v = X - c; r = np.linalg.norm(v, axis=1); v = v / np.maximum(r, 1e-9)[:, None]
    i = np.round(np.degrees(np.arcsin(np.clip(v[:, 2], -1, 1))) / deg).astype(int); ring = np.maximum(np.cos(np.radians(i * deg)), 0.05)
    h = (i + 100) * 1000 + np.round(np.degrees(np.arctan2(v[:, 1], v[:, 0])) * ring / deg).astype(int) + 500; _, h = np.unique(h, return_inverse=True)
    top = np.zeros(h.max() + 1); np.maximum.at(top, h, r); return X[r >= top[h] - mm]

def holds(B, U, of, order, parent, link, scanned, gR, g, say=print, inside=0.9, least=1500, limit=35.0):
    """A bone without scan points that holds a scanned part (its reference lies inside the bone's reference hull) lies round that part: the content is placed on its own points, and the bone
    takes the content's turn and place with everything that hangs on it. The joint alone leaves such a turn to the small bone it sits on. No part names."""
    from scipy.spatial import Delaunay, ConvexHull
    kids = {}; firm = set()
    for k in order: kids.setdefault(parent[k], []).append(k)
    def below(k): return [k] + [y for x in kids.get(k, []) for y in below(x)]
    for k in order:
        u = U[k]
        if len(u.V) < 50 or np.ptp(u.V, axis=0).min() < 60: continue      # a shell wide enough to hold something
        hull = Delaunay(u.V[ConvexHull(u.V).vertices]); best = None
        for R, P in B.outlines:
            if any(B.hc[r] for r in R) or len(P) < least: continue
            V = np.vstack([B.ref[r][0] for r in R]); V = V[::max(1, len(V) // 3000)]
            if (hull.find_simplex(V) >= 0).mean() >= inside and (best is None or len(P) > len(best[1])): best = (R, P)
        if best is None: continue
        R, P = best; c = Unit(B, list(R)); c.R = gR @ c.P; c.s = np.full(3, g); c.S = geom.surface(c.V, c.F, 40000)[0]; c.S = outside(c.S); P = outside(P)
        search(c, P, gR, g)
        for it in range(80):      # both ways, one size: a stretched content must not stretch the bone
            S = c.go(c.S); d, j = cKDTree(S).query(P); keep = d <= np.percentile(d, 95); j = j[keep]; Y = P[keep]; X = c.S[j]; w = np.full(len(j), 1.0 / len(j))
            xa = w @ X; ya = w @ Y; Xp = (X - xa) @ c.P; W, sv, Vt = np.linalg.svd(((Y - ya) * w[:, None]).T @ Xp); q = np.array([1, 1, np.sign(np.linalg.det(W @ Vt)) or 1.0]); c.R = (W * q) @ Vt
            one = float(np.clip((sv * q).sum() / (w @ (Xp * Xp).sum(1)), g * (1 - BAND), g * (1 + BAND))); c.s = np.full(3, one); c.b = ya - (xa - c.a) @ c.M().T
        off = np.percentile(cKDTree(c.go(c.S)).query(P)[0], (50, 90)); T0, T1 = u.R @ u.P.T, c.R @ c.P.T; Q = T1 @ T0.T; deg = np.degrees(np.arccos(np.clip((np.trace(Q) - 1) / 2, -1, 1)))
        a0 = u.b.copy(); new = c.go(u.a[None])[0]; grow = one / np.cbrt(np.prod(u.s))
        say('%s holds %s: content %.1f mm off its points (90%% %.1f); bone turned %.0f degrees, moved %.0f mm, size %.3f' % (u.names[0], R[0], *off, deg, np.linalg.norm(new - a0), grow))
        if off[0] > 8 or deg > limit: say('  not believed, left as it was'); continue
        for m in below(k): v = U[m]; v.b = new + grow * (Q @ (v.b - a0)); v.R = Q @ v.R; v.s = v.s * grow; firm.add(m)
    return firm

def on_scan(B, info, D):
    """per scanned unit: (median, 90th percentile) of scan point distance to the unit's surface in D"""
    r = {}
    for k, u in enumerate(info['units']):
        P = info['pts'][k]
        if P is None or any(n not in D for n in u): continue
        V = np.vstack([D[n] for n in u]); S = geom.surface(V, info['U'][k].F, 8000)[0]; d = cKDTree(S).query(P)[0]
        r[k] = (float(np.median(d)), float(np.percentile(d, 90)))
    return r

def gaps(B, info, D):
    """per joint: how far the gap moved from the reference (mm), over the reference contact vertices"""
    r = []
    for a, c, na, nc, i, j, gap in info['J']:
        if na not in D or nc not in D: continue
        g0 = np.percentile(np.linalg.norm(B.ref[nc][0][j] - B.ref[na][0][i], axis=1), 10)
        # nearest distance between the two contact patches, as on the reference
        g1 = np.percentile(cKDTree(D[nc][j]).query(D[na][i])[0], 10); g0 = np.percentile(cKDTree(B.ref[nc][0][j]).query(B.ref[na][0][i])[0], 10)
        r.append((na, nc, float(g0), float(g1)))
    return r
