# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""The reading, the start placement and the scoring for merge-general. No part, person or folder is named here."""
import json, os, pickle, sqlite3
import numpy as np
from scipy.spatial import cKDTree

np.seterr(divide='ignore', over='ignore', invalid='ignore')      # Apple's matrix library warns about nothing; the placement is checked to be finite below
LEAST = 40      # fewer outline points than this can't carry a part


class Bad(Exception):
    pass


class Plain(pickle.Unpickler):
    """Only numbers, words, lists and number tables come out of a reference file; anything that could run code is refused."""
    def find_class(self, module, name):
        if (module.split('.')[0], name) in (('numpy', '_reconstruct'), ('numpy', 'ndarray'), ('numpy', 'dtype'), ('numpy', 'scalar'), ('numpy', '_frombuffer')) or (module, name) == ('_codecs', 'encode'):
            return super().find_class(module, name)
        raise pickle.UnpicklingError('%s.%s is not data' % (module, name))


def load_ref(path):
    try:
        if path.lower().endswith('.json'):
            with open(path, encoding='utf8') as f:
                rows = json.load(f)
        else:
            with open(path, 'rb') as f:
                rows = Plain(f).load()
        ref = {}
        for x in rows:
            if x.get('V') is None or not len(x['V']) or not len(x['F']):
                continue
            n = str(x['name']).strip().lower()
            if n in ref:
                raise Bad('the reference file names %s twice, capitals and spaces aside' % n)
            ref[n] = (np.asarray(x['V'], float), np.asarray(x['F'], int))
    except Bad:
        raise
    except Exception as e:
        raise Bad('the reference file cannot be used (%s): it is a pickled or JSON list of {name, V, F}' % type(e).__name__)
    if not ref:
        raise Bad('the reference file holds no part with a surface')
    return ref


def read_points(db, person):
    """aim -> name, kind, refs, points B (n,3) and the scan of EACH point. Points marked 'boundary' are cut edges, not surface."""
    try:
        con = sqlite3.connect('file:%s?mode=ro' % os.path.abspath(db).replace('\\', '/').replace('%', '%25').replace('?', '%3f').replace('#', '%23'), uri=True)
        rows = con.execute('select aim,name,kind,refs from part where person=?', (person,)).fetchall()
        cols = [c[1] for c in con.execute('pragma table_info(point)')]
        real = " and coalesce(kind,'')!='boundary'" if 'kind' in cols else ''
        by, parts = {}, {}
        for x in con.execute('select x,y,z,scan,aim from point where person=?' + real, (person,)):      # one pass, the table can be large and without an index
            by.setdefault(x[4], []).append(x[:4])
        for aim, name, kind, refs in rows:
            pts = by.get(aim, [])
            xyz = np.array([p[:3] for p in pts], float).reshape(-1, 3)
            good = np.isfinite(xyz).all(1)
            parts[aim] = dict(name=str(name), kind=str(kind), refs=[r.strip().lower() for r in str(refs or '').split(',') if r.strip()], B=xyz[good], scan=np.array([str(p[3]) for p in pts], object)[good])
        sharp = {str(s): float(v) for s, v in con.execute('select scan,sharpness from scan where person=?', (person,)) if v is not None and v > 0}
        con.close()
    except sqlite3.Error as e:
        raise Bad('the points database cannot be used: %s (it needs the tables point, part and scan)' % e)
    if not parts:
        raise Bad('no part of this person is in the points database')
    return parts, sharp


def weigh(parts, sharp):
    """Each point by the sharpness of its OWN scan, 1 for the sharpest used, never under 0.2. A scan without a sharpness counts as the least sharp."""
    used = sorted({s for p in parts.values() for s in p['scan']})
    known = [sharp[s] for s in used if s in sharp]
    unknown = [s for s in used if s not in sharp]
    top, low = (max(known), min(known)) if known else (1.0, 1.0)
    w = {s: max(0.2, sharp.get(s, low) / top) for s in used}
    for p in parts.values():
        p['w'] = np.array([w[s] for s in p['scan']], float)
    return w, unknown


def surface(V, F, n, seed):
    """n points spread evenly over a mesh."""
    t = V[F]
    a = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    if a.sum() <= 0:
        return V[np.random.default_rng(seed).integers(len(V), size=n)]
    r = np.random.default_rng(seed)
    t = t[r.choice(len(F), n, p=a / a.sum())]
    u, v = r.random((2, n, 1))
    over = u + v > 1
    u, v = np.where(over, 1 - u, u), np.where(over, 1 - v, v)
    return t[:, 0] + u * (t[:, 1] - t[:, 0]) + v * (t[:, 2] - t[:, 0])


def similar(A, B):
    """scale, turn and shift that bring A onto B, least squares."""
    ma, mb = A.mean(0), B.mean(0)
    a, b = A - ma, B - mb
    U, D, Vt = np.linalg.svd(b.T @ a / len(A))
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        S[2, 2] = -1
    return (D * np.diag(S)).sum() / max((a ** 2).sum(1).mean(), 1e-12), U @ S @ Vt


def mat(s, R, t):
    M = np.eye(4)
    M[:3, :3] = s * R
    M[:3, 3] = t
    return M


def ap(M, P):
    return np.asarray(P) @ M[:3, :3].T + M[:3, 3]


def marks(P, bone):
    c = P.mean(0)
    if not bone:
        return [c]
    k = max(2, int(0.05 * len(P)))
    x, y = np.argsort(P[:, 0]), np.argsort(P[:, 1])
    return [c, P[x[:k]].mean(0), P[x[-k:]].mean(0), P[y[:k]].mean(0), P[y[-k:]].mean(0)]


def start(parts, ref):
    """Reference -> person, one placement for the whole body, from the pairs of the same part. The four signs of x and y are tried, because scans count them differently."""
    LA, LB = [], []
    for p in parts.values():
        bone = p['kind'] == 'bone'
        LB += marks(p['B'], bone)
        LA += marks(np.vstack([surface(*ref[r], 800, 3) for r in p['refs']]), bone)
    LA, LB = np.array(LA), np.array(LB)
    if len(LB) < 4:
        raise Bad('too few parts to place a body: at least four parts, or one bone, with %d points each' % LEAST)
    best = None
    for sx in (1, -1):
        for sy in (1, -1):
            Q = np.diag([sx, sy, 1.0])
            A = LA @ Q.T
            s, R = similar(A, LB)
            s = float(np.clip(s, 0.6, 1.4))
            t = LB.mean(0) - s * R @ A.mean(0)
            off = np.median(np.linalg.norm(LB - (s * A @ R.T + t), axis=1))
            if best is None or off < best[0]:
                best = (off, mat(s, R, t) @ mat(1, Q, np.zeros(3)))
    M = best[1]
    bones = [p for p in parts.values() if p['kind'] == 'bone']
    if len(bones) >= 4:
        A = np.vstack([surface(*ref[r], 400, 3) for p in bones for r in p['refs']])
        B = np.vstack([p['B'] for p in bones])
        tree = cKDTree(B)
        for _ in range(25):
            Q = ap(M, A)
            d, i = tree.query(Q)
            k = d <= np.quantile(d, 0.7)
            d2, i2 = cKDTree(Q).query(B)
            k2 = d2 <= np.quantile(d2, 0.7)
            a, b = np.vstack([Q[k], Q[i2[k2]]]), np.vstack([B[i[k]], B[k2]])
            s, R = similar(a, b)
            s = float(np.clip(s, 0.9, 1.1))
            N = mat(s, R, b.mean(0) - s * R @ a.mean(0)) @ M
            done = np.abs(N - M).max() < 1e-4
            M = N
            if done:
                break
    if not np.isfinite(M).all():
        raise Bad('the body could not be placed on these points')
    return M


def far(meshes, B, box):
    """95 of 100 distances between a part's points and its placed surface, both ways, are under this many mm. Only the surface inside the scanned box counts."""
    S = np.vstack([surface(V, F, 3000, 5) for V, F in meshes])
    k = ((S > box[0]) & (S < box[1])).all(1)
    if k.sum() < 20:
        return float('nan')
    S = S[k]
    return float(np.percentile(np.concatenate([cKDTree(S).query(B)[0], cKDTree(B).query(S)[0]]), 95))
