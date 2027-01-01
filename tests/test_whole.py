"""smoke: whole-first and group motion on SAVED reference data. Set ACE_REFS to the folder with std_parts-F.pkl / std_parts-M.pkl (`ace materials get bodyparts3d` builds it).
Without it the test is skipped with a plain reason. python tests/test_whole.py"""
import os, sys, pickle, tempfile
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from ace.pipeline import whole


def refs_folder():
    R = os.environ.get('ACE_REFS') or ''
    if not os.path.isdir(R): return None
    return R if any(os.path.exists(os.path.join(R, 'std_parts-%s.pkl' % s)) for s in 'FM') else None


def test_whole():
    R = refs_folder()
    if not R:
        import pytest; pytest.skip('no saved reference: set ACE_REFS to the folder with std_parts-F.pkl / std_parts-M.pkl')
    run(R)


def run(R):
    for sex in 'FM':
        f = os.path.join(R, 'std_parts-%s.pkl' % sex)
        if not os.path.exists(f): print('SKIP', sex, 'no saved reference'); continue
        parts = pickle.load(open(f, 'rb')); n = len(parts)
        g = whole.assign(parts); keys = sorted(g)
        assert keys, 'no group found'
        gk = keys[0]; idx = g[gk]; names = [parts[i]['name'] for i in idx]
        ev = {names[0]: parts[idx[0]]['V'] + np.array([10., 0, 0], dtype=np.float32)}       # scan shows one member 10 mm over
        out, log = whole.remodel(parts, ev)
        moved = [i for i in range(n) if parts[i]['V'] is not None and not np.allclose(parts[i]['V'], out[i]['V'])]
        assert set(moved) == set(idx), (len(moved), len(idx))                              # the whole group, nothing else
        A = np.vstack([parts[i]['V'] for i in idx]).astype(float); B = np.vstack([out[i]['V'] for i in idx]).astype(float)
        s_, R_ = whole.similar(A, B); t_ = B.mean(0) - s_ * R_ @ A.mean(0)
        assert np.abs(s_ * A @ R_.T + t_ - B).max() < 0.05, 'members did not move as ONE motion'
        o2, m = whole.whole_first(parts, {names[0]: ev[names[0]]}); assert len(o2) == n
        p = os.path.join(tempfile.mkdtemp(), 'o.pkl'); assert whole.save(out, p, parts) == n
        try: whole.save(out[:-1], p, parts); raise SystemExit('FAIL: short save accepted')
        except whole.Bad: pass
        print('PASS', sex, 'parts', n, 'groups', {k: len(v) for k, v in g.items()}, 'moved', len(moved), 'log', [(a, b, c, round(e, 2)) for a, b, c, e in log])



if __name__ == '__main__':
    R = refs_folder()
    if not R: sys.exit('No saved reference: set ACE_REFS to the folder with std_parts-F.pkl / std_parts-M.pkl.')
    run(R)
