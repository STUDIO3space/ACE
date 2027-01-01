#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""gate1.py BODY.pkl OUT [OTHER_PERSON_PAGE ...] --forbid sub-000,sub-037
The rules of gate.py for one person (every body part drawn once or left out with a reason; rows = glb nodes; unique ids;
no empty mesh; light copy not larger than fine), plus: no shape, picture, name or credit of another person in OUT."""
import argparse, collections, glob, hashlib, json, os, pickle, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glbio
F = ['parts', 'muscles', 'organs', 'vessels', 'nerves', 'joints']


def md5(b): return hashlib.md5(b).hexdigest()


def shapes(person):
    out = {}
    for f in F:
        p = os.path.join(person, f + '.glb')
        if os.path.exists(p):
            for n, (V, Fc) in glbio.read_glb(p)[1].items(): out[md5(np.round(V, 1).tobytes())] = n
    return out


def pics(person):
    return {md5(open(p, 'rb').read()): os.path.basename(p) for p in glob.glob(os.path.join(person, 'slices', '*'))}


ap = argparse.ArgumentParser(); ap.add_argument('body'); ap.add_argument('out'); ap.add_argument('other', nargs='*'); ap.add_argument('--forbid', default='')
a = ap.parse_args()
P = os.path.join(a.out, 'person'); par = os.path.dirname(os.path.abspath(a.out)); tag = os.path.basename(os.path.abspath(a.out))
body = pickle.load(open(a.body, 'rb'))
left = [l.split('\t') for l in open(os.path.join(par, 'LEFT-OUT-%s.tsv' % tag), encoding='utf8').read().splitlines()[1:]]
errs = []
rows = {f: json.load(open(os.path.join(P, f + '.json'), encoding='utf8')) for f in F}
drawn = collections.Counter(x['merge_from'] for f in F for x in rows[f])
want = set(body) - {k for k, _ in left}
if set(drawn) != want: errs.append('not drawn %d, extra %d' % (len(want - set(drawn)), len(set(drawn) - want)))
if any(c > 1 for c in drawn.values()): errs.append('a part drawn twice')
if len(drawn) + len(left) != len(body): errs.append('count: %d drawn + %d left != %d in' % (len(drawn), len(left), len(body)))
ok = ('skin surface', 'group or helper', 'object with no name', 'the body has no triangles', 'placeholder:')
if any(not w.startswith(ok) for _, w in left): errs.append('left out for another reason')
ids = collections.Counter(x['id'] for f in F for x in rows[f])
if any(c > 1 for c in ids.values()): errs.append('duplicate ids')
for f in F:
    g = glbio.read_glb(os.path.join(P, f + '.glb'))[1]; lg = glbio.read_glb(os.path.join(P, 'lod', f + '.glb'))[1]
    names = {'%s_%s' % (x['id'], x['name']) for x in rows[f]}
    if set(g) != names or set(lg) != names: errs.append('%s glb nodes != rows' % f)
    if any(len(V) < 3 or len(T) < 1 for V, T in g.values()): errs.append('%s empty mesh' % f)
    if any(len(lg[n][0]) > len(g[n][0]) or len(lg[n][1]) > len(g[n][1]) for n in lg if n in g): errs.append('%s light copy larger' % f)
sc = json.load(open(os.path.join(P, 'scans.json'), encoding='utf8'))
missing = [s['file'] for e in sc['scans'] for s in e['slices'] if not os.path.exists(os.path.join(P, s['file']))]
if missing: errs.append('%d scan pictures missing' % len(missing))
forbid = [s for s in a.forbid.split(',') if s]
for root, ds, fs in os.walk(a.out):
    for f in fs:
        if os.path.splitext(f)[1] in ('.json', '.tsv', '.js', '.html', '.txt', '.md', '.webmanifest'):
            s = open(os.path.join(root, f), encoding='utf8', errors='replace').read()
            for w in forbid:
                if w in s: errs.append('%s names %s' % (os.path.relpath(os.path.join(root, f), a.out), w))
mine_s, mine_p = shapes(P), pics(P)
for o in a.other:
    op = os.path.join(o, 'person') if os.path.isdir(os.path.join(o, 'person')) else o
    s, p = shapes(op), pics(op)
    hs, hp = set(mine_s) & set(s), set(mine_p) & set(p)
    blank = [h for h in hp if os.path.getsize(os.path.join(P, 'slices', mine_p[h])) < 1500]     # an all-black slice is the same in any body
    hp -= set(blank)
    print('against %s: %d shapes of %d, %d pictures of %d compared; same shapes %d, same pictures %d (plus %d all-black)' %
          (op, len(mine_s), len(s), len(mine_p), len(p), len(hs), len(hp), len(blank)))
    if hs: errs.append('%d shapes equal to %s, e.g. %s' % (len(hs), o, [mine_s[h] for h in list(hs)[:5]]))
    if hp: errs.append('%d pictures equal to %s' % (len(hp), o))
ph = [k for k, w in left if w.startswith('placeholder:')]
if ph: print('PLACEHOLDERS %d (listed in LEFT-OUT, marked, not drawn): %s' % (len(ph), ph[:5]))
print('GATE %s: body parts %d in = %d drawn + %d left out | entries %d | scan series %d, pictures %d' %
      (tag, len(body), len(drawn), len(left), sum(len(r) for r in rows.values()), len(sc['scans']), len(mine_p)))
for e in errs: print('  FAIL:', e)
print('GATE', 'FAILED' if errs else 'PASSED'); sys.exit(bool(errs))
