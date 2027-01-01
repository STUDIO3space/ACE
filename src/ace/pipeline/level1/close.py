# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""close.py - hold neighbours together at their joints: SHIFT only (turn and size stay as locked). Least squares: close every joint gap, pull lam back to the own-points place."""
import numpy as np
from .stick import _apply


def close_joints(T, links, refM, units, lam=0.3):
    ks = [k for k in T if k in units]; ix = {k: i for i, k in enumerate(ks)}; A = []; b = []
    for a, c in links:
        J = refM.get('J:%s|%s' % (a, c))
        if J is None or a not in ix or c not in ix: continue
        r = np.zeros(len(ks)); r[ix[a]] = 1; r[ix[c]] = -1; A.append(r); b.append(_apply(T[c], J) - _apply(T[a], J))
    if not A: return T
    A = np.vstack(A + [np.sqrt(lam) * np.eye(len(ks))]); b = np.vstack(b + [np.zeros((len(ks), 3))])
    d = np.linalg.lstsq(A, b, rcond=None)[0]; out = dict(T)
    for k, i in ix.items(): s, R, t = T[k]; out[k] = (s, R, t + d[i])
    return out
