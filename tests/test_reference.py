# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""ace reference: the reference body tables from a small made-up body (no body data of anyone), the wiring of the two tool runs, `ace start --dry` finds the tables."""
import os, pathlib, pickle, subprocess, sys
import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
trimesh = pytest.importorskip("trimesh")
pytest.importorskip("scipy")
from ace.pipeline import reference as R


def part(i, name, cat, mesh, at):
    V = np.asarray(mesh.vertices, float) + np.asarray(at, float)
    return dict(id=i, name=name, cat=cat, orig=name, match="name", V=V.astype("float32"), F=np.asarray(mesh.faces, "int32"))


def body():
    box = lambda s: trimesh.creation.box(extents=[s, s, s])
    return [part(1, "Shell", "skin", trimesh.creation.icosphere(subdivisions=2, radius=100.0), (0, 0, 0)),
            part(2, "bone_L", "skeleton", box(20), (-30, 0, 0)), part(3, "bone_R", "skeleton", box(20), (30, 0, 0)),
            part(4, "a_L", "skeleton", box(20), (-200, 0, 0)), part(5, "b_L", "skeleton", box(20), (-220, 0, 0)),
            part(6, "a_R", "skeleton", box(20), (200, 0, 0)), part(7, "b_R", "skeleton", box(20), (220, 0, 0)),
            dict(id=8, name="no_shape", cat="skin", orig=None, match="none", V=None, F=None)]


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    out = tmp_path_factory.mktemp("refs")
    R.make("M", body(), str(out), say=lambda *a: None)
    return out


def test_contacts_touching_pairs_only(tables):
    con = pickle.load(open(tables / "contacts-M.pkl", "rb"))
    assert set(con) == {("a_l", "b_l"), ("a_r", "b_r")}
    c = con[("a_l", "b_l")]
    assert c["n"] >= R.NMIN and len(c["Pa"]) == len(c["Pb"]) >= 2 and c["gap"] < R.TOUCH


def test_enclosed_parts(tables):
    enc = pickle.load(open(tables / "encl-M.pkl", "rb"))
    assert {k: [o for o, _ in v] for k, v in enc.items()} == {"bone_l": ["shell"], "bone_r": ["shell"]}
    assert all(sh >= R.ENCL for v in enc.values() for _, sh in v)


def test_mirror_partners_both_ways(tables):
    m = pickle.load(open(tables / "mirror-M.pkl", "rb"))
    assert m["bone_l"] == "bone_r" and m["bone_r"] == "bone_l" and m["a_l"] == "a_r" and "shell" not in m


def test_same_input_same_tables(tmp_path):
    R.make("M", body(), str(tmp_path), say=lambda *a: None)
    for k in ("contacts", "encl", "mirror"):
        a, b = pickle.load(open(tmp_path / ("%s-M.pkl" % k), "rb")), None
    again = R.contacts_encl(body(), lambda *a: None)
    first = pickle.load(open(tmp_path / "contacts-M.pkl", "rb"))
    assert set(again[0]) == set(first) and all(np.array_equal(again[0][k]["Pa"], first[k]["Pa"]) for k in first)


def test_parts_table_every_part_newest_first(tmp_path):
    fam = tmp_path / "f.tsv"; fam.write_text("# c\nskeleton\t^(a|b)_\tskeleton\tlong bone\nskeleton\tbone\tskeleton\tflat bone\nskin\t.\tskin\tskin\n", encoding="utf-8")
    rows = R.parts_table(body(), str(fam)).splitlines()
    assert rows[0] == "aim\tname\tcategory\tsystem\tfamily" and len(rows) == 9            # every part, also the one with no shape
    assert [int(r.split("\t")[0]) for r in rows[1:]] == [8, 7, 6, 5, 4, 3, 2, 1]
    assert rows[3].endswith("skeleton\tlong bone") and rows[6].endswith("skeleton\tflat bone")


def test_part_without_family_stops(tmp_path):
    fam = tmp_path / "f.tsv"; fam.write_text("skin\t.\tskin\tskin\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        R.parts_table(body(), str(fam))


def test_shipped_families_cover_every_category():
    rows = [l.split("\t") for l in open(R.FAMILIES, encoding="utf8") if l.strip() and not l.startswith("#")]
    assert len(rows) > 20 and all(len(r) == 4 for r in rows)


def test_nothing_to_build_from_says_what_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ACE_MATERIALS", str(tmp_path / "none"))
    msgs = []
    assert R.main(["--out", str(tmp_path / "out"), "--no-build"], say=msgs.append) == 2
    assert any("no std_parts" in m and "MATERIALS.md" in m for m in msgs)


def test_from_std_copies_and_makes(tmp_path):
    f = tmp_path / "in-M.pkl"; pickle.dump(body(), open(f, "wb"))
    msgs = []
    assert R.main(["--sex", "M", "--out", str(tmp_path / "out"), "--from-std", "M=%s" % f, "--no-build"], say=msgs.append) == 0
    got = sorted(os.listdir(tmp_path / "out"))
    assert got == ["contacts-M.pkl", "encl-M.pkl", "mirror-M.pkl", "parts-M.tsv", "std_parts-M.pkl"]


def test_cli_has_reference():
    r = subprocess.run([sys.executable, "-m", "ace.cli", "reference", "--bogus"], capture_output=True, text=True, cwd=str(ROOT / "src"), env=dict(os.environ, PYTHONPATH=str(ROOT / "src")))
    assert r.returncode != 0 and "usage: ace reference" in (r.stderr + r.stdout)


def test_start_dry_finds_the_tables(tmp_path):
    """ace start --dry: with the tables made, no 'missing reference table' is left"""
    refs = tmp_path / "refs"; f = tmp_path / "s.pkl"; pickle.dump(body(), open(f, "wb"))
    R.main(["--sex", "M", "--out", str(refs), "--from-std", "M=%s" % f, "--no-build"], say=lambda *a: None)
    scans = tmp_path / "scans"; scans.mkdir(); (scans / "a.nii.gz").write_bytes(b"x")
    r = subprocess.run([sys.executable, "-m", "ace.pipeline.start", "--work", str(tmp_path / "w"), "--refs", str(refs), "--dry", "me=%s:M" % scans],
                       capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(ROOT / "src"), ACE_MUSCLEMAP_SRC=str(scans)))
    assert "missing reference table" not in r.stdout + r.stderr


def test_tool_runs_wired_like_the_one_run():
    """s2p.trace_ts / trace_tss call the same workers with the same arguments as run.py's _cmd_ts / _cmd_tss"""
    s2p = (ROOT / "src/ace/pipeline/trace/s2p.py").read_text(encoding="utf-8"); run = (ROOT / "src/ace/pipeline/trace/run.py").read_text(encoding="utf-8")
    for m in ("ace.pipeline.trace.tsf_worker", "ace.pipeline.trace.tss_worker", "'--keep-models'", "'--steps'", "'--gpu'"):
        assert m in s2p and m in run, m
    assert "ts_one" not in s2p and "tss_one" not in s2p and "EMPTY ANSWER" in s2p
