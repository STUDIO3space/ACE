# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""ONE program for every body (man or woman): the whole body first, groups that move as one, a save that counts parts.
No part name, sex or person is written here: groups come from data/groups.tsv, parts from the model given.

  parts            list of dicts {id, name, V, F, ...}   (the reference/model form: std_parts-SEX.pkl)
  whole_first      the closest whole model is aligned as ONE piece, every part kept
  remodel          where the scan shows a group, the group moves in ONE motion; nothing else changes
  save             counts: in = out, same ids, or it does not save
"""
import os, re, pickle
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
GROUPS = os.path.join(HERE, 'data', 'groups.tsv')
SIDE = re.compile(r'_(l|r|left|right)$')


class Bad(Exception):
    pass


def read_groups(path=None):
    rows = []
    for ln in open(path or GROUPS, encoding='utf8'):
        if ln.startswith('#') or not ln.strip(): continue
        c = ln.rstrip('\n').split('\t')
        if len(c) < 2: raise Bad('groups.tsv: need group<TAB>regex: %r' % ln)
        rows.append((c[0], re.compile(c[1])))
    return rows


def _norm(name):
    return re.sub(r'[()]', '', name.lower())


def side_of(name):
    m = SIDE.search(_norm(name)); return m.group(1)[0] if m else ''


def assign(parts, rows=None):
    """{group:side: [index, ...]}; a part is in at most one group."""
    rows = rows or read_groups(); out = {}
    for i, p in enumerate(parts):
        n = _norm(p['name'])
        for g, rx in rows:
            if rx.search(n):
                out.setdefault(g + ':' + side_of(p['name']), []).append(i); break
    return out


def similar(A, B):
    ma, mb = A.mean(0), B.mean(0); a, b = A - ma, B - mb
    U, D, Vt = np.linalg.svd(b.T @ a / len(A)); S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0: S[2, 2] = -1
    return float((D * np.diag(S)).sum() / max((a ** 2).sum(1).mean(), 1e-12)), U @ S @ Vt


def fit(src, dst, n=25, smin=0.8, smax=1.25):
    """one motion (scale s, turn R, shift t: x -> s R x + t) from the model points src onto the scan points dst; trimmed nearest-point rounds."""
    src = np.asarray(src, float); dst = np.asarray(dst, float)
    if len(src) < 4 or len(dst) < 4: raise Bad('too few points to fit a motion')
    tree = cKDTree(dst); s, R = 1.0, np.eye(3); t = dst.mean(0) - src.mean(0)
    for _ in range(n):
        Q = s * src @ R.T + t; d, i = tree.query(Q); k = d <= np.quantile(d, .9)
        s2, R2 = similar(src[k], dst[i[k]]); s2 = min(max(s2, smin), smax)
        t = dst[i[k]].mean(0) - s2 * (R2 @ src[k].mean(0)); s, R = s2, R2
    d, _ = tree.query(s * src @ R.T + t)
    return dict(s=s, R=R, t=t, median=float(np.median(d)))


def apply(m, V):
    return (m['s'] * np.asarray(V, float) @ m['R'].T + m['t']).astype(np.float32)


def _check_evidence(parts, evidence):
    names = {p['name'] for p in parts}
    for k in evidence:
        if k not in names: raise Bad('evidence for %r: not a part of the model (a scan outline is never a part)' % k)


def whole_first(parts, evidence=None):
    """The closest whole model aligned as ONE piece. evidence: {part name: scan points}; none = the model stays, whole.
    Returns (new parts, motion). Part count in = out."""
    evidence = evidence or {}; _check_evidence(parts, evidence)
    if not evidence: return [dict(p) for p in parts], None
    byname = {p['name']: p for p in parts}
    m = fit(np.vstack([byname[k]['V'] for k in evidence]), np.vstack([np.asarray(v) for v in evidence.values()]))
    out = [dict(p, V=apply(m, p['V'])) if p.get('V') is not None else dict(p) for p in parts]
    count_gate(len(parts), out, parts)
    return out, m


def remodel(parts, evidence, rows=None):
    """Where the scan shows a group (evidence for any member), the whole group moves in ONE motion, the same for every member. Groups without evidence stay."""
    _check_evidence(parts, evidence)
    groups = assign(parts, rows); byname = {p['name']: i for i, p in enumerate(parts)}
    out = [dict(p) for p in parts]; log = []
    for gk, idx in groups.items():
        names = [parts[i]['name'] for i in idx if parts[i]['name'] in evidence]
        if not names: continue
        m = fit(np.vstack([parts[byname[k]]['V'] for k in names]), np.vstack([np.asarray(evidence[k]) for k in names]))
        for i in idx:
            if parts[i].get('V') is not None: out[i]['V'] = apply(m, parts[i]['V'])
        log.append((gk, len(idx), len(names), m['median']))
    count_gate(len(parts), out, parts)
    return out, log


def count_gate(n_in, out, parts_in=None):
    if len(out) != n_in: raise Bad('parts in %d, out %d: not saved' % (n_in, len(out)))
    if parts_in is not None and [p.get('id') for p in parts_in] != [p.get('id') for p in out]: raise Bad('part ids changed between in and out: not saved')
    for p in out:
        if p.get('V') is not None and not np.isfinite(np.asarray(p['V'])).all(): raise Bad('part %s has no finite points' % p.get('name'))
    return True


def save(parts, path, parts_in):
    """parts counted: in = out, same ids, or no file is written."""
    count_gate(len(parts_in), parts, parts_in)
    pickle.dump(parts, open(path + '.tmp', 'wb'), protocol=4); os.replace(path + '.tmp', path)
    return len(parts)


def inside_out(parts, encl):
    """check order from inside out: indexes sorted by how many layers enclose the part (encl: name -> [(outer name, share)])."""
    def depth(n, seen=()):
        outs = [o for o, _ in encl.get(n, []) if o not in seen]
        return 0 if not outs else 1 + max(depth(o, seen + (n,)) for o in outs)
    return sorted(range(len(parts)), key=lambda i: -depth(parts[i]['name']))
