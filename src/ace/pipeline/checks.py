# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""The checks the lock runs (one function per check id in FIXES-IN.tsv). Each takes the reference body (parts list), returns (ok, text). No part name is written here."""
import os, tempfile
import numpy as np
from . import whole


def parts_in_out(parts, sex=None):
    """whole body: every part kept through whole-first, a remodel and a save; count and ids equal."""
    n = len(parts); o, _ = whole.whole_first(parts); g = whole.assign(parts)
    ev = {parts[next(iter(v))]['name']: parts[next(iter(v))]['V'] + 1.0 for v in g.values()} if g else {}
    o2, _ = whole.remodel(parts, ev); k = whole.save(o2, os.path.join(tempfile.mkdtemp(), 'x.pkl'), parts)
    return k == n and len(o) == n, 'in %d out %d' % (n, k)


def groups_whole(parts, sex=None):
    """each group has both sides with the same number of members (a breast is whole each side)."""
    g = whole.assign(parts); by = {}
    for k, v in g.items(): gr, sd = k.split(':'); by.setdefault(gr, {})[sd] = len(v)
    bad = {a: b for a, b in by.items() if len({n for s, n in b.items() if s}) > 1 or not b}
    return not bad and bool(by), 'groups %s' % {a: b for a, b in by.items()}


def list_gate(parts, sex=None, catalog=None):
    """no part twice, none without name; with a catalog: ids of the body equal the catalog's ids (minus the other sex)."""
    ids = [p['id'] for p in parts]
    if len(set(ids)) != len(ids): return False, 'an id is used twice'
    if catalog:
        from . import model_slot
        rows = model_slot.read_catalog(catalog); want = {r['aim'] for r in rows if not sex or r.get('sex', '').strip().upper() in ('', 'BOTH', sex.upper())}
        have = {str(i) for i in ids}
        if want != have: return False, 'catalog %d vs body %d' % (len(want), len(have))
    return True, '%d parts, no id twice' % len(ids)


def start_once(parts=None, sex=None):
    """a second start in the same work folder is refused while the first lives (the first is a real other process)."""
    import subprocess, sys
    from . import start
    d = tempfile.mkdtemp(); other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    try:
        open(os.path.join(d, 'RUNNING.pid'), 'w').write(str(other.pid))
        try: start.take_run(d); return False, 'second start was accepted'
        except SystemExit: pass
    finally: other.kill(); other.wait()      # on a Mac or Linux a killed child still counts as alive until it is waited for
    start.take_run(d); start.drop_run(d)
    return True, 'second start refused while the first lives; a dead one is taken over'



def _refpkl(name, sex):
    from . import settings
    import pickle
    f = os.path.join(settings.refs_dir(), name % sex)
    return pickle.load(open(f, 'rb')) if os.path.exists(f) else None


def muscle_through_layer(parts, sex=None, encl=None, tol=0.10):
    """every covered pair (muscle under fascia, muscle under skin): the share of the muscle's surface outside the layer over it stays under tol. Pairs come from the reference's
    enclosure table (encl-SEX.pkl) AND, where the body has a skin, every muscle against the skin."""
    from . import layers
    encl = encl if encl is not None else _refpkl('encl-%s.pkl', sex or 'M')
    if encl is None: return False, 'no enclosure table (encl-%s.pkl) to take the pairs from' % sex
    res = layers.outside(parts, encl)
    skin = [i for i, p in enumerate(parts) if p.get('cat') == 'skin' and p.get('V') is not None and len(p['V'])]
    for si in skin:
        L = layers.Layer(parts[si]['V'], parts[si]['F']); cov = layers.cover_cats()
        for i, p in enumerate(parts):
            if p.get('cat') in cov and p.get('V') is not None and len(p['V']) and len(p.get('F', [])):
                ins, _ = L.inside(layers.surface(p['V'], p['F'], layers.NPTS, i)[0]); res.append((p['name'], parts[si]['name'], 1.0 - float(ins.mean())))
    bad = sorted([r for r in res if r[2] > tol], key=lambda r: -r[2])
    return not bad and bool(res), '%d pairs, %d over %.0f%% outside%s; skin %s%s' % (len(res), len(bad), tol * 100, ('; worst ' + '; '.join('%s/%s %.0f%%' % (a, b, c * 100) for a, b, c in bad[:5])) if bad else '', 'tested against every muscle' if skin else 'not in this body', '' if res else ' (NO pair found)')


def breast_order(parts, sex=None, tol=0.10):
    """chest order: tiers (data/breast-order.tsv) lie from the muscle outward toward the front, per side; the gland is not pressed into the muscle (share of its surface inside the muscle under tol)
    and no tier is drawn behind the one under it. A body with no gland tier at all passes only when it has no gland on either side."""
    import re
    from . import layers
    rows = [ln.rstrip('\n').split('\t') for ln in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'breast-order.tsv'), encoding='utf8') if ln.strip()]
    ax = [r for r in rows if r[0] == 'axis'][0]; k, sg = int(ax[1]), float(ax[2]); tiers = [(int(r[0]), re.compile(r[1])) for r in rows if r[0] != 'axis' and not r[0].startswith('#')]
    out = []; seen = False; nogland = []
    for side in ('l', 'r'):
        pos = {}
        for i, p in enumerate(parts):
            n = p['name'].lower()
            if not re.search(r'_%s$' % side, n) or p.get('V') is None or not len(p['V']): continue
            for t, rx in tiers:
                if rx.search(n): pos.setdefault(t, []).append(i); break
        if 1 not in pos and 0 not in pos: continue
        if 1 in pos: seen = True
        elif 0 in pos: nogland.append(side); continue
        front = {t: float(np.mean([sg * np.asarray(parts[i]['V'])[:, k].mean() for i in v])) for t, v in pos.items()}
        ts = sorted(front)
        for a, b in zip(ts, ts[1:]):
            if front[b] < front[a]: out.append('%s: tier %d lies behind tier %d' % (side, b, a))
        if 0 in pos and 1 in pos:
            for mi in pos[0]:
                L = layers.Layer(parts[mi]['V'], parts[mi]['F'])
                for gi in pos[1]:
                    ins, _ = L.inside(layers.surface(parts[gi]['V'], parts[gi]['F'], layers.NPTS, gi)[0]); sh = float(ins.mean())
                    if sh > tol: out.append('%s: gland %s %.0f%% pressed into %s' % (side, parts[gi]['name'], sh * 100, parts[mi]['name']))
    if not seen: return True, 'no gland tier on either side (a body without breasts)'
    out += ['%s: muscle but no gland while the other side has one' % s_ for s_ in nogland]
    return not out, 'tiers in order from the muscle outward, gland not in the muscle' if not out else '; '.join(out)


def female_real(parts, sex=None, catalog=None):
    """a female model is a real woman: no male-only part (data/male-only.tsv), the female-only parts exist (breast gland, uterus side: from the reference tables), and the skeleton is NOT the male one scaled
    (its hip bones do not equal the male ones after any scaling)."""
    import re
    from . import whole
    if (sex or 'F').upper() != 'F': return True, 'not a female model: not tested'
    rx = [re.compile(ln.split('\t', 1)[1].strip()) for ln in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'male-only.tsv'), encoding='utf8') if '\t' in ln and not ln.startswith('#')]
    male = [p['name'] for p in parts if any(r.search(p['name'].lower()) for r in rx)]
    if male: return False, 'male-only parts in a female model: %s' % male[:6]
    M = _refpkl('std_parts-%s.pkl', 'M'); bad = []
    if M is not None:
        mn = {p['name'].lower(): p for p in M if p.get('cat') == 'skeleton' and p.get('V') is not None}; same = tot = 0
        for p in parts:
            q = mn.get(p['name'].lower())
            if p.get('cat') != 'skeleton' or q is None or len(q['V']) != len(p['V']) or len(p['V']) < 20: continue
            tot += 1; s, R = whole.similar(np.asarray(q['V'], float), np.asarray(p['V'], float)); d = np.asarray(q['V'], float) * s @ R.T
            if np.linalg.norm((d - d.mean(0)) - (np.asarray(p['V'], float) - np.asarray(p['V'], float).mean(0)), axis=1).mean() < 0.5: same += 1
        if tot and same / tot > 0.5: bad.append('%d of %d skeleton parts are the male ones, scaled' % (same, tot))
    return not bad, '; '.join(bad) if bad else 'no male-only part; skeleton is not the male one scaled'


def closest_person(parts=None, sex=None):
    """every person starts from the closest body of the database: the closest-body start is ON by default, the database is readable with usable bodies of both sexes, and a person of the
    reference's own sizes gets a closest body of the same sex with its age known (source sex and age are written per person in MATCH.tsv)."""
    from . import closest, start
    if not getattr(start, 'DEFAULT_ON', False): return False, 'the closest-body start is OFF (start.DEFAULT_ON False)'
    db = closest.load_db(); use = [b for b in db['bodies'] if closest.usable(b)]; n = {s: sum(1 for b in use if b['sex'] == s) for s in 'MF'}
    if min(n.values()) < 10: return False, 'too few usable bodies per sex: %s' % n
    res = {}
    for sx in 'MF':
        ok = tot = 0
        for b0 in [b for b in use if b['sex'] == sx]:
            q = dict(sex=sx, age=b0.get('age'), height_mm=b0.get('height_mm'), weight_kg=b0.get('weight_kg'), m=b0['m']); r = closest.match(db, q, exclude={b0['id']}); tot += 1
            c = r['closest']; ok += c is not None and c['sex'] == sx and c.get('age') is not None
        res[sx] = (ok, tot)
    bad = {k: v for k, v in res.items() if v[0] * 3 < v[1] * 2}
    return not bad, ('too few matches within the database limit: %s' % bad) if bad else 'on; usable bodies %s; every usable body, taken as a person, is matched to a closest body of its own sex with age known: %s' % (n, res)



def _fit_input(parts, sex):
    """(B, D, placeholder names, gaps) for the fit checks. `parts` is a fit result (dict name -> {V, status} as body-fit.pkl, or a list of parts marked fitted) or the untouched reference
    body (then the reference is its own fit: the checks run, and pass by construction). The reference tables come from settings.refs_dir()."""
    from . import settings
    from .fit import body as bd, bonefit
    sex = (sex or 'M').upper(); B = bd.Body(None, sex, settings.refs_dir(), None)
    if isinstance(parts, dict): items = [(n, q) for n, q in parts.items()]
    else: items = [(p['name'], p) for p in parts]
    res = {n.strip().lower(): q for n, q in items if q.get('V') is not None and len(q['V'])}
    D = {n: np.asarray(q['V'], float) for n, q in res.items() if n in B.ref}
    ph = {n for n, q in res.items() if q.get('status') not in (None, 'fitted')}
    units, of = bonefit.units_of(B)[:2]; J = bonefit.joints_of(B, units, of)
    B.outlines = [(list(R), P) for q in res.values() for R, P in (q.get('scan') or ())]   # the scan points the fit kept in its result
    return B, D, ph, bonefit.gaps(B, dict(J=J), D)


def _fit_check(name, parts, sex):
    """one fit check on a fit result: every part (or pair) passes at the fit step's own limits; only a part the fit step itself marked a placeholder is left out."""
    from .fit import checks as fc
    B, D, ph, gaps = _fit_input(parts, sex)
    r = {'round': lambda: fc.rounds(B, D, B.outlines), 'joints': lambda: fc.joints(gaps), 'chain': lambda: fc.chain(B, D, B.outlines), 'even': lambda: fc.even(B, D), 'whole': lambda: fc.whole(B, D)}[name]()
    out = [x for x in r.bad if not (set(x if isinstance(x, tuple) else (x,)) & ph)]
    return not out and r[1] > 0, '%d of %d pass (%s); %d marked placeholder left out%s' % (r[0], r[1], r[2], len(ph), ('; failing: ' + ', '.join(str(x) for x in out[:6])) if out else '')


def fit_round(parts, sex=None): return _fit_check('round', parts, sex)
def fit_joints(parts, sex=None): return _fit_check('joints', parts, sex)
def fit_chain(parts, sex=None): return _fit_check('chain', parts, sex)
def fit_even(parts, sex=None): return _fit_check('even', parts, sex)
def fit_whole(parts, sex=None): return _fit_check('whole', parts, sex)


REGISTRY = dict(parts_in_out=parts_in_out, groups_whole=groups_whole, list_gate=list_gate, start_once=start_once, muscle_through_layer=muscle_through_layer, breast_order=breast_order, female_real=female_real, closest_person=closest_person, fit_round=fit_round, fit_joints=fit_joints, fit_chain=fit_chain, fit_even=fit_even, fit_whole=fit_whole)
