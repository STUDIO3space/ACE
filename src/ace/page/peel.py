#!/usr/bin/env python3
"""Which muscles come off first when the page peels: the ones that lie open to the outside of this very body.

A muscle is an outer one when enough of its surface looks outward with no other muscle or bone in front of it.
Measured on the finished body with rays, so it holds for every body and needs no list of names. Fascia and sheaths
never count as cover: the page takes them off before."""
import json, os, re, sys
import numpy as np

COVER = re.compile(r'fascia|aponeuro|sheath|bursa|retinac|septum|tract', re.I)
REACH, OPEN, SAMPLES = 250.0, 0.15, 160     # mm looked outward, past the hollow of the belly; share of the surface that must be open; places tried per muscle


def layers(muscles, bones):
    """muscles: [(system, id, name, V, F)], bones: [(V, F)] in mm -> {'system:id': 6 or 5}, share per name"""
    import trimesh
    solid = [(V, F) for _, _, n, V, F in muscles if not COVER.search(n) and len(F)] + [(V, F) for V, F in bones if len(F)]
    off, vs, fs = 0, [], []
    for V, F in solid:
        vs.append(np.asarray(V, float)); fs.append(np.asarray(F) + off); off += len(V)
    scene = trimesh.Trimesh(np.vstack(vs), np.vstack(fs), process=False)
    rng = np.random.default_rng(1); O, D, who = [], [], []
    for k, (_, _, n, V, F) in enumerate(muscles):
        if COVER.search(n) or not len(F): continue
        t = np.asarray(V, float)[np.asarray(F)]; c = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); a = np.linalg.norm(c, axis=1)
        if a.sum() <= 0: continue
        if np.einsum('ij,ij->i', t.mean(1) - np.asarray(V).mean(0), c).sum() < 0: c = -c
        i = rng.choice(len(a), SAMPLES, p=a / a.sum()); d = c[i] / a[i][:, None]
        O.append(t[i].mean(1) + d * 0.8); D.append(d); who.append(np.full(SAMPLES, k))
    O, D, who = np.vstack(O), np.vstack(D), np.concatenate(who)
    loc, ray, _ = scene.ray.intersects_location(O, D, multiple_hits=False)
    shut = np.zeros(len(O), bool); shut[ray] = np.linalg.norm(loc - O[ray], axis=1) < REACH
    out, share = {}, {}
    for k, (s, i, n, _, _) in enumerate(muscles):
        m = who == k
        if m.any(): share[n] = float((~shut[m]).mean())
    side = lambda n: re.sub(r'_[LR]$', '', n); best = {}      # left and right come off together
    for n, v in share.items(): best[side(n)] = max(v, best.get(side(n), 0))
    for s, i, n, _, _ in muscles:
        if n in share: out['%s:%s' % (s, i)] = 6 if best[side(n)] >= OPEN else 5
    return out, share


def write(person_dir, rows, meshes):
    mm = [(x.get('system') or 'muscle', x['id'], x['name'], m[1], m[2]) for x, m in zip(rows['muscles'], meshes['muscles'])]
    out, share = layers(mm, [(m[1], m[2]) for m in meshes['parts']])
    with open(os.path.join(person_dir, 'peel.json'), 'w', encoding='utf8') as o:
        json.dump({'layers': out, 'rule': 'outer = at least %d%% of the surface open to the outside' % (OPEN * 100)}, o, separators=(',', ':'))
    return out, share
