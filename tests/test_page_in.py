# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""her-frame.glb + SOURCES.tsv (part, source, scanned or added) go in unchanged; a double source or an unknown part stops; a broken part becomes a marked placeholder."""
import os, pickle, subprocess, sys
import numpy as np
import pytest
pytest.importorskip("DracoPy")
from ace.page import her_glb_in
from ace.page import glbio


def cube(o):
    V = np.array([[x, y, z] for x in (0, 10) for y in (0, 10) for z in (0, 10)], dtype=np.float32) + o
    F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return V, F


def setup(tmp, names):
    refs = tmp / "refs"; refs.mkdir()
    (refs / "parts-F.tsv").write_text("aim\tname\tcategory\tsystem\tfamily\n" + "".join("%d\t%s\tskeleton\tbones\tx\n" % (i, n) for i, n in enumerate(names)))
    glbio.write_glb(str(tmp / "f.glb"), [("%d_%s" % (i, n), *cube(i * 20)) for i, n in enumerate(names)])
    (tmp / "f.tsv").write_text("part\tsource\tscanned or added\n" + "".join("%s\tsub-072\t%s\n" % (n, "scanned" if i % 2 else "added") for i, n in enumerate(names)))
    return str(refs)


def test_goes_in_unchanged(tmp_path):
    names = ["femur_l", "femur_r", "skull"]; refs = setup(tmp_path, names)
    her_glb_in.run([(str(tmp_path / "f.glb"), str(tmp_path / "f.tsv"))], refs, "F", str(tmp_path / "b.pkl"))
    b = pickle.load(open(tmp_path / "b.pkl", "rb"))
    assert set(b) == set(names) and [b[n]["status"] for n in names] == ["with the body", "merged", "with the body"]
    assert all(len(p["F"]) == 12 for p in b.values())


def test_double_source_and_unknown_part_stop(tmp_path):
    refs = setup(tmp_path, ["femur_l"])
    glbio.write_glb(str(tmp_path / "g.glb"), [("0_femur_l", *cube(5))])      # a DIFFERENT mesh for the second source (identical meshes are one part, not a double source)
    with pytest.raises(SystemExit) as e: her_glb_in.run([(str(tmp_path / "f.glb"), str(tmp_path / "f.tsv")), (str(tmp_path / "g.glb"), str(tmp_path / "f.tsv"))], refs, "F", str(tmp_path / "b.pkl"))
    assert "two different sources" in str(e.value)
    (tmp_path / "f.tsv").write_text("part\tsource\tscanned or added\nother\tx\tadded\n")
    with pytest.raises(SystemExit): her_glb_in.run([(str(tmp_path / "f.glb"), str(tmp_path / "f.tsv"))], refs, "F", str(tmp_path / "b.pkl"))
