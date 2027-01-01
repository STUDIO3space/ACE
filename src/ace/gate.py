# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""gate.py : one script check for every row of OLD-FAULTS.tsv, on a body folder (merged glb files) or a built page (person/*.glb).
Generic: parts are found by the reference's own tables (name, system, family, encl, mirror, contacts); no part is named here and no person.
A body = {name: (V (n,3) mm, F (m,3))}. The reference = the same from the reference file, in its own frame; the body is first fitted onto
the reference by the parts both hold (similarity, robust), so frames and size of the person do not matter.
Every check returns a Result: tested (how many items it could test), bad (how many failed), worst, ok. tested == 0 is NOT a pass.
Numbers come from data/gate.tsv (key, value, reason), not from this file.  Run: python tests/gate_checks.py --help"""
import csv, os, re, pickle
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
UP = 2


def gate_table(path=None):
    """data/gate.tsv -> {key: float}"""
    path = path or os.path.join(HERE, 'pipeline', 'merge', 'data', 'gate.tsv')
    out = {}
    with open(path, encoding='utf8') as f:
        for r in csv.reader(f, delimiter='\t'):
            if r and not r[0].startswith('#') and len(r) >= 2:
                out[r[0]] = float(r[1])
    return out


def norm(name):
    """a glb node 'ID_name' or a plain name -> the reference's lower-case name"""
    return re.sub(r'^\d+_', '', str(name).strip()).lower()


class Result:
    def __init__(self, row, tested=0, bad=0, worst=0.0, detail='', note=''):
        self.row, self.tested, self.bad, self.worst, self.detail, self.note = row, tested, bad, worst, detail, note
    @property
    def ok(self): return self.tested > 0 and self.bad == 0
    @property
    def verdict(self): return 'NOT CHECKED' if self.tested == 0 else ('pass' if self.bad == 0 else 'FAIL')
    def line(self): return '%s\t%s\t%d\t%d\t%.3g\t%s' % (self.row, self.verdict, self.tested, self.bad, self.worst, self.detail)


# ---- reading ------------------------------------------------------------------------------------------------
def read_glbs(paths, ids=None):
    """glb files -> {reference name: (V, F)}. A node is 'ID_name': the ID is the reference's own id (parts table, column aim) and names the part; no ID: the name."""
    import trimesh
    ids = ids or {}; out = {}
    for p in paths:
        sc = trimesh.load(p)
        for k, g in sc.geometry.items():
            if len(g.vertices) and len(g.faces):
                m = re.match(r'^(\d+)_', str(k)); out[ids.get(m.group(1)) or norm(k) if m else norm(k)] = (np.asarray(g.vertices, float), np.asarray(g.faces, int))
    if out:
        ext = np.ptp(np.vstack([v for v, f in out.values()]), 0).max()
        if ext < 5: out = {k: (v * 1000, f) for k, (v, f) in out.items()}      # metres -> mm
    return out


def read_tsv(path):
    with open(path, encoding='utf8') as f:
        return list(csv.DictReader((l for l in f if not l.startswith('#')), delimiter='\t'))


def read_tables(refs, tag):
    """the per-reference tables of a refs folder: encl, mirror, contacts (gap only), parts (system, family)"""
    from ace.pipeline.merge.body import Plain
    def pk(n):
        with open(os.path.join(refs, '%s-%s.pkl' % (n, tag)), 'rb') as f:
            return pickle.load(f)
    t = {'encl': pk('encl'), 'mirror': pk('mirror')}
    con = pk('contacts'); t['contacts'] = {k: float(v['gap']) for k, v in con.items()}
    rows = [r for r in read_tsv(os.path.join(refs, 'parts-%s.tsv' % tag)) if r.get('name')]
    t['parts'] = {r['name'].strip().lower(): (r['system'], r['family']) for r in rows}; t['ids'] = {str(r['aim']).strip(): r['name'].strip().lower() for r in rows}
    return t


def fit_onto(body, ref, keep=0.8):
    """similarity {R, s, a, b} taking the body onto the reference, from the centroids of the parts both hold; the worst fifth is dropped, three times. None if too few."""
    from ace.pipeline.merge.rulekit import _umeyama
    names = [n for n in body if n in ref and len(body[n][0]) > 50]
    if len(names) < 6: return None
    A = np.array([body[n][0].mean(0) for n in names]); B = np.array([ref[n][0].mean(0) for n in names]); ok = np.ones(len(names), bool)
    for _ in range(3):
        a, b = A[ok].mean(0), B[ok].mean(0); R, s = _umeyama(A[ok] - a, B[ok] - b)
        d = np.linalg.norm(s * (A - a) @ R.T + b - B, axis=1); ok = d <= np.quantile(d, keep)
    return dict(R=R, s=s, a=a, b=b)


def apply_fit(M, V): return M['s'] * (np.asarray(V, float) - M['a']) @ M['R'].T + M['b']


def align(body, ref):
    M = fit_onto(body, ref)
    if M is None: return None, None
    return {n: (apply_fit(M, v), f) for n, (v, f) in body.items()}, M


def surface_normals(V, F):
    import trimesh
    return np.asarray(trimesh.Trimesh(V, F, process=False).vertex_normals)


def pick(V, k, seed=7):
    return V if len(V) <= k else V[np.random.default_rng(seed).choice(len(V), k, False)]


# ---- row 1: head outline against the reference profile; row 2 shares the cover test --------------------------
def cover_shares(body, ref, tab, G, zone=None):
    """for each pair (n held inside m by the reference, share >= cover_share): share of n's points outside m by more than cover_depth mm, body and reference"""
    from ace.pipeline.merge import rulekit as rk
    out, nrm, trs = {}, {}, {}
    for n, L in tab['encl'].items():
        if n not in body or n not in ref: continue
        for m, sh in L:
            if sh < G['cover_share'] or m not in body or m not in ref: continue
            if zone is not None and not zone(ref[n][0]): continue
            if m not in nrm:
                nrm[m] = surface_normals(*body[m]); trs[m] = cKDTree(body[m][0])
            sb, _ = rk.outside(pick(body[n][0], 200), body[m][0], nrm[m], G['cover_depth'], trs[m])
            if (n, m) not in out: out[(n, m)] = [sb, None]
    rn, rt = {}, {}
    for (n, m) in out:
        if m not in rn: rn[m] = surface_normals(*ref[m]); rt[m] = cKDTree(ref[m][0])
        out[(n, m)][1] = rk.outside(pick(ref[n][0], 200), ref[m][0], rn[m], G['cover_depth'], rt[m])[0]
    return out


def check_cover(body, ref, tab, G, row='covering layer outside what it covers', zone=None):
    sh = cover_shares(body, ref, tab, G, zone)
    bad = [(k, v[0] - v[1]) for k, v in sh.items() if v[0] - v[1] > G['cover_tol']]
    worst = max([v[0] - v[1] for v in sh.values()] or [0.0])
    return Result(row, len(sh), len(bad), worst, 'pairs held inside a layer by the reference, share of the covered part outside beyond the reference > %.2f: %d%s' % (
        G['cover_tol'], len(bad), '; worst ' + ' in '.join(sorted(bad, key=lambda x: -x[1])[0][0]) if bad else ''))


def silhouette(V, axis, ax_up=UP, step=4.0):
    z = V[:, ax_up]; b = np.floor((z.max() - z) / step).astype(int); w = {}
    for i in np.unique(b):
        s = V[b == i][:, axis]; w[int(i)] = float(s.max() - s.min())
    return w


def check_head(body, ref, tab, G, row='head outline against the reference profile'):
    """the head zone = the top head_share of the reference height. Width of the outline (front and side) at set depths below the top, body / reference,
    must stay >= head_width_min (a pointed head has a thin top); and the top of what a layer covers sits under it by no more than the reference gap + head_gap_extra mm."""
    allr = np.vstack([v for v, f in ref.values()]); H = np.ptp(allr[:, UP]); ztop = allr[:, UP].max(); zcut = ztop - G['head_share'] * H
    inr = [n for n in ref if ref[n][0][:, UP].mean() > zcut and n in body]
    if len(inr) < 3: return Result(row, 0, 0, 0, 'fewer than 3 reference parts in the head zone are in this body')
    Vb = np.vstack([body[n][0] for n in inr]); Vr = np.vstack([ref[n][0] for n in inr])
    # the whole body's top, not only these parts, is the outline: use every part that reaches the zone
    Vb = np.vstack([v for n, (v, f) in body.items() if v[:, UP].max() > zcut]); Vb = Vb[Vb[:, UP] > zcut]
    Vr = np.vstack([v for n, (v, f) in ref.items() if v[:, UP].max() > zcut and n in body]); Vr = Vr[Vr[:, UP] > zcut]
    tested = bad = 0; worst = 1.0; msgs = []
    for axis, nm in ((0, 'front'), (1, 'side')):
        wb, wr = silhouette(Vb, axis), silhouette(Vr, axis)
        for d in (G['head_d1'], G['head_d2'], G['head_d3']):
            i = int(d // 4);
            if i in wb and i in wr and wr[i] > 20:
                tested += 1; r = wb[i] / wr[i]; worst = min(worst, r)
                if r < G['head_width_min']: bad += 1; msgs.append('%s %.0f mm below the top: %.2f of the reference width' % (nm, d, r))
    topb, topr = Vb[:, UP].max(), Vr[:, UP].max()
    tested += 1
    if topb - topr > G['head_top_extra']: bad += 1; msgs.append('top %.0f mm above the reference top' % (topb - topr))
    # skull cap over its content: covered pairs in the zone, top gap
    for n, L in tab['encl'].items():
        if n not in body or n not in ref or ref[n][0][:, UP].mean() < zcut: continue
        for m, sh in L:
            if sh < G['cover_share'] or m not in body or m not in ref: continue
            gb = body[m][0][:, UP].max() - body[n][0][:, UP].max(); gr = ref[m][0][:, UP].max() - ref[n][0][:, UP].max()
            tested += 1
            if gb - gr > G['head_gap_extra']: bad += 1; msgs.append('%s over %s: gap %.0f mm, reference %.0f' % (m, n, gb, gr))
    return Result(row, tested, bad, worst, '; '.join(msgs[:4]) or 'outline widths and top gaps within the reference')


# ---- row 3: torn or folded parts -----------------------------------------------------------------------------
def check_torn(body, ref, tab, G, row='torn or folded parts'):
    tested = bad = 0; worst = 0.0; names = []; flipped = []
    for n, (V, F) in body.items():
        if n not in ref or len(ref[n][0]) != len(V) or not np.array_equal(ref[n][1], F): continue
        Vr = ref[n][0]
        def fn(P): a = P[F[:, 1]] - P[F[:, 0]]; b = P[F[:, 2]] - P[F[:, 0]]; return np.cross(a, b)
        nb, nr = fn(V), fn(Vr); ln = np.linalg.norm(nb, axis=1) * np.linalg.norm(nr, axis=1); ok = ln > 1e-12
        turned = float((np.einsum('ij,ij->i', nb[ok], nr[ok]) < 0).mean()) if ok.any() else 0.0
        if turned > 0.5: flipped.append(n); turned = 1 - turned        # the whole winding is reversed (a mirrored copy), not folded: counted apart
        E = np.unique(np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)
        lb = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1); lr = np.linalg.norm(Vr[E[:, 0]] - Vr[E[:, 1]], axis=1); k = lr > 0.5
        ragged = float((lb[k] > G['torn_edge_ratio'] * lr[k]).mean()) if k.any() else 0.0
        tested += 1; worst = max(worst, turned, ragged)
        if turned > G['torn_turned_max'] or ragged > G['torn_ragged_max']: bad += 1; names.append('%s (turned %.3f, stretched edges %.3f)' % (n, turned, ragged))
    return Result(row, tested, bad, worst, '%d same-mesh parts; %d with every triangle turned (winding reversed, not counted as folds)%s; worst: %s' % (tested, len(flipped), ' e.g. ' + flipped[0] if flipped else '', '; '.join(names[:3]) or 'none over the limits'))


# ---- rows 4, 5, 6: vertebrae, joint gaps, left and right ---------------------------------------------------------
def _axes(V):
    c = V.mean(0); u, s, vt = np.linalg.svd(V[::max(1, len(V) // 400)] - c, full_matrices=False); return c, vt


def check_chain(body, ref, tab, G, row='vertebrae single, tilted, gaps'):
    fam = [n for n, (s, f) in tab['parts'].items() if f == 'vertebra' and n in ref]
    fam.sort(key=lambda n: -ref[n][0][:, UP].mean()); tested = bad = 0; worst = 0.0; msgs = []
    miss = [n for n in fam if n not in body]
    if miss: bad += 1; msgs.append('%d of %d vertebrae of the reference are missing (%s ...)' % (len(miss), len(fam), miss[0]))
    pres = [n for n in fam if n in body]
    for a, b in zip(pres, pres[1:]):
        ca, va = _axes(body[a][0]); cb, vb = _axes(body[b][0]); ra, rva = _axes(ref[a][0]); rb, rvb = _axes(ref[b][0])
        db, dr = np.linalg.norm(ca - cb), np.linalg.norm(ra - rb); tested += 1
        tilt = np.degrees(np.arccos(min(1, abs(float(va[2] @ vb[2]))))) - np.degrees(np.arccos(min(1, abs(float(rva[2] @ rvb[2])))))
        ratio = db / dr if dr > 1e-6 else 1.0; worst = max(worst, abs(ratio - 1))
        if abs(ratio - 1) > G['chain_dist'] or abs(tilt) > G['chain_tilt']: bad += 1; msgs.append('%s-%s distance %.2f of reference, tilt %+.0f deg' % (a, b, ratio, tilt))
    return Result(row, tested + (1 if fam else 0), bad, worst, '%d vertebrae in the reference, %d here; %s' % (len(fam), len(pres), '; '.join(msgs[:3]) or 'pair distances and tilts within limits'))


def _gap(A, B):
    return float(cKDTree(B).query(pick(A, 300))[0].min())


def check_joint_gaps(body, ref, tab, G, row='shoulders, knees and other joints apart'):
    hard = {n for n, (s, f) in tab['parts'].items() if s == 'skeleton'}; tested = bad = 0; worst = 0.0; msgs = []
    for (a, b), g in tab['contacts'].items():
        if a in hard and b in hard and a in body and b in body and g <= G['joint_ref_gap']:
            gb = _gap(body[a][0], body[b][0]); tested += 1; ex = gb - g; worst = max(worst, ex)
            if ex > G['joint_extra']: bad += 1; msgs.append('%s-%s %.1f mm (reference %.1f)' % (a, b, gb, g))
    return Result(row, tested, bad, worst, 'touching bone pairs of the reference opened by more than %.0f mm: %d%s' % (G['joint_extra'], bad, '; ' + '; '.join(msgs[:3]) if msgs else ''))


def check_hang(body, ref, tab, G, row='left and right hang (unscanned lower legs)'):
    allr = np.vstack([v for v, f in ref.values()]); H = np.ptp(allr[:, UP]); zlow = allr[:, UP].min() + G['hang_share'] * H
    tested = bad = 0; worst = 0.0; msgs = []; seen = set(); rows = []
    for n, m in tab['mirror'].items():
        if n in seen or m not in body or n not in body or n not in ref or m not in ref or (m, n) in seen: continue
        seen.add((n, m))
        if ref[n][0][:, UP].mean() > zlow: continue
        db = body[n][0][:, UP].min() - body[m][0][:, UP].min(); dr = ref[n][0][:, UP].min() - ref[m][0][:, UP].min()
        cb = body[n][0][:, UP].mean() - body[m][0][:, UP].mean(); cr = ref[n][0][:, UP].mean() - ref[m][0][:, UP].mean()
        rows.append((n, m, db - dr, cb - cr, 1.0 if n < m else -1.0))
    if rows:      # a roll of the whole fit shows as one common offset (sign by which side is named first): taken out, only a part off its neighbours counts
        bl = np.median([r[2] * r[4] for r in rows]); bc = np.median([r[3] * r[4] for r in rows])
        for n, m, e1, e2, sg in rows:
            ex = max(abs(e1 - bl * sg), abs(e2 - bc * sg)); tested += 1; worst = max(worst, ex)
            if ex > G['hang_mm']: bad += 1; msgs.append('%s/%s differ %.0f mm in height' % (n, m, ex))
    return Result(row, tested, bad, worst, 'left/right pairs in the lower %.0f%% of the body whose height differs from the reference pair by > %.0f mm: %d%s' % (100 * G['hang_share'], G['hang_mm'], bad, '; ' + '; '.join(msgs[:2]) if msgs else ''))


# ---- rows 7, 8: part count, other sex / outside area ----------------------------------------------------------------
def check_count(body, ref, left_out, G, row='parts missing from the original', failed=0):
    """parts in the reference = drawn + left out with a reason. left_out = {name: reason}."""
    drawn = {n for n in ref if n in body}; lo = {n for n, r in left_out.items() if n in ref and str(r).strip()}
    unacc = sorted(n for n in ref if n not in drawn and n not in lo)
    return Result(row, len(ref), len(unacc) + failed, float(len(unacc) + failed), 'reference %d = drawn %d + left out or kept as the reference with a reason %d + unaccounted %d%s; traced outlines that failed to merge: %d' % (len(ref), len(drawn), len(lo & set(ref)), len(unacc), ' (e.g. ' + ', '.join(unacc[:3]) + ')' if unacc else '', failed))


def check_sex_area(body, ref, other_ref, G, row='part of the other sex or outside its area'):
    """parts only the OTHER sex's reference holds must not be drawn; no part may lie wholly outside the reference body's box (+ margin)"""
    only = {n for n in other_ref if n not in ref}; wrong = sorted(n for n in body if n in only)
    allr = np.vstack([v for v, f in ref.values()]); lo, hi = allr.min(0), allr.max(0); mg = G['area_margin'] * np.ptp(allr, 0)
    out = sorted(n for n, (v, f) in body.items() if n in ref and ((v.mean(0) < lo - mg).any() or (v.mean(0) > hi + mg).any()))
    return Result(row, len(body), len(wrong) + len(out), float(len(wrong) + len(out)), 'other-sex parts drawn: %d%s; parts with their centre outside the body box: %d%s' % (len(wrong), ' (' + ', '.join(wrong[:3]) + ')' if wrong else '', len(out), ' (' + ', '.join(out[:3]) + ')' if out else ''))


# ---- row 9: breast over a pressed muscle: the chest cut and the draw order --------------------------------------------
def page_priority(js_text):
    """the page's draw rank per layer, read from its own program text (source or bundle): {skin: 0, fat: 1, ...}; None if not found"""
    m = re.search(r'skin\s*:\s*0\s*,\s*fat\s*:\s*1[^}]*', js_text)
    if not m: return None
    return {k: float(v) for k, v in re.findall(r'(\w+)\s*:\s*([\d.]+)', m.group(0) if m.group(0).startswith('skin') else 'skin:0,' + m.group(0))}


STEM = {'skeleton': 'bone', 'muscles': 'muscle', 'organs': 'organ', 'joints': 'joint', 'vessels': 'vessel', 'nerves': 'nerve', 'lymph': 'lymph', 'skin': 'skin'}


def check_draw_order(tab, prio, G, present=None, row='draw order: a covering layer is drawn after what it covers'):
    """see-through layers blend back to front: what a layer covers is drawn first. Pairs from the encl table, systems from the parts table, ranks from the page."""
    if not prio: return Result(row, 0, 0, 0, 'the page program holds no draw ranks to read')
    pairs = {}
    for n, L in tab['encl'].items():
        sn = tab['parts'].get(n, (None,))[0]
        if sn is None or (present is not None and n not in present): continue
        for m, sh in L:
            sm = tab['parts'].get(m, (None,))[0]
            if sm is None or sh < G['cover_share'] or STEM.get(sn) not in prio or STEM.get(sm) not in prio or sn == sm: continue
            pairs[(sm, sn)] = pairs.get((sm, sn), 0) + 1
    bad = {k: v for k, v in pairs.items() if prio[STEM[k[0]]] < prio[STEM[k[1]]]}
    return Result(row, sum(pairs.values()), sum(bad.values()), float(len(bad)), 'covering-layer pairs by system: %d kinds, drawn the wrong way round: %s' % (len(pairs), ', '.join('%s over %s (%d)' % (a, b, v) for (a, b), v in bad.items()) or 'none'))
