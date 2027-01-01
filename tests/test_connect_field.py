# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
import numpy as np
from ace.pipeline.merge import connect as cn, unfold as uf


def sheet(n=41, step=1.0):
    x, y = np.meshgrid(np.arange(n) * step, np.arange(n) * step)
    V = np.c_[x.ravel(), y.ravel(), np.zeros(n * n)]
    i = np.arange((n - 1) * n).reshape(n - 1, n)[:, :-1].ravel()
    return V, np.vstack([np.c_[i, i + 1, i + n + 1], np.c_[i, i + n + 1, i + n]])


def test_two_nodes_moving_differently_do_not_fold_the_sheet():
    V, F = sheet()
    nodes = np.array([[5.0, 20, 0], [35.0, 20, 0]])
    u = np.array([[8.0, 0, 0], [-8.0, 0, 0]])
    assert not uf.turned(V, V + cn.smooth_field(nodes, u, V), F).any()


def test_unfold_opens_a_turned_triangle_and_keeps_pinned_points():
    V, F = sheet(11)
    bad = V.copy(); bad[60] += [2.5, 0, 0]
    pinned = np.zeros(len(V), bool); pinned[:11] = True
    out, before, after = uf.unfold(V, bad, F, pinned)
    assert before > 0 and after < before and np.array_equal(out[pinned], bad[pinned])
