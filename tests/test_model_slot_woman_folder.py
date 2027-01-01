import pickle, sys, os, tempfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


def test_model_slot_woman_folder():
    import pytest
    ref = os.path.join(os.environ.get('ACE_REFS', ''), 'std_parts-F.pkl')
    if not os.path.exists(ref): pytest.skip('no built reference: set ACE_REFS to the folder with std_parts-F.pkl (`ace materials get bodyparts3d` builds it)')
    from ace.pipeline import model_slot
    p = pickle.load(open(ref, 'rb'))[:300]
    d = tempfile.mkdtemp()
    try:
        model_slot.build(p, d); os.rename(d + '/model.glb', d + '/woman.glb')
        os.makedirs(d + '/lists'); os.rename(d + '/CATALOG.tsv', d + '/lists/CATALOG.tsv')
        q = model_slot.load(d, 'F')
        assert [x['id'] for x in q[:3]] == [x['id'] for x in p[:3]]
    finally:
        shutil.rmtree(d, ignore_errors=True)
