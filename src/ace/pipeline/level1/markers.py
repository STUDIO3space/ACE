# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""markers.py - step 2: survey markers from outline points. One rule, no names of parts or people.
A UNIT = one component, or the group of reference parts one person component stands for (key = ids joined with +).
Markers (same ids on the reference body and on a person):
  C:unit        center of the unit's points (every unit)
  A:unit B:unit the two ends of a long unit (long = decided on the REFERENCE body: sqrt(l1/l2) of its points >= elong); A = the end nearer to its linked neighbours
  J:unit|unit   where two linked units meet (link = they touch on the reference body itself, within near_ref mm); the same two units must touch in the person's points
Per scan every marker keeps its own reading; the marker is the mean, spread_mm = largest distance between two readings.
All numbers that decide when a marker may be made are in SETTINGS (the 'X' of each step), also written to table setting. Nothing here is a part or person name."""
import json, re, sqlite3
import numpy as np
from scipy.spatial import cKDTree

SETTINGS = dict(near_ref=8.0, near_person=12.0, near_pad=3.0, elong=2.5, end_frac=0.05,
                min_pts_center=10, min_pts_end=60, min_pts_joint=20, max_ref_pts=6000, cut_ratio=0.8,
                max_scan_pts=3000,      # person points kept per unit and scan (markers only)
                turn_deg=25.0, scale_lo=0.85, scale_hi=1.18, joint_shift=30.0)  # L1 lock: how far one link may leave the whole-body fit (turn, size) and its parent (joint)


def ukey(ids): return '+'.join(str(i) for i in sorted(ids))
def parse_refs(s, byname):
    """component.refs holds reference part NAMES (comma separated), not ids: join by name, case ignored. byname: {lower name: id}"""
    out = set()
    for r in (s or '').split(','):
        i = byname.get(r.strip().lower())
        if i is not None: out.add(i)
    return sorted(out)


def kabsch(A, B, scale=False):
    """move A onto B (rows matched): returns s, R, t with B ~ s * A @ R.T + t. Rotation only, never a mirror."""
    ca, cb = A.mean(0), B.mean(0); a, b = A - ca, B - cb
    U, S, Vt = np.linalg.svd(b.T @ a)
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt)) or 1]); R = U @ D @ Vt
    s = float((S * np.diag(D)).sum() / max((a ** 2).sum(), 1e-12)) if scale else 1.0
    return s, R, cb - s * R @ ca


def rot_between(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b); v = np.cross(a, b); c = float(a @ b)
    if c < -0.999999:
        ax = np.cross(a, [1, 0, 0]); ax = ax / np.linalg.norm(ax) if np.linalg.norm(ax) > 1e-6 else np.array([0, 1., 0])
        return 2 * np.outer(ax, ax) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); return np.eye(3) + K + K @ K / (1 + c)


def pca_axis(P):
    c = P.mean(0); w, V = np.linalg.eigh(np.cov((P - c).T) if len(P) > 3 else np.eye(3)); o = w.argsort()[::-1]
    return c, V[:, o[0]], np.sqrt(np.maximum(w[o], 1e-9))


# ---------------------------------------------------------------- units
def ref_units(parts, groups, extra_cats=('skeleton',), S=SETTINGS):
    """parts: list of reference parts (id, V, cat). groups: lists of ids that one person component stands for.
    returns {unit key: (ids, points)}: every group, plus every other part of extra_cats on its own."""
    by = {p['id']: p for p in parts}; used = set(); U = {}
    for g in groups:
        g = [i for i in g if i in by and i not in used]
        if not g: continue
        used.update(g); U[ukey(g)] = g
    for p in parts:
        if p['cat'] in extra_cats and p['id'] not in used: U[ukey([p['id']])] = [p['id']]; used.add(p['id'])
    out = {}
    for k, ids in U.items():
        P = np.vstack([by[i]['V'] for i in ids]).astype(np.float64); P = P[np.isfinite(P).all(1)]
        if not len(P): continue
        if len(P) > S['max_ref_pts']: P = P[::int(np.ceil(len(P) / S['max_ref_pts']))]
        out[k] = (ids, P)
    return out


def contact(U, V, tU, tV, near, pad):
    d = tV.query(U)[0]; m = float(d.min())
    if m > near: return None
    d2 = tU.query(V)[0]
    return (U[d <= m + pad].mean(0) + V[d2 <= d2.min() + pad].mean(0)) / 2, m


def ref_links(units, S=SETTINGS):
    """links read from the reference body itself: pairs of units that touch within near_ref mm."""
    keys = sorted(units); box = {k: (units[k][1].min(0), units[k][1].max(0)) for k in keys}
    tr = {k: cKDTree(units[k][1]) for k in keys}; L = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            lo = np.maximum(box[a][0], box[b][0]) - S['near_ref']; hi = np.minimum(box[a][1], box[b][1]) + S['near_ref']
            if np.any(lo > hi): continue
            if contact(units[a][1], units[b][1], tr[a], tr[b], S['near_ref'], S['near_pad']): L.append((a, b))
    return L


def ref_shape(units, S=SETTINGS):
    """which units are long: {key: (axis, length)} (decided on the reference body only)"""
    out = {}
    for k, (ids, P) in units.items():
        if len(P) < 30: continue
        c, ax, sd = pca_axis(P)
        if sd[0] / sd[1] >= S['elong']:
            t = (P - c) @ ax; out[k] = (ax, float(np.ptp(t)))
    return out


# ---------------------------------------------------------------- markers
def _ends(P, ax, anchor, S):
    c = P.mean(0); t = (P - c) @ ax; hi = t >= np.quantile(t, 1 - S['end_frac']); lo = t <= np.quantile(t, S['end_frac'])
    a, b = P[hi].mean(0), P[lo].mean(0)
    if anchor is not None and np.linalg.norm(b - anchor) < np.linalg.norm(a - anchor): a, b = b, a
    return a, b, float(np.ptp(t))


def unit_markers(U, links, long_, S=SETTINGS, near=None):
    """U: {unit: points}. Returns {marker id: xyz} plus kinds. One rule for reference and person (only `near` differs: the person's points are sparser)."""
    near = near or S['near_ref']; M = {}; kind = {}
    for k, P in U.items():
        if len(P) >= S['min_pts_center']: M['C:' + k] = P.mean(0); kind['C:' + k] = 'center'
    nb = {}
    for a, b in links: nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
    for k, (ax, _) in long_.items():
        P = U.get(k)
        if P is None or len(P) < S['min_pts_end']: continue
        ns = [M['C:' + n] for n in nb.get(k, []) if 'C:' + n in M]
        a, b, _ = _ends(P, ax if np.linalg.norm(ax) else np.array([0, 0, 1.]), np.mean(ns, 0) if ns else None, S)
        M['A:' + k], M['B:' + k] = a, b; kind['A:' + k] = kind['B:' + k] = 'end'
    tr = {k: cKDTree(P) for k, P in U.items() if len(P) >= S['min_pts_joint']}
    for a, b in links:
        if a in tr and b in tr:
            r = contact(U[a], U[b], tr[a], tr[b], near, S['near_pad'])
            if r: M['J:%s|%s' % (a, b)] = r[0]; kind['J:%s|%s' % (a, b)] = 'joint'
    return M, kind


def ref_markers(units, S=SETTINGS):
    links = ref_links(units, S); long_ = ref_shape(units, S)
    M, kind = unit_markers({k: v[1] for k, v in units.items()}, links, long_, S)
    return dict(links=links, long=long_, M=M, kind=kind)


def person_markers(by_scan, ref, S=SETTINGS):
    """by_scan: {scan: {unit: points}} (person's points per scan, units already keyed like the reference).
    returns readings {marker: {scan: xyz}}, kind, cut (marker ids of a long unit that the scan only shows a stretch of)."""
    R = {}; kind = {}
    allp = {}
    for sc, U in by_scan.items():
        for k, P in U.items(): allp.setdefault(k, []).append(P)
    allp = {k: np.vstack(v) for k, v in allp.items()}
    # anchors for ends come from all scans together
    Mall, _ = unit_markers(allp, ref['links'], {}, S, S['near_person'])
    for sc, U in by_scan.items():
        # an end is only taken in a scan where the neighbour's center is known: pass the all-scan centers by adding nothing, ends use the scan's own neighbours or the all-scan centers
        M, kd = unit_markers(U, ref['links'], {}, S, S['near_person'])
        for k, (ax, _) in ref['long'].items():
            P = U.get(k)
            if P is None or len(P) < S['min_pts_end']: continue
            ns = [Mall['C:' + n] for a, b in ref['links'] for n in ((b,) if a == k else (a,) if b == k else ()) if 'C:' + n in Mall]
            c, pax, _ = pca_axis(P)
            if pax @ ax < 0: pax = -pax
            a, b, _ = _ends(P, pax, np.mean(ns, 0) if ns else None, S)
            M['A:' + k], M['B:' + k] = a, b; kd['A:' + k] = kd['B:' + k] = 'end'
        for m, x in M.items(): R.setdefault(m, {})[sc] = x; kind[m] = kd[m]
    # a long unit that a scan shows only a stretch of: its ends are not the unit's ends
    ratio = {}
    for k, (ax, L) in ref['long'].items():
        P = allp.get(k)
        if P is not None and len(P) >= S['min_pts_end']: ratio[k] = float(np.ptp((P - P.mean(0)) @ pca_axis(P)[1])) / L
    cut = set()
    if ratio:
        med = float(np.median(list(ratio.values())))
        for k, r in ratio.items():
            if r < S['cut_ratio'] * med: cut.update(['A:' + k, 'B:' + k])
    return R, kind, cut


def combine(readings):
    """readings {marker: {scan: xyz}} -> {marker: (xyz, scans, spread_mm)}"""
    out = {}
    for m, d in readings.items():
        X = np.array(list(d.values())); mu = X.mean(0)
        sp = float(max((np.linalg.norm(a - b) for a in X for b in X), default=0.0))
        out[m] = (mu, sorted(d), sp)
    return out


# ---------------------------------------------------------------- database
def read_person(path, person, byname):
    """path: one or more points databases, comma separated (points-all, points-mac ...), all in body space.
    point(person,aim,scan,..,x,y,z[,kind]) component(person,aim,name,refs,links). Boundary points (the scan cut the part) are not used.
    returns by_scan {scan: {unit: points}}, groups [ids], unmatched [ref names not in the reference]"""
    comp = {}; tmp = {}; unmatched = set()
    for p in path.split(','):
        c = sqlite3.connect(p)
        here = {}
        for a, r in c.execute('select aim,refs from component where person=?', (person,)):
            here[a] = parse_refs(r, byname); unmatched.update(x.strip() for x in (r or '').split(',') if x.strip() and x.strip().lower() not in byname)
        has_kind = 'kind' in [x[1] for x in c.execute('pragma table_info(point)')]
        q = 'select aim,scan,x,y,z from point where person=?' + (" and coalesce(kind,'')!='boundary'" if has_kind else '')
        for a, sc, x, y, z in c.execute(q, (person,)):
            if here.get(a): tmp.setdefault((ukey(here[a]), sc), []).append((x, y, z))
        for a, ids in here.items():
            if ids: comp.setdefault(ukey(ids), ids)
        c.close()
    by = {}
    for (k, sc), v in tmp.items(): by.setdefault(sc, {})[k] = np.array(v[::max(1, int(np.ceil(len(v) / SETTINGS['max_scan_pts'])))], float)
    return by, list(comp.values()), sorted(unmatched)


def write_db(path, rows):
    """rows: dict table -> (columns, list of tuples)"""
    c = sqlite3.connect(path)
    for t, (cols, data) in rows.items():
        c.execute('drop table if exists %s' % t); c.execute('create table %s (%s)' % (t, ','.join(cols)))
        c.executemany('insert into %s values (%s)' % (t, ','.join('?' * len(cols))), data)
    c.commit(); c.close()
