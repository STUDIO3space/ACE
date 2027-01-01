"""body.py: what the fit step reads: the untouched reference tables, the rules table of the merge and the traced surface points of one person. No part names."""
import os, pickle, sqlite3, numpy as np
from scipy import ndimage
from ..merge import rulekit as rk
from . import geom

RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'merge', 'data', 'rules.tsv')
NEEDS = ('std_parts-%s.pkl', 'parts-%s.tsv', 'contacts-%s.pkl', 'encl-%s.pkl')


class Refused(Exception):
    pass


def no_blobs(P, cell=8.0):
    """loose pieces of a tracing, far smaller than its largest one, are not the part"""
    c = ((P - P.min(0)) / cell).astype(int); g = np.zeros(c.max(0) + 1, bool); g[tuple(c.T)] = True
    lab, k = ndimage.label(g, np.ones((3, 3, 3))); l = lab[tuple(c.T)]; z = np.bincount(l)
    return P[(z > .15 * z.max())[l]] if k > 1 else P


class Body:
    def __init__(s, person, sex, refs, points):
        s.person, s.db = person, points
        s.person, s.db = person, points
        s.person, s.db = person, points
        missing = [os.path.join(refs, t % sex) for t in NEEDS if not os.path.exists(os.path.join(refs, t % sex))] + ([] if points is None or os.path.exists(points) else [points])
        if missing: raise Refused('input missing: ' + ', '.join(missing))
        raw = pickle.load(open(os.path.join(refs, 'std_parts-%s.pkl' % sex), 'rb'))
        if isinstance(raw, dict) or any('fitted' in q or 'status' in q for q in raw): raise Refused('the reference given is a fitted body; only the untouched reference body can be fitted')
        s.ref = {q['name'].strip().lower(): (np.asarray(q['V'], float), np.asarray(q['F'], int)) for q in raw if q['V'] is not None and len(q['V']) and len(q['F'])}
        ref = s.ref; s.cat = {q['name'].strip().lower(): q['cat'] for q in raw}
        s.PS = {c[1]: (c[3], c[4]) for c in (l.rstrip('\n').split('\t') for l in open(os.path.join(refs, 'parts-%s.tsv' % sex), encoding='utf8'))}
        rows = []
        for ln in open(RULES, encoding='utf8'):
            if ln.startswith('#') or not ln.strip(): continue
            rows.append((ln.rstrip('\n').split('\t') + [''] * 6)[:6])

        def rule(n, key, default=None):
            sy, fa = s.PS[n]; v = default
            for lvl, sc in (('all', '*'), ('system', sy), ('family', fa), ('component', n)):
                for c in rows:
                    if c[0] == lvl and c[1] == sc and c[2] == key: v = c[3]
            return v
        s.rule = rule
        s.hc = {n: rule(n, 'bend') == 'none' for n in ref}
        mp = os.path.join(refs, 'mirror-%s.pkl' % sex); s.mirror = pickle.load(open(mp, 'rb')) if os.path.exists(mp) else {}
        s.contacts = pickle.load(open(os.path.join(refs, 'contacts-%s.pkl' % sex), 'rb'))
        encl = pickle.load(open(os.path.join(refs, 'encl-%s.pkl' % sex), 'rb'))
        s.friends, s.inner = geom.neighbours(ref, s.contacts, encl)
        order = geom.order_of(rule, s.inner)
        s.lieson = geom.lies_on(ref, s.friends, s.inner, s.hc, order)
        s.T = geom.lies_table(ref, s.lieson)
        s.outlines = []; db = sqlite3.connect('file:%s?mode=ro' % points, uri=True) if points is not None else None   # points None: the reference alone (a result is checked, nothing is fitted)
        # ONE LIST FOR EVERY STEP: the same links table as the merge says which reference parts an outline belongs to; an outline it flags is left out
        from ..merge import l2
        from . import cuts
        open_cuts = cuts.read(db, person); s.cuts = []      # beside s.outlines: the open cuts of each outline
        got = {aim: dict(name=nm, refs=[r.strip().lower() for r in (names or '').split(',') if r.strip()]) for aim, nm, names in (db.execute('select aim, name, refs from part where person=?', (person,)).fetchall() if db else [])}
        flagged = l2.link(got, ref, s.cat, l2.read_links(os.path.join(os.path.dirname(RULES), 'links.tsv')), print)
        s.unlinked = sorted(q['name'] for q in got.values() if q['name'] not in flagged and (not q['refs'] or any(r not in ref for r in q['refs'])))
        taken = set()      # the finest outline of a part wins; a coarse group that covers parts already outlined finer stands back
        for aim, q in sorted(got.items(), key=lambda kv: (len(kv[1]['refs']), str(kv[0]))):
            R = q['refs']
            if not R or any(r not in ref for r in R) or set(R) & taken: continue
            P = np.array(db.execute("select x,y,z from point where person=? and aim=? and kind='surface'", (person, aim)).fetchall(), float)
            if len(P) < 60: continue
            taken |= set(R); P = no_blobs(P); s.outlines.append((R, P[geom.sample(P, 2.0, 6000)])); s.cuts.append(open_cuts.get(aim, []))
        if points is not None and not any(all(s.hc[r] for r in R) for R, P in s.outlines): raise Refused('no traced bone for %s: nothing to fit the body to' % person)

    def check(s, D):
        return geom.check(s.ref, s.T, D)
