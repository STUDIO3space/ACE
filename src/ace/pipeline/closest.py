# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""closest.py: every person starts from the CLOSEST body of the database, not from one reference per sex.

Before level 1. Input: sex, and (each only if known) age, height, weight, and the rough sizes read from the first overview scan
(trunk length, shoulder width, hip width, chest width and depth, thigh bone and upper arm bone length).
Every body of the database is scored by how far it is from the person; the closest one gives the starting sizes, places and proportions
(above all for what the scan did not show). Part names, numbers and links always stay those of the reference atlas.
Never a guess: when even the closest body is farther than the database's own limit (the 95th percentile of how far its bodies are from
their own nearest neighbours), the person starts from the plain reference and MATCH.tsv says so.

  python -m ace.pipeline.closest database OUTDIR      DATABASE.tsv: every body in the database, how many can be matched against
  python -m ace.pipeline.closest match POINTS.db PERSON SEX [--age Y] [--height CM] [--weight KG] [--scans a,b] [--out DIR] [--exclude ID,..]
  python -m ace.pipeline.closest build  (maintainers: rebuilds closest-db.json from the source folders, see build())

Used by `ace start --closest` (OFF by default until a proof passes; options --age, --height, --weight) through plug()."""
import os, sys, json, gzip, math, pickle, sqlite3, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, 'data', 'closest-db.json')
ORD = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth']
# landmark parts: name in the reference atlas (lower case) <- name in TotalSegmentator output
LM = {}
for _s, _t in (('l', 'left'), ('r', 'right')):
    for _n, _o in enumerate(ORD, 1):
        LM['%s_rib_%s' % (_o, _s)] = 'rib_%s_%d' % (_t, _n)
    for _a, _b in (('hip_bone', 'hip'), ('femur', 'femur'), ('humerus', 'humerus'), ('clavicle', 'clavicula'), ('scapula', 'scapula'), ('kidney', 'kidney')):
        LM['%s_%s' % (_a, _s)] = '%s_%s' % (_b, _t)
for _v in ['c3', 'c4', 'c5', 'c6', 'c7', 't1', 't2', 't3', 't4', 't5', 't6', 't7', 't8', 't9', 't10', 't11', 't12', 'l1', 'l2', 'l3', 'l4', 'l5']:
    LM['vertebra_' + _v] = 'vertebrae_' + _v.upper()
for _x in ('sacrum', 'liver', 'spleen', 'stomach', 'pancreas', 'trachea', 'urinary_bladder'):
    LM[_x] = _x
TS2REF = {v: k for k, v in LM.items()}
TS2REF.update({'lung_left': 'lung_l', 'lung_right': 'lung_r'})      # the chest is read from the two lungs (every lobe together)
LUNG_TS = {'lung_l': ['lung_upper_lobe_left', 'lung_lower_lobe_left'], 'lung_r': ['lung_upper_lobe_right', 'lung_middle_lobe_right', 'lung_lower_lobe_right']}
LUNG_REF = {'lung_l': ['superior_lobe_of_left_lung', 'inferior_lobe_of_left_lung'], 'lung_r': ['superior_lobe_of_right_lung', 'middle_lobe_of_right_lung', 'inferior_lobe_of_right_lung']}
SIZES = ['trunk_len', 'spine_len', 'shoulder_w', 'hip_w', 'chest_w', 'chest_d', 'femur_len', 'humerus_len']
MIN_SIZES = 4            # fewer shared rough sizes than this: the person cannot be matched
# how much one unit of each thing counts (sigma = the spread that is "one step apart"; sizes use the spread inside the database)
W_SIZE, W_AGE, W_HEIGHT, W_WEIGHT = 1.0, 0.5, 1.0, 0.5
REACH_MM = 60.0          # how far a measured landmark bends what lies around it
SIG_AGE, SIG_HEIGHT_MM, SIG_WEIGHT_KG = 15.0, 70.0, 12.0


def _n(x): return float('nan') if x is None else float(x)


# ----------------------------------------------------------------------------- measures
def _ext(parts):
    """extent (max - min) of the union of points of these parts, in the body frame: (x, y)"""
    return None


def _top(parts):
    """the top of the trunk: the middle between the two collar bones, else the 7th neck vertebra (None when neither is whole)"""
    g = lambda k: parts[k]['cen'] if k in parts and not parts[k].get('cut') and parts[k].get('cen') is not None else None
    cl, cr = g('clavicle_l'), g('clavicle_r')
    if cl is not None and cr is not None: return (np.asarray(cl, float) + np.asarray(cr, float)) / 2
    c7 = g('vertebra_c7'); return None if c7 is None else np.asarray(c7, float)


def frame_of(parts):
    """body frame from the hips (left-right) and the sacrum to the top of the trunk (head-foot). rows = x, y, z unit vectors; None when not found"""
    g = lambda k: parts[k]['cen'] if k in parts and not parts[k].get('cut') and parts[k].get('cen') is not None else None
    hl, hr, sa, top = g('hip_bone_l'), g('hip_bone_r'), g('sacrum'), _top(parts)
    if hl is None or hr is None or top is None or sa is None: return None
    x = np.asarray(hr, float) - np.asarray(hl, float); x /= np.linalg.norm(x) + 1e-9
    z = top - np.asarray(sa, float); z = z - (z @ x) * x; z /= np.linalg.norm(z) + 1e-9
    return np.array([x, np.cross(z, x), z])


def measures(parts, frame=None):
    """parts {ref name: dict(cen, len, pts (N,3) or None, cut)} -> rough sizes (mm, nan = unknown). cut parts are never used."""
    ok = lambda k: k in parts and not parts[k].get('cut') and parts[k].get('cen') is not None
    d = lambda a, b: float(np.linalg.norm(np.asarray(parts[a]['cen'], float) - np.asarray(parts[b]['cen'], float))) if ok(a) and ok(b) else float('nan')
    m = {}
    top = _top(parts)
    m['trunk_len'] = float(np.linalg.norm(top - np.asarray(parts['sacrum']['cen'], float))) if top is not None and ok('sacrum') else float('nan')
    m['spine_len'] = d('vertebra_c7', 'sacrum')
    m['shoulder_w'] = d('clavicle_l', 'clavicle_r')
    m['hip_w'] = d('hip_bone_l', 'hip_bone_r')
    for nm, k in (('femur_len', 'femur'), ('humerus_len', 'humerus')):
        v = [parts[k + s]['len'] for s in ('_l', '_r') if ok(k + s) and parts[k + s].get('len')]
        m[nm] = float(np.max(v)) if v else float('nan')      # the longer side: a side cut short by the scan is only ever shorter
    F = frame
    if F is None: F = frame_of(parts)
    if F is not None and ok('lung_l') and ok('lung_r'):
        P = np.vstack([np.asarray(parts['lung_l']['pts'], float), np.asarray(parts['lung_r']['pts'], float)]) @ F.T
        m['chest_w'] = float(np.ptp(P[:, 0])); m['chest_d'] = float(np.ptp(P[:, 1]))
    else: m['chest_w'] = m['chest_d'] = float('nan')
    return m


def ct_part(a):
    """a TotalSegmentator row of m_ct.jsonl -> part record; box from the centre and the three sizes (the person lies in RAS)"""
    c = np.array(a['cen'], float); h = np.array([a['width_mm'], a['depth_mm'], a['height_mm']], float) / 2
    corners = np.array([c + h * np.array([sx, sy, sz]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
    return dict(cen=c.tolist(), len=a.get('length_mm'), pts=corners, cut=bool(a.get('edge')))


def ct_parts(d):
    """all landmark parts of one TotalSegmentator row, lungs joined from their lobes"""
    out = {TS2REF[k]: ct_part(v) for k, v in d['parts'].items() if k in TS2REF and k not in ('lung_left', 'lung_right')}
    for k, names in LUNG_TS.items():
        if all(n in d['parts'] for n in names):
            ps = [ct_part(d['parts'][n]) for n in names]; P = np.vstack([p['pts'] for p in ps])
            out[k] = dict(cen=P.mean(0).tolist(), len=None, pts=P, cut=any(p['cut'] for p in ps))
    return out


def parts_from_points(db, person, scans=None):
    """reference-named parts of one person from points.db: centre, longest extent (principal axis), points (thinned), cut by the scan edge"""
    con = sqlite3.connect('file:%s?mode=ro' % db.replace('\\', '/'), uri=True) if not isinstance(db, sqlite3.Connection) else db
    rows = [(a, n, s) for a, n, s in con.execute("SELECT aim,name,scan FROM part WHERE person=?", (person,)).fetchall() if n in TS2REF]
    cutset = set()
    if _has(con, 'cut'):
        q = "SELECT DISTINCT aim FROM cut WHERE person=?"; args = [person]
        if scans: q += ' AND scan IN (%s)' % ','.join('?' * len(scans)); args += list(scans)
        cutset = {a for (a,) in con.execute(q, args)}
    boxes = {}
    for sc_, bx in con.execute("SELECT scan,box FROM scan WHERE person=? AND box IS NOT NULL", (person,)):
        try: B = np.array(json.loads(bx), float); boxes[sc_] = (B.min(0), B.max(0))
        except Exception: pass
    out = {}
    for aim, ref, sc in rows:
        ref = TS2REF[ref]
        if ref in out: continue
        q = 'SELECT x,y,z,scan FROM point WHERE person=? AND aim=?'; args = [person, aim]
        if scans: q += ' AND scan IN (%s)' % ','.join('?' * len(scans)); args += list(scans)
        R = con.execute(q, args).fetchall()
        if len(R) < 30: continue
        P = np.array([r[:3] for r in R], float); sc = np.array([r[3] for r in R])
        edge = False                                   # points touching the edge of their scan's box: the part is cut there, its size is not known
        for s_ in set(sc.tolist()):
            if s_ in boxes:
                lo, hi = boxes[s_]; Q = P[sc == s_]
                if (Q.min(0) <= lo + 4.0).any() or (Q.max(0) >= hi - 4.0).any(): edge = True
        if len(P) > 4000: P = P[np.random.RandomState(1).choice(len(P), 4000, replace=False)]
        c = P.mean(0); u, s, vt = np.linalg.svd(P - c, full_matrices=False); pr = (P - c) @ vt[0]
        out[ref] = dict(cen=c.tolist(), len=float(np.ptp(pr)), pts=P, cut=aim in cutset or edge)
    return out


def _has(con, table, col=None):
    r = con.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()
    return bool(r) and (col is None or col in (r[0] or ''))


def parts_from_ref(pkl, names=None):
    """reference body tables (list of dicts with name, V) -> same records"""
    d = pickle.load(open(pkl, 'rb')); out = {}
    for x in d:
        k = x['name'].lower()
        if k in LM and x.get('V') is not None and len(x['V']):
            P = np.asarray(x['V'], float); c = P.mean(0); u, s, vt = np.linalg.svd(P[::max(1, len(P) // 4000)] - c, full_matrices=False)
            out[k] = dict(cen=c.tolist(), len=float(np.ptp((P - c) @ vt[0])), pts=P[::max(1, len(P) // 4000)], cut=False)
    by = {x['name'].lower(): x for x in d if x.get('V') is not None}
    for k, names in LUNG_REF.items():
        if all(n in by for n in names):
            P = np.vstack([np.asarray(by[n]['V'], float)[::20] for n in names]); out[k] = dict(cen=P.mean(0).tolist(), len=None, pts=P, cut=False)
    return out


# ----------------------------------------------------------------------------- the database
def load_db(path=None):
    p = path or DB_PATH
    op = gzip.open if p.endswith('.gz') else open
    with op(p, 'rt', encoding='utf-8') as f: return json.load(f)


def usable(b):
    """a body can be matched against: sex known, healthy (no pathology), and at least MIN_SIZES rough sizes measured"""
    n = sum(1 for k in SIZES if b['m'].get(k) is not None and not (isinstance(b['m'][k], float) and math.isnan(b['m'][k])))
    return b.get('sex') in ('M', 'F') and b.get('healthy') is True and n >= MIN_SIZES and b.get('licence_ok', True)


def _val(x): return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def sigmas(bodies):
    """spread of every size inside the database, per sex (robust: 1.4826 * median absolute deviation)"""
    out = {}
    for sx in ('M', 'F'):
        for k in SIZES:
            v = np.array([b['m'][k] for b in bodies if b['sex'] == sx and _val(b['m'].get(k)) is not None], float)
            out[(sx, k)] = max(1.4826 * float(np.median(np.abs(v - np.median(v)))), 3.0) if len(v) >= 8 else None
    return out


def distance(q, b, sig):
    """q: dict(sex, age, height_mm, weight_kg, m). returns (distance, {measure: (q value, b value, z)}, unknown list)"""
    zs = {}; unknown = []
    for k in SIZES:
        qv, bv = _val(q['m'].get(k)), _val(b['m'].get(k)); s = sig.get((q['sex'], k))
        if qv is None: unknown.append(k + ' (person: not measured)'); continue
        if bv is None or s is None: unknown.append(k + ' (body: not measured)'); continue
        zs[k] = (qv, bv, (qv - bv) / s, W_SIZE)
    for k, qv, bv, s, w in (('age', q.get('age'), b.get('age'), SIG_AGE, W_AGE), ('height_mm', q.get('height_mm'), b.get('height_mm'), SIG_HEIGHT_MM, W_HEIGHT),
                            ('weight_kg', q.get('weight_kg'), b.get('weight_kg'), SIG_WEIGHT_KG, W_WEIGHT)):
        if qv is None: continue
        if bv is None: unknown.append(k + ' (body: unknown)'); continue
        zs[k] = (qv, bv, (qv - bv) / s, w)
    ns = sum(1 for k in zs if k in SIZES)
    if ns < MIN_SIZES: return None, zs, unknown
    num = sum(w * z * z for (_, _, z, w) in zs.values()); den = sum(w for (_, _, _, w) in zs.values())
    return math.sqrt(num / den), zs, unknown


def own_limit(db, pct=95):
    """how far a body of the database is from its own nearest neighbour (same sex), 95th percentile = the limit for 'close enough'"""
    bodies = [b for b in db['bodies'] if usable(b)]; sig = sigmas(bodies); nn = []
    rng = np.random.RandomState(0); pick = bodies if len(bodies) <= 400 else [bodies[i] for i in rng.choice(len(bodies), 400, replace=False)]
    for b in pick:
        q = dict(sex=b['sex'], age=b.get('age'), height_mm=b.get('height_mm'), weight_kg=b.get('weight_kg'), m=b['m'])
        best = None
        for c in bodies:
            if c['id'] == b['id'] or c['sex'] != b['sex']: continue
            dd, _, _ = distance(q, c, sig)
            if dd is not None and (best is None or dd < best): best = dd
        if best is not None: nn.append(best)
    return float(np.percentile(nn, pct)) if len(nn) >= 10 else None


def match(db, q, exclude=(), top=10):
    """score every usable body of the same sex; returns dict(ranks=[...], limit, too_far, closest, why)"""
    allb = [b for b in db['bodies'] if b['id'] not in exclude]
    cand = [b for b in allb if usable(b) and b['sex'] == q['sex']]
    sig = sigmas([b for b in db['bodies'] if usable(b)])
    lim = db.get('limit')
    if lim is None: lim = own_limit(db)
    rows = []
    for b in cand:
        dd, zs, unk = distance(q, b, sig)
        if dd is not None: rows.append((dd, b, zs, unk))
    rows.sort(key=lambda r: r[0])
    res = dict(ranks=rows[:top], n_candidates=len(cand), n_scored=len(rows), limit=lim, closest=None, too_far=False, why='')
    if not rows:
        res['why'] = 'no body of this sex in the database can be compared on at least %d rough sizes with this person' % MIN_SIZES; res['too_far'] = True; return res
    d0, b0, zs, unk = rows[0]
    if lim is not None and d0 > lim:
        res['too_far'] = True
        res['why'] = 'the closest body (%s) is %.2f away, farther than the database limit %.2f (95 of 100 bodies are nearer than that to their own nearest neighbour): nobody is close enough, the plain reference is used' % (b0['id'], d0, lim)
    else:
        res['closest'] = b0
        worst = max((k for k in zs if k in SIZES), key=lambda k: abs(zs[k][2]), default=None)
        res['why'] = 'closest of %d scored bodies, distance %.2f (limit %s); %d measures compared%s' % (len(rows), d0, ('%.2f' % lim) if lim else 'none', len(zs), ('; farthest on %s (%.1f vs %.1f mm)' % (worst, zs[worst][0], zs[worst][1])) if worst else '')
    return res


def write_match(path, q, res, db):
    with open(path, 'w', encoding='utf-8') as f:
        f.write('rank\tbody\tkind\tsource\tsex\tage\tdistance\t' + '\t'.join('d_' + k for k in SIZES + ['age', 'height_mm', 'weight_kg']) + '\tunknown\twhy\n')
        for i, (dd, b, zs, unk) in enumerate(res['ranks'], 1):
            cell = lambda k: ('%+.2f' % zs[k][2]) if k in zs else ''
            f.write('%d\t%s\t%s\t%s\t%s\t%s\t%.3f\t%s\t%s\t%s\n' % (i, b['id'], b.get('kind', ''), b.get('source', ''), b['sex'], b.get('age', ''), dd,
                    '\t'.join(cell(k) for k in SIZES + ['age', 'height_mm', 'weight_kg']), '; '.join(unk), res['why'] if i == 1 else ''))
        f.write('# person: sex %s, age %s, height_mm %s, weight_kg %s, sizes %s\n' % (q['sex'], q.get('age'), q.get('height_mm'), q.get('weight_kg'),
                json.dumps({k: (None if _val(v) is None else round(v, 1)) for k, v in q['m'].items()})))
        f.write('# bodies in database %d, usable to match against %d, same sex and comparable %d; limit %s; result: %s\n' % (
            len(db['bodies']), sum(1 for b in db['bodies'] if usable(b)), res['n_scored'], res['limit'], 'TOO FAR, plain reference' if res['too_far'] else 'closest = ' + res['closest']['id']))


# ----------------------------------------------------------------------------- from the closest body to a starting reference
def adapt(ref_in, ref_out, body, smooth=None, exclude_names=()):
    """Move the reference body (pkl of dicts name, V, F, ...) so that its landmark parts sit where the closest body has them: a rigid fit of the
    body's landmark centres onto the reference's, then one overall size plus one smooth bend that ends REACH_MM or so away from what was measured. Parts keep their
    shape; what the body did not measure moves with the field. Names, ids, faces and links are not touched. Returns a dict about what was used."""
    from scipy.interpolate import RBFInterpolator
    if smooth is None: smooth = float(os.environ.get('ACE_CLOSEST_SMOOTH') or 0.5)       # 0.5: landmarks met within about 3 mm; 1e9: one overall size only
    d = pickle.load(open(ref_in, 'rb'))
    refc = {}
    for x in d:
        k = x['name'].lower()
        if k in LM and x.get('V') is not None and len(x['V']): refc[k] = np.asarray(x['V'], float).mean(0)
    bc = {k: np.array(v['cen'], float) for k, v in body['parts'].items() if not v.get('cut') and k in refc}
    ks = sorted(bc)
    if len(ks) < 8: return dict(used=len(ks), changed=False, note='body has fewer than 8 landmark parts')
    A = np.array([bc[k] for k in ks]); B = np.array([refc[k] for k in ks])        # body frame -> reference frame, rigid
    from .level1.markers import kabsch
    s, R, t = kabsch(A, B, False)
    T = A @ R.T + t
    resid = np.linalg.norm(T - B, axis=1)
    # drop landmarks that sit far from the rigid fit (left/right naming, pose) and fit again
    keep = resid <= max(np.median(resid) * 3.0, 15.0)
    if keep.sum() < 8: return dict(used=int(keep.sum()), changed=False, note='too few landmarks agree with the rigid fit')
    # what was measured bends the body only around itself (REACH_MM); everywhere else a part keeps its natural shape and takes one overall size:
    # a side nobody measured is never stretched by what was measured far away from it
    B, T = B[keep], T[keep]; q, Q, u = kabsch(B, T, True); whole = lambda X: q * (X @ Q.T) + u
    near = RBFInterpolator(B, T - whole(B), kernel='gaussian', epsilon=1.0 / REACH_MM, smoothing=smooth, degree=-1)
    n = 0
    for x in d:
        if x.get('V') is None or not len(x['V']): continue
        V = np.asarray(x['V'], float); step = 200000
        x['V'] = np.vstack([whole(V[i:i + step]) + near(V[i:i + step]) for i in range(0, len(V), step)]).astype(x['V'].dtype); n += 1
    pickle.dump(d, open(ref_out, 'wb'), protocol=4)
    return dict(used=len(B), of=len(ks), size=float(q), changed=True, parts_moved=n, rigid_resid_mm=float(np.median(resid)), note='')


# ----------------------------------------------------------------------------- the plug for `ace start`
def parse_vitals(age=None, height=None, weight=None):
    """height in cm (or mm if over 300), weight in kg"""
    h = None if height in (None, '') else float(height); h = None if h is None else (h if h > 300 else h * 10.0)
    return dict(age=None if age in (None, '') else float(age), height_mm=h, weight_kg=None if weight in (None, '') else float(weight))


def plug(points_db, person, sex, ref_pkl, out_dir, scans=None, vitals=None, say=print, dbpath=None, exclude=(), force=False):
    """Before level 1. Reads the person's overview points, matches, writes MATCH.tsv in out_dir; returns the reference pkl level 1 must use
    (the adapted copy of ref_pkl, or ref_pkl itself when nobody is close enough / too little is measured)."""
    os.makedirs(out_dir, exist_ok=True)
    try: db = load_db(dbpath)
    except Exception as e: say('closest body: database not readable (%s): plain reference' % e); return ref_pkl
    parts = parts_from_points(points_db, person, scans)
    q = dict(sex=sex, m=measures(parts), **(vitals or dict(age=None, height_mm=None, weight_kg=None)))
    res = match(db, q, exclude=set(exclude) | {person})
    write_match(os.path.join(out_dir, 'MATCH.tsv'), q, res, db)
    known = [k for k in SIZES if _val(q['m'].get(k)) is not None]
    if res['closest'] is None and force and res['ranks']:         # tests only: use the nearest even though it is too far
        res['closest'] = res['ranks'][0][1]; res['why'] = 'FORCED (too far): ' + res['why']
    if res['closest'] is None:
        say('closest body: none used: %s (sizes known: %d of %d)' % (res['why'], len(known), len(SIZES))); return ref_pkl
    b = res['closest']
    out = os.path.join(out_dir, 'ref-closest-%s.pkl' % sex)
    info = adapt(ref_pkl, out, b)
    open(os.path.join(out_dir, 'MATCH.json'), 'w').write(json.dumps(dict(closest=b['id'], distance=res['ranks'][0][0], limit=res['limit'], adapt=info, sizes_known=known), default=float))
    if not info.get('changed'): say('closest body %s found but not used: %s' % (b['id'], info.get('note'))); return ref_pkl
    say('closest body %s (%s, age %s), distance %.2f, limit %.2f, %d landmark parts; starting reference written' % (b['id'], b.get('kind', ''), b.get('age', '?'), res['ranks'][0][0], res['limit'] or 0, info['used']))
    return out


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'match':
        import argparse
        ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('db'); ap.add_argument('person'); ap.add_argument('sex')
        ap.add_argument('--age'); ap.add_argument('--height'); ap.add_argument('--weight'); ap.add_argument('--scans'); ap.add_argument('--out', default='.'); ap.add_argument('--exclude', default='')
        o = ap.parse_args(a); v = parse_vitals(o.age, o.height, o.weight); db = load_db()
        parts = parts_from_points(o.db, o.person, o.scans.split(',') if o.scans else None)
        q = dict(sex=o.sex, m=measures(parts), **v); res = match(db, q, exclude=set(o.exclude.split(',')) | {o.person})
        os.makedirs(o.out, exist_ok=True); write_match(os.path.join(o.out, 'MATCH.tsv'), q, res, db); print(res['why'])
    else: print(__doc__)
