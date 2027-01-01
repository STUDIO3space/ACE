# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
import numpy as np
import pytest
pytest.importorskip('pyamg')
from ace.pipeline.fit import bonefit as bf, carry, geom, warp, body as bd, step


def tube(n=24, m=40, r=6.0, length=200.0):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False); z = np.linspace(0, length, m)
    V = np.array([[r * np.cos(t), 0.6 * r * np.sin(t), h] for h in z for t in a])
    F = []
    for i in range(m - 1):
        for j in range(n):
            a0, a1, b0, b1 = i * n + j, i * n + (j + 1) % n, (i + 1) * n + j, (i + 1) * n + (j + 1) % n
            F += [(a0, a1, b1), (a0, b1, b0)]
    return V, np.array(F)


def test_a_bone_moves_whole_onto_its_points_from_a_tilted_start():
    V, F = tube()

    class B:
        ref = {'x': (V, F)}
    u = bf.Unit(B, ['x']); R = bf.rot(np.array([1.0, 0, 0]), 35); want = (V * 1.05) @ R.T + [10, -20, 5]
    P = geom.surface(want, F, 4000, 7)[0]
    bf.search(u, P, np.eye(3), 1.0)
    from scipy.spatial import cKDTree
    assert np.median(cKDTree(P).query(u.go(V))[0]) < 6.0


def test_the_field_reproduces_one_straight_move_and_bends_nothing():
    V, F = tube(); f = warp.Field(V.min(0), V.max(0), h=12.0, smooth=0.3)
    U = V @ np.array([[0.05, 0, 0], [0, 0.0, 0], [0, 0.02, 0]]).T + [1, 2, 3]
    f.fit(V, U, np.ones(len(V)))
    assert np.abs(f.at(V) - V - U).max() < 0.5


def test_a_thin_part_follows_its_line_and_keeps_its_cross_section():
    V, F = tube(r=3.0)
    move = lambda X: X + np.c_[(np.asarray(X)[:, 2] / 40.0) ** 2, np.zeros(len(X)), np.zeros(len(X))]
    W = carry.along_line(V, move)
    lies, turned, rough = geom.check({'x': (V, F)}, {}, {'x': W})
    assert turned['x'] == 0 and rough['x'] < 1.3
    assert abs(np.linalg.norm(W[0] - W[12]) - np.linalg.norm(V[0] - V[12])) < 0.3


def test_a_part_that_does_not_pass_stays_a_marked_placeholder():
    V, F = tube()

    class B:
        ref = {'x': (V, F)}; lieson = {}

        def check(s, D):
            return geom.check(s.ref, {}, D)
    D = {'x': V + np.random.default_rng(1).normal(0, 3, V.shape)}; before = D['x'].copy()
    assert step.gate(B(), D, {})['x'] == 'placeholder'
    assert np.abs(D['x'] - before).max() == 0       # it stays where the body motion put it: never moved away from its neighbours


def test_a_fitted_body_is_refused(tmp_path):
    import pickle
    for t in bd.NEEDS:
        (tmp_path / (t % 'M')).write_bytes(pickle.dumps([dict(name='x', V=[[0, 0, 0]], F=[[0, 0, 0]], fitted=True)]))
    (tmp_path / 'points.db').write_bytes(b'')
    with pytest.raises(bd.Refused):
        bd.Body('p', 'M', str(tmp_path), str(tmp_path / 'points.db'))
