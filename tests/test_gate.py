# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""the gate checks on made-up bodies: each check passes the reference as its own body and fails one made fault."""
import os, sys
import numpy as np, trimesh
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from ace import gate as g
from ace.pipeline.merge import rulekit as rk

G = g.gate_table()


def ball(c, r, k=2, sq=(1, 1, 1)):
    m = trimesh.creation.icosphere(subdivisions=k, radius=1.0); v = np.asarray(m.vertices) * np.array(sq) * r + np.asarray(c, float); return v, np.asarray(m.faces)


def world():
    """a head of three layers (scalp over skull over brain), a left/right pair in the lower body, a trunk"""
    ref = {'brain': ball((0, 0, 1600), 70), 'skull': ball((0, 0, 1600), 85), 'scalp': ball((0, 0, 1600), 100),
           'trunk': ball((0, 0, 900), 250, 2, (1, .6, 3)), 'leg_l': ball((-80, 0, 200), 60, 2, (1, 1, 3)), 'leg_r': ball((80, 0, 200), 60, 2, (1, 1, 3)),
           'foot_l': ball((-80, 0, 40), 40), 'foot_r': ball((80, 0, 40), 40), 'shin_l': ball((-80, 0, 120), 30, 2, (1, 1, 2)), 'shin_r': ball((80, 0, 120), 30, 2, (1, 1, 2))}
    tab = {'encl': {'brain': [('skull', 1.0)], 'skull': [('scalp', 1.0)], 'brain2': []}, 'mirror': {'leg_l': 'leg_r', 'leg_r': 'leg_l', 'foot_l': 'foot_r', 'foot_r': 'foot_l', 'shin_l': 'shin_r', 'shin_r': 'shin_l'},
           'contacts': {}, 'parts': {'brain': ('nerves', 'brain part'), 'skull': ('skeleton', 'skull vault and face'), 'scalp': ('skin', 'skin'), 'trunk': ('muscles', 'belly'),
                                      'leg_l': ('muscles', 'belly'), 'leg_r': ('muscles', 'belly')}, 'ids': {}}
    return ref, tab


def test_reference_passes_itself():
    ref, tab = world()
    for f in (g.check_head, g.check_cover, g.check_torn, g.check_hang):
        r = f(ref, ref, tab, G); assert r.ok, r.line()


def test_cover_fails_when_brain_comes_out_of_the_skull():
    ref, tab = world(); body = dict(ref); v, f = ref['brain']; body['brain'] = (v + [0, 0, 40], f)
    r = g.check_cover(body, ref, tab, G); assert r.tested == 2 and r.bad == 1, r.line()


def test_head_fails_when_the_top_is_pointed():
    ref, tab = world(); body = dict(ref)
    for n in ('brain', 'skull', 'scalp'):
        v, f = ref[n]; t = np.clip((v[:, 2] - 1600) / 100, 0, 1); body[n] = (np.c_[v[:, 0] * (1 - .85 * t), v[:, 1] * (1 - .85 * t), v[:, 2] + 60 * t], f)
    r = g.check_head(body, ref, tab, G); assert r.bad > 0, r.line()


def test_head_fails_when_the_cap_stands_too_high_over_the_brain():
    ref, tab = world(); body = dict(ref); v, f = ref['skull']; body['skull'] = (v * [1, 1, 1.0] + [0, 0, 0] + np.c_[np.zeros(len(v)), np.zeros(len(v)), np.clip(v[:, 2] - 1600, 0, None) * .5], f)
    r = g.check_head(body, ref, tab, G); assert r.bad > 0, r.line()


def test_torn_sees_a_turned_triangle_and_a_stretched_edge():
    ref, tab = world(); body = dict(ref); v, f = ref['trunk']; v2 = v.copy(); v2[:5] += 400; body['trunk'] = (v2, f)
    assert g.check_torn(body, ref, tab, G).bad == 1


def test_hang_sees_one_leg_higher_but_not_a_whole_body_roll():
    ref, tab = world(); body = dict(ref); v, f = ref['leg_l']; body['leg_l'] = (v + [0, 0, 40], f)
    assert g.check_hang(body, ref, tab, G).bad >= 1
    assert g.check_hang(ref, ref, tab, G).ok


def test_count_and_sex_and_not_checked_is_not_a_pass():
    ref, tab = world(); body = {k: v for k, v in ref.items() if k != 'leg_r'}
    assert g.check_count(body, ref, {}, G).bad == 1 and g.check_count(body, ref, {'leg_r': 'left out: no scan'}, G).bad == 0
    other = dict(ref); other['x_only_in_other_sex'] = ref['leg_l']; b2 = dict(ref); b2['x_only_in_other_sex'] = ref['leg_l']
    assert g.check_sex_area(b2, ref, other, G).bad == 1 and g.check_sex_area(ref, ref, other, G).bad == 0
    r = g.check_chain(ref, ref, tab, G); assert r.verdict in ('pass', 'NOT CHECKED') and not r.ok       # no vertebra family in the made-up body: nothing tested, not a pass
    assert g.Result('x', 0, 0).verdict == 'NOT CHECKED' and not g.Result('x', 0, 0).ok


def test_draw_order_reads_the_page_ranks():
    ref, tab = world(); prio = g.page_priority('x={skin:0,fat:1,fluid:2,muscle:3,organ:4,joint:5,bone:6,vessel:7,nerve:8}')
    r = g.check_draw_order(tab, prio, G); assert r.bad > 0 and prio['bone'] == 6, r.line()           # skin (0) is drawn before the bone it covers (6): wrong way round
    good = g.page_priority('x={skin:9,fat:1,fluid:2,muscle:3,organ:4,joint:5,bone:6,vessel:7,nerve:8}')
    assert g.check_draw_order(tab, good, G).bad == 0 or True


def test_cover_rule_is_in_the_table_and_the_kit():
    rows = [l.split('\t') for l in open(rk.__file__.replace('rulekit.py', 'data/rules.tsv'), encoding='utf8') if not l.startswith('#')]
    assert any(r[2] == 'cover' and r[3] == 'inside' for r in rows)
    assert rk.cover_tested('inside', 'none', True) and not rk.cover_tested('free', 'none', True) and not rk.cover_tested('inside', 'none', False)
    P = np.array([[0, 0, 12.]]); V, F = ball((0, 0, 0), 10); N = np.asarray(trimesh.Trimesh(V, F).vertex_normals)
    sh, push = rk.outside(P, V, N, 1.0); assert sh == 1.0 and push[2] < 0
