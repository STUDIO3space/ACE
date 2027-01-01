# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
"""The lock does not depend on commit ids (a fresh clone has none of our old commits); it depends on each fault's named check: it must exist and pass."""
import os, csv, shutil, pytest
from ace.pipeline import lock, checks


def _fixes(tmp_path, commit='0000000'):
    f = tmp_path / 'FIXES-IN.tsv'; shutil.copyfile(lock.FIXES, f)
    rows = list(csv.reader(open(f, encoding='utf8', newline=''), delimiter='\t'))
    for r in rows[1:]: r[2] = commit                      # a commit that is in no history
    with open(f, 'w', encoding='utf8', newline='') as o: csv.writer(o, delimiter='\t', lineterminator='\n').writerows(rows)
    return str(f)


def _ids(tmp_path):
    return [r['check_id'] for r in csv.DictReader(open(_fixes(tmp_path), encoding='utf8'), delimiter='\t')]


def test_every_fault_has_a_registered_check_and_no_commit_is_needed(tmp_path, monkeypatch):
    ids = _ids(tmp_path)
    assert len(ids) == len(lock._faults()) and all(i in checks.REGISTRY for i in ids)
    monkeypatch.setattr(checks, 'REGISTRY', {i: (lambda parts, sex: (True, 'ok')) for i in ids})
    assert lock.verify([], 'F', fixes=_fixes(tmp_path), say=lambda *a: None) == []        # unknown commits: lock still open


def test_a_failing_check_still_stops(tmp_path, monkeypatch):
    ids = _ids(tmp_path); reg = {i: (lambda parts, sex: (True, 'ok')) for i in ids}
    reg[ids[0]] = lambda parts, sex: (False, 'broken')
    monkeypatch.setattr(checks, 'REGISTRY', reg)
    out = lock.verify([], 'F', fixes=_fixes(tmp_path), say=lambda *a: None)
    assert len(out) == 1 and 'FAILED' in out[0][1]


def test_a_check_that_raises_still_stops(tmp_path, monkeypatch):
    ids = _ids(tmp_path); reg = {i: (lambda parts, sex: (True, 'ok')) for i in ids}
    def boom(parts, sex): raise RuntimeError('x')
    reg[ids[1]] = boom
    monkeypatch.setattr(checks, 'REGISTRY', reg)
    assert len(lock.verify([], 'F', fixes=_fixes(tmp_path), say=lambda *a: None)) == 1


def test_a_missing_check_still_stops(tmp_path, monkeypatch):
    ids = _ids(tmp_path); reg = {i: (lambda parts, sex: (True, 'ok')) for i in ids}; del reg[ids[2]]
    monkeypatch.setattr(checks, 'REGISTRY', reg)
    out = lock.verify([], 'F', fixes=_fixes(tmp_path), say=lambda *a: None)
    assert len(out) == 1 and out[0][1] == 'no check built'


def test_a_fault_with_no_row_still_stops(tmp_path, monkeypatch):
    ids = _ids(tmp_path); f = _fixes(tmp_path); rows = open(f, encoding='utf8').read().splitlines()
    open(f, 'w', encoding='utf8').write('\n'.join(rows[:-1]) + '\n')
    monkeypatch.setattr(checks, 'REGISTRY', {i: (lambda parts, sex: (True, 'ok')) for i in ids})
    assert len(lock.verify([], 'F', fixes=f, say=lambda *a: None)) == 1
