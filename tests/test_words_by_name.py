"""A part's words and color come from its own name. They were once joined by a running number, and the bones read about other organs."""
import os, sys
P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src', 'ace', 'page')
sys.path[:0] = [P, os.path.join(P, 'shared')]
import build as B


def test_words_belong_to_the_part():
    for name, title in (('vertebra_l3', 'vertebra'), ('kidney_L', 'kidney'), ('anterior_cells_of_ethmoid_bone_R', 'ethmoid'), ('femur_L', 'femur'),
                        ('liver', 'liver'), ('tibialis_anterior_muscle_R', 'tibialis anterior'), ('testis_R', 'testic')):
        t = B.by_name('texts', name)
        assert t and title in t['title'].lower(), (name, t and t['title'])


def test_color_ignores_the_number():
    for i in (110, 2793, 280, 19999):
        assert B.color_of('vessels', 'vessel', 'standard', 'supratrochlear artery', 'supratrochlear_artery_L', i) == B.color_of('vessels', 'vessel', 'standard', 'supratrochlear artery', 'supratrochlear_artery_L', 1)
        assert B.by_name('kinds', 'supratrochlear_artery_L') == 'artery'


def test_no_words_rather_than_wrong_ones():
    assert B.by_name('texts', 'a_part_nobody_named') is None


def test_the_peel_knows_outer_from_deep():
    import peel, trimesh
    box = lambda r: (lambda m: (m.vertices, m.faces))(trimesh.creation.icosphere(subdivisions=2, radius=r))
    out, _ = peel.layers([('muscle', 1, 'inner_muscle_L', *box(20)), ('muscle', 2, 'outer_muscle_L', *box(60)), ('muscle', 3, 'deep_fascia_L', *box(70))], [box(5)])
    assert out == {'muscle:1': 5, 'muscle:2': 6}
