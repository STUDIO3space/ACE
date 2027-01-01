# (c) 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""norms.py: a shape of the reference that leaves the published average is brought back to it. Most scans cannot show such a shape (a face is often cut out of a shared scan), so the average is the best known size.
Every row of norms.tsv is one measure: how far the named parts stand out in front of the parts they sit on. All parts there move together, so nothing comes loose. A second time changes nothing."""
import os, re
import numpy as np
TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'norms.tsv')


def rows(sex):
    for ln in open(TABLE, encoding='utf8'):
        if ln.startswith('#') or not ln.strip(): continue
        c = ln.rstrip('\n').split('\t')
        if c[0] in (sex, '*'): yield dict(what=c[1], out=c[2], base=c[3], mean=float(c[4]), sd=float(c[5]), source=c[6])


def up(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def apply(std, sex, say=print):
    """std: the list of parts (LPS mm, front = smaller y). Returns how many measures were changed"""
    n = 0
    for r in rows(sex):
        pick = lambda rx: [np.asarray(q['V'], float) for q in std if q['V'] is not None and len(q['V']) and re.search(rx, q['name'].lower())]
        A, B = pick(r['out']), pick(r['base'])
        if not A or not B: continue
        A, B = np.vstack(A), np.vstack(B); y0 = B[:, 1].min(); now = y0 - A[:, 1].min()
        if now <= r['mean'] + r['sd']: say('%s: %.0f mm, average %.0f: fits' % (r['what'], now, r['mean'])); continue
        f = r['mean'] / now; lo, hi = A.min(0), A.max(0); mid = (lo[0] + hi[0]) / 2; half = (hi[0] - lo[0]) / 2
        for q in std:
            if q['V'] is None or not len(q['V']): continue
            V = np.array(q['V'], float); w = up((half + 20 - abs(V[:, 0] - mid)) / 15) * up((V[:, 2] - lo[2] + 6) / 7) * up((hi[2] + 60 - V[:, 2]) / 20); d = np.minimum(V[:, 1] - y0, 0) * w
            if d.any(): V[:, 1] += d * (f - 1); q['V'] = V.astype(np.asarray(q['V']).dtype)
        n += 1; say('%s: %.0f mm, average %.0f: brought to the average (%s)' % (r['what'], now, r['mean'], r['source']))
    return n
