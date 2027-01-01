# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""Covering layers (fascia, aponeurosis, skin) and what lies under them. Names come from data/layers.tsv, covered categories from data/layers-cover.tsv.
  pairs(parts)   -> [(inner index, layer index, inside share)]  parts mostly under a layer (inside share >= ENCL)
  outside(parts) -> [(inner name, layer name, share outside)]   for those pairs: the share of the inner part's surface points that lie outside the layer
Inside/outside is by the nearest layer point and its surface normal (works for open sheets); layer normals are made to point away from the layer's own centre."""
import os, re
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ENCL, NPTS = 0.5, 400


def _rows(path):
    return [ln.rstrip('\n').split('\t') for ln in open(path, encoding='utf8') if ln.strip() and not ln.startswith('#')]


def layer_rx():
    return [re.compile(r[1]) for r in _rows(os.path.join(HERE, 'data', 'layers.tsv'))]


def cover_cats():
    return {r[0] for r in _rows(os.path.join(HERE, 'data', 'layers-cover.tsv'))}


def surface(V, F, n, seed=0):
    V = np.asarray(V, float); F = np.asarray(F, int); t = V[F]; c = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); a = np.linalg.norm(c, axis=1)
    if a.sum() <= 0: return V[:n], np.zeros((min(n, len(V)), 3))
    r = np.random.default_rng(seed); k = r.choice(len(F), n, p=a / a.sum()); u, v = r.random((2, n, 1)); o = u + v > 1; u, v = np.where(o, 1 - u, u), np.where(o, 1 - v, v)
    tk = t[k]; P = tk[:, 0] + u * (tk[:, 1] - tk[:, 0]) + v * (tk[:, 2] - tk[:, 0])
    return P, c[k] / np.maximum(a[k, None], 1e-12)


class Layer:
    def __init__(self, V, F):
        n = int(np.clip(len(F) * 4, 2000, 40000)); self.P, N = surface(V, F, n, 1); c = np.asarray(V, float).mean(0)
        # a closed layer's normals may point either way: make them point away from the centre for most points; an open sheet keeps its orientation by the same vote
        self.N = N if ((self.P - c) * N).sum() >= 0 else -N; self.tree = cKDTree(self.P)

    def inside(self, X):
        d, i = self.tree.query(X); return ((X - self.P[i]) * self.N[i]).sum(1) < 0, d


def encl_path(sex):
    from . import settings
    return os.path.join(settings.refs_dir(), 'encl-%s.pkl' % sex)


def pairs(parts, encl):
    """(inner index, layer index) for every pair the reference says is covered (encl: inner name -> [(outer name, share)]), outer a covering layer, inner of a covered category."""
    rx = layer_rx(); cov = cover_cats(); by = {p['name'].strip().lower(): i for i, p in enumerate(parts)}; out = []
    for inner, lst in encl.items():
        i = by.get(inner)
        if i is None or parts[i].get('cat') not in cov: continue
        for o, _ in lst:
            j = by.get(o)
            if j is not None and (any(r.search(o) for r in rx) or parts[j].get('cat') == 'skin'): out.append((i, j))
    return out


def outside(parts, encl):
    """-> [(inner name, layer name, share of the inner part's surface outside the layer)] for every covered pair"""
    pr = pairs(parts, encl); res = []; lay = {}
    for i, j in pr:
        p, q = parts[i], parts[j]
        if p.get('V') is None or q.get('V') is None or not len(p['V']) or not len(q['V']): continue
        if j not in lay: lay[j] = Layer(q['V'], q['F'])
        P = surface(p['V'], p['F'], NPTS, i)[0]; ins, _ = lay[j].inside(P); res.append((p['name'], q['name'], 1.0 - float(ins.mean())))
    return res
