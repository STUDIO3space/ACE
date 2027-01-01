"""flesh.py: what the picture shows but no tool could name still counts. In the cross pictures every piece of the body that holds no traced outline is taken as an unnamed limb section;
bones without scan points that hang on a traced bone (as whole segments, joint by joint) are turned until the reference limb lies inside those sections. No part names, no sides."""
import os, json, sqlite3
import numpy as np
from scipy import ndimage as nd
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
DIRS = np.array([[np.cos(t), np.sin(t)] for t in np.linspace(0, 2 * np.pi, 16, endpoint=False)])
MIN_CM2 = 5.0      # smaller pieces are noise
LONG_MM = 150.0    # a bone at least this long starts its own segment
NEAR_MM = 160.0    # a section farther than this from where the limb is expected belongs to something else

def picture(db, person):
    """the run's reference series as (values, affine), or None"""
    import nibabel as nib
    w = os.path.dirname(os.path.abspath(db)); f = os.path.join(w, 'config.json')
    if not os.path.exists(f): return None
    cfg = json.load(open(f, encoding='utf8')); fold = [p['folder'] for p in cfg['people'] if p['person'] == person]; ser = cfg.get('ref_scan'); name = None
    for l in open(os.path.join(w, 'SERIES.tsv'), encoding='utf8'):
        c = l.rstrip('\n').split('\t')
        if c[0] == person and c[1] == ser: name = c[-1]
    if not fold or not name or not os.path.exists(os.path.join(fold[0], name)): return None
    im = nib.as_closest_canonical(nib.load(os.path.join(fold[0], name))); A = im.get_fdata(dtype=np.float32); M = im.affine
    if np.abs(M[:3, :3] - np.diag(np.diag(M[:3, :3]))).max() > 0.02 * np.abs(np.diag(M[:3, :3])).max(): return None      # tilted series: not used
    return A, M

def sections(db, person):
    """[(z, support in 16 directions, which of them are real (not the picture's edge), centre)] of the unnamed pieces, from the run's reference series"""
    got = picture(db, person)
    if got is None: return []
    A, M = got
    q = np.array(sqlite3.connect(db).execute('select x,y,z from point where person=? and aim>=0', (person,)).fetchall())      # named in any of the person's pictures = named
    ij = np.round(np.c_[(-q[:, 0] - M[0, 3]) / M[0, 0], (-q[:, 1] - M[1, 3]) / M[1, 1], (q[:, 2] - M[2, 3]) / M[2, 2]]).astype(int); ij = ij[((ij >= 0) & (ij < A.shape)).all(1)]
    T = np.zeros(A.shape, bool); T[tuple(ij.T)] = True
    th = np.percentile(A[A > 0], 50) * 0.5; Bw = nd.binary_opening(nd.gaussian_filter(A, (1, 1, 0)) > th, iterations=1); px = abs(M[0, 0] * M[1, 1]) / 100
    have = A.max(axis=(1, 2)) > th; ex = np.flatnonzero(have)[[0, -1]]; out = []      # where the picture really ends, left and right
    for k in range(A.shape[2]):
        L, n = nd.label(nd.binary_fill_holes(Bw[:, :, k]))
        for i in range(1, n + 1):
            m = L == i
            if m.sum() * px < MIN_CM2 or T[:, :, k][m].sum() > 3: continue
            x, y = np.nonzero(m); P = np.c_[-(M[0, 3] + x * M[0, 0]), -(M[1, 3] + y * M[1, 1])]
            real = np.ones(len(DIRS), bool); edge = (x <= ex[0] + 4) | (x >= ex[1] - 4)      # at the picture's edge the limb goes on: that side says nothing
            for d, D in enumerate(DIRS):
                s = P @ D; real[d] = not edge[s >= s.max() - 2].any()
            out.append((M[2, 3] + k * M[2, 2], (P @ DIRS.T).max(0), real, (P.max(0) + P.min(0)) / 2))
    return out

def follow(B, U, of, order, parent, link, scanned, sec, say=print, firm=()):
    """turn the unscanned segments; U is changed in place"""
    if not sec: say('unnamed sections: none'); return
    say('unnamed sections in the pictures: %d' % len(sec))
    kids = {}
    for k in order: kids.setdefault(parent[k], []).append(k)
    def below(k): return [k] + [y for x in kids.get(k, []) for y in below(x)]
    # reference surface of everything, each point carried by its nearest bone
    X0 = np.vstack([u.S[::6] for u in U]); own = np.concatenate([[i] * len(u.S[::6]) for i, u in enumerate(U)]); tr = cKDTree(X0)
    soft = np.vstack([B.ref[n][0][::max(1, len(B.ref[n][0]) // 400)] for n in B.ref if not B.hc[n] and B.cat[n] in ('muscles', 'joints')]); so = own[tr.query(soft)[1]]
    Z = np.array([s[0] for s in sec]); C = np.array([[*s[3], s[0]] for s in sec]); H = np.array([s[1] for s in sec]); G = np.array([s[2] for s in sec])
    near = {}      # a section belongs to the limb it lies nearest to
    for root in scanned:
        c0 = [k for c in kids.get(root, []) for k in below(c)]
        if c0: near[root] = cKDTree(np.vstack([U[k].go(U[k].S[::10]) for k in c0])).query(C)[0]
    rs = list(near); who = np.array(rs)[np.argmin([near[r] for r in rs], axis=0)]
    for root in scanned:
        ch = [k for c in kids.get(root, []) for k in below(c)]
        if not ch or any(k in firm for k in ch): continue      # placed already by what it holds
        size = {k: np.linalg.norm(np.ptp(U[k].go(U[k].S), axis=0)) for k in ch}
        a = [k for k in ch if size[k] >= LONG_MM]
        if not a: continue
        b = [k for k in ch if k not in a]; seg = [s for s in (a, b) if s]
        pts = [np.vstack([U[k].go(np.vstack([U[k].S[::10], soft[so == k]])) for k in s]) for s in seg]; allp = np.vstack(pts)
        mine = cKDTree(allp).query(C)[0] < NEAR_MM
        mine &= who == root
        other = [k for k in range(len(U)) if k not in ch and k in order]
        if mine.sum() < 5: continue
        def pivot(s, base):
            p = [U[o].go(U[o].V[j]) for k in s for o, i, j in link[k] if o in base]; return np.vstack(p).mean(0) if p else None
        piv = [pivot(seg[0], {root})]
        if piv[0] is None: continue
        if len(seg) > 1:
            q = pivot(seg[1], set(seg[0])); 
            if q is None: seg, pts = seg[:1], pts[:1]
            else: piv.append(q)
        z, h, g = Z[mine], H[mine], G[mine]; every = np.unique(np.linspace(0, len(z) - 1, 30).round().astype(int)); z, h, g = z[every], h[every], g[every]
        def place(p, X, lev):
            R1 = Rotation.from_rotvec(p[:3]).as_matrix()
            if lev == 1: X = piv[1] + (X - piv[1]) @ Rotation.from_rotvec(p[3:6]).as_matrix().T
            return piv[0] + (X - piv[0]) @ R1.T
        def cost(p, full=False):
            Y = np.vstack([place(p, X, i) for i, X in enumerate(pts)]); o = np.argsort(Y[:, 2]); Y = Y[o]; lo, hi = np.searchsorted(Y[:, 2], z - 5), np.searchsorted(Y[:, 2], z + 5); e = np.full(h.shape, 40.0)
            for i in range(len(z)):
                if hi[i] - lo[i] >= 8: e[i] = np.clip(h[i] - (Y[lo[i]:hi[i], :2] @ DIRS.T).max(0) - p[-1], -60, 60)
            r = np.abs(e[g])
            if full: return float(np.median(r)), float(np.percentile(r, 90))
            return np.where(r < 15, r * r / 30, r - 7.5).mean() + 6.0 * (p[:3] @ p[:3]) + 12.0 * (p[3:-1] @ p[3:-1]) + 0.02 * (p[-1] - 5) ** 2
        n = 3 * len(seg) + 1; best = None
        c0 = np.r_[np.zeros(n - 1), 5.0]; before = cost(c0, True)
        # start: the line through the sections' centres against the limb's own line
        t = C[mine].mean(0) - piv[0]; l = pts[0].mean(0) - piv[0]; starts = [c0]
        ax = np.cross(l, t); s = np.linalg.norm(ax); 
        if s > 1e-6: st = c0.copy(); st[:3] = ax / s * np.arctan2(s, l @ t); starts.append(st)
        for st in list(starts):
            for tw in (-0.7, 0.7):
                q = (Rotation.from_rotvec(tw * l / np.linalg.norm(l)) * Rotation.from_rotvec(st[:3])).as_rotvec(); s2 = st.copy(); s2[:3] = q; starts.append(s2)
        def go(st, m, n_):
            sim = np.vstack([st] + [st + np.eye(n)[i] * (0.25 if i < n - 1 else 4) for i in range(n)])
            return minimize(cost, st, method=m, options=dict(initial_simplex=sim, maxfev=n_, xatol=1e-3, fatol=1e-3) if m == 'Nelder-Mead' else dict(maxfev=n_, xtol=1e-3, ftol=1e-4))
        first = sorted((go(st, 'Nelder-Mead', 200) for st in starts), key=lambda r: r.fun)[:2]
        best = min((go(go(r.x, 'Nelder-Mead', 700).x, 'Powell', 900) for r in first), key=lambda r: r.fun)
        p = best.x; after = cost(p, True)
        say('unnamed limb on %s: %d sections, outline off median %.0f mm, 90%% %.0f before, %.0f and %.0f after; turned %s degrees' % (U[root].names[0], mine.sum(), *before, *after, ', '.join('%.0f' % np.degrees(np.linalg.norm(p[3 * i:3 * i + 3])) for i in range(len(seg)))))
        if after[0] > 0.6 * before[0] or after[0] > 15:      # only a clear find moves a limb
            say('  not believed, left as it was'); continue
        for i, s in enumerate(seg):
            for k in s:
                u = U[k]
                if i == 1: Q = Rotation.from_rotvec(p[3:6]).as_matrix(); u.b = piv[1] + Q @ (u.b - piv[1]); u.R = Q @ u.R
                Q = Rotation.from_rotvec(p[:3]).as_matrix(); u.b = piv[0] + Q @ (u.b - piv[0]); u.R = Q @ u.R

def covered(db, person, D, far=25.0, step=4):
    """THE check of the whole: level by level, is everything the picture shows of the body also in the result, and in the same place. Returns [(z, largest share of one piece of the picture without a part within `far` mm)]"""
    got = picture(db, person)
    if got is None: return []
    A, M = got; th = np.percentile(A[A > 0], 50) * 0.5; V = np.vstack([v[::3] for v in D.values()]); V = V[np.argsort(V[:, 2])]; out = []
    for k in range(0, A.shape[2], step):
        L, n = nd.label(nd.binary_fill_holes(nd.binary_opening(nd.gaussian_filter(A[:, :, k], 1) > th, iterations=2)))
        if not n: continue
        a = np.bincount(L.ravel()); z = M[2, 3] + k * M[2, 2]; i0, i1 = np.searchsorted(V[:, 2], (z - 6, z + 6)); tr = cKDTree(V[i0:i1, :2]) if i1 - i0 >= 5 else None; worst = 0.0
        for i in range(1, n + 1):      # piece by piece: under the skin lies fat, so no piece is covered to its edge; but a piece mostly without parts is a missing or misplaced limb
            if a[i] * abs(M[0, 0] * M[1, 1]) / 100 < 2 * MIN_CM2: continue
            x, y = np.nonzero(L == i); P = np.c_[-(M[0, 3] + x * M[0, 0]), -(M[1, 3] + y * M[1, 1])][::5]
            worst = max(worst, 1.0 if tr is None else float((tr.query(P)[0] > far).mean()))
        out.append((float(z), worst))
    return out
