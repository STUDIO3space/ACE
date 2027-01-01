# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""the picture sheet of the run (matplotlib; the run goes on without it): the placed reference parts, by kind, over the traced surface points.
python -m ace.pipeline.trace.sheet ba|l1 BODYDIR POINTS.db OUT.png
  l1  both people, front and side, the reference parts at level 1 (grey, by kind) over the traced surface points (dark dots)
  ba  both people, BEFORE (overall fit) beside AFTER (cut matching), front and side; traced points in one strong colour behind opaque reference parts"""
import sys, os, pickle, sqlite3, numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
COL = dict(bone=(0.93, 0.90, 0.80), muscle=(0.75, 0.25, 0.22), organ=(0.35, 0.55, 0.80), vessel=(0.15, 0.30, 0.85), disc=(0.95, 0.75, 0.30), nerve=(0.86, 0.72, 0.29))
ORD = {'bone': 0, 'muscle': 1, 'organ': 2, 'vessel': 3, 'disc': 4, 'nerve': 5}
def load(run, pid, way):
    d = pickle.load(open(os.path.join(run, pid, 'placed.pkl'), 'rb')); M = d['M']; s = np.linalg.norm(M[:3, :3], axis=0).mean(); R = M[:3, :3] / s
    key = {'S': 'placedS', 'W': 'placedW', 'WP': 'placedWP'}[way]; items = []
    for a, pieces in d[key].items():
        for V, F in pieces: items.append((d['kinds'][a], (V - M[:3, 3]) / s @ R, F))      # back to the reference's own orientation, for the views
    return items
def views(ax, items, view, title):
    # reference frame: x = left(+) / right(-), y = back(+) / front(-), z up
    pr = {'front': (lambda P: (-P[:, 0], P[:, 2]), 1), 'back': (lambda P: (P[:, 0], P[:, 2]), -1), 'left': (lambda P: (P[:, 1], P[:, 2]), 1), 'right': (lambda P: (-P[:, 1], P[:, 2]), -1)}[view]
    f, sg = pr; polys, cols, dep = [], [], []
    for k, V, F in sorted(items, key=lambda t: ORD.get(t[0], 9)):
        if len(F) > 6000: F = F[::len(F) // 6000 + 1]
        T = V[F]; xy = np.stack(f(T.reshape(-1, 3)), 1).reshape(len(F), 3, 2)
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9
        axis = {'front': 1, 'back': 1, 'left': 0, 'right': 0}[view]; z = T.mean(1)[:, axis] * (1 if view in ('front', 'right') else -1)
        shade = 0.55 + 0.45 * np.clip(np.abs(n[:, axis]), 0, 1); base = np.array(COL.get(k, (0.6, 0.6, 0.6)))
        polys += list(xy); cols += [tuple(np.clip(base * s, 0, 1)) for s in shade]; dep += list(z)
    o = np.argsort(dep)[::-1]   # far first, near last
    ax.add_collection(PolyCollection([polys[i] for i in o], facecolors=[cols[i] for i in o], edgecolors='none')); ax.autoscale(); ax.set_aspect('equal'); ax.axis('off'); ax.set_title(title, fontsize=8)
def items_of(path, key, M):
    d = pickle.load(open(path, 'rb')); s = np.linalg.norm(M[:3, :3], axis=0).mean(); R = M[:3, :3] / s; out = []
    for a, pieces in d[key].items():
        for V, F in pieces: out.append((d['kinds'].get(a, 'bone'), (V - M[:3, 3]) / s @ R, F))
    return out
def sheet_l1(body, dbp, out):
    """one sheet, level 1"""
    people = sorted(d for d in os.listdir(body) if os.path.exists(os.path.join(body, d, 'placed.pkl')))
    db = sqlite3.connect('file:%s?mode=ro' % dbp, uri=True)
    fig, axs = plt.subplots(len(people), 2, figsize=(10, 7 * len(people)), squeeze=False)
    for r, p in enumerate(people):
        d = pickle.load(open(os.path.join(body, p, 'placed.pkl'), 'rb')); M = d['M']; s = np.linalg.norm(M[:3, :3], axis=0).mean(); R = M[:3, :3] / s
        items = load(body, p, 'S')
        P = np.array(db.execute("SELECT x,y,z FROM point WHERE person=? AND kind='surface' AND rowid%37=0", (p,)).fetchall(), float)
        P = (P - M[:3, 3]) / s @ R if len(P) else P
        for c, v in enumerate(['front', 'left']):
            views(axs[r, c], items, v, '%s %s, level 1 over traced points' % (p, v))
            if len(P):
                xy = (np.column_stack([-P[:, 0], P[:, 2]]) if v == 'front' else np.column_stack([P[:, 1], P[:, 2]]))
                axs[r, c].scatter(xy[:, 0], xy[:, 1], s=0.15, c='#101010', alpha=0.5, linewidths=0)
    plt.tight_layout(); plt.savefig(out, dpi=70); print('saved', out)


def sheet_ba(body, dbp, out):
    """one sheet, before and after the cut matching"""
    people = sorted(d for d in os.listdir(body) if os.path.exists(os.path.join(body, d, 'placed-cut.pkl')))
    db = sqlite3.connect('file:%s?mode=ro' % dbp, uri=True)
    fig, axs = plt.subplots(len(people), 4, figsize=(14, 9.8 * len(people) / 2 * 1.0), squeeze=False, dpi=100)
    fig.set_size_inches(14, 19.6)
    for r, p in enumerate(people):
        M = pickle.load(open(os.path.join(body, p, 'placed.pkl'), 'rb'))['M']; s = np.linalg.norm(M[:3, :3], axis=0).mean(); R = M[:3, :3] / s
        P = np.array(db.execute("SELECT x,y,z FROM point WHERE person=? AND kind='surface' AND rowid%23=0", (p,)).fetchall(), float); P = (P - M[:3, 3]) / s @ R
        sets = [('BEFORE overall fit', items_of(os.path.join(body, p, 'placed.pkl'), 'placedS', M)), ('AFTER cut matching', items_of(os.path.join(body, p, 'placed-cut.pkl'), 'placedS', M))]
        for k, (title, items) in enumerate(sets):
            for c, v in enumerate(['front', 'left']):
                ax = axs[r, 2 * k + c]
                xy = np.column_stack([-P[:, 0], P[:, 2]]) if v == 'front' else np.column_stack([P[:, 1], P[:, 2]])
                ax.scatter(xy[:, 0], xy[:, 1], s=0.5, c='#e6007e', linewidths=0, zorder=0)
                views(ax, items, v, '%s\n%s %s' % (p, title, v))
    plt.tight_layout(); plt.savefig(out, dpi=100); print('saved', out)


if __name__ == '__main__':
    {'l1': sheet_l1, 'ba': sheet_ba}[sys.argv[1]](*sys.argv[2:5])
