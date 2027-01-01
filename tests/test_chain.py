# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""Fast tests with a SYNTHETIC scan (made here from shapes; no real person, no download, no segmentation tool).
The real chain on the public sample is tests/chain_sample.py."""
import json, os, sys, zipfile
import numpy as np
import nibabel as nib
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from ace.study import Study
from ace import importer, model, compare, view, segment, normal


def make_scan(path, shape=(40, 40, 120), vox=1.0):
    a = np.random.default_rng(0).normal(100, 5, shape).astype(np.float32)
    nib.save(nib.Nifti1Image(a, np.diag([vox, vox, vox, 1.0])), path)


def fake_masks(st, shape=(40, 40, 120)):
    """a cord (tube), two vertebrae and a disc between them, as a plug-in would have produced"""
    lab = np.zeros(shape, np.int16)
    zz = np.arange(shape[2])
    for z in zz:
        yy, xx = np.ogrid[:shape[0], :shape[1]]
        lab[(xx - 20) ** 2 + (yy - 20) ** 2 <= 16, z] = 1             # cord radius 4 -> area ~50 mm2
    lab[10:30, 27:37, 10:40] = 11
    lab[10:30, 27:37, 40:50] = 63
    lab[10:30, 27:37, 50:80] = 12
    names = {1: "spinal_cord", 11: "vertebra_C2", 63: "disc_C2_C3", 12: "vertebra_C3"}
    nib.save(nib.Nifti1Image(lab, np.diag([1, 1, 1, 1.0])), st.path("masks", "fake.nii.gz"))
    st.save("masks/fake.json", {"plugin": {"name": "fake"}, "labels": {str(k): v for k, v in names.items()}})


def test_import_nifti_and_pictures(tmp_path):
    p = str(tmp_path / "s.nii.gz"); make_scan(p)
    st = Study(str(tmp_path / "w"))
    info = importer.import_study(st, p, profile={"sex": "F", "age": 40, "height_cm": 165})
    assert info["shape"] == [40, 40, 120] and info["scale_is_real"] and info["names_stripped"]
    assert st.load("profile.json") == {"age": 40, "height_cm": 165, "sex": "F"}
    from PIL import Image
    d = tmp_path / "pics"; d.mkdir()
    for i in range(3):
        Image.fromarray((np.random.rand(20, 30) * 255).astype(np.uint8)).save(d / ("%d.png" % i))
    with pytest.raises(ValueError):
        importer.import_study(Study(str(tmp_path / "w2")), str(d))          # no scale: refuses
    info = importer.import_study(Study(str(tmp_path / "w3")), str(d), spacing=0.5, slice_spacing=2.0)
    assert info["voxel_mm"] == [0.5, 0.5, 2.0]


def test_dicom_import_strips_names(tmp_path):
    pydicom = pytest.importorskip("pydicom")
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid, MRImageStorage
    d = tmp_path / "cd"; d.mkdir()
    uid = generate_uid()
    for i in range(5):
        meta = FileMetaDataset(); meta.MediaStorageSOPClassUID = MRImageStorage; meta.MediaStorageSOPInstanceUID = generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds = FileDataset(str(d / ("i%d.dcm" % i)), {}, file_meta=meta, preamble=b"\0" * 128)
        setattr(ds, "Patient" + "Name", "Test^Person"); setattr(ds, "Patient" + "ID", "XYZ123"); ds.Modality = "MR"; ds.SeriesInstanceUID = uid
        ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID; ds.SOPClassUID = MRImageStorage
        ds.Rows = 16; ds.Columns = 16; ds.BitsAllocated = 16; ds.BitsStored = 16; ds.HighBit = 15; ds.PixelRepresentation = 0
        ds.SamplesPerPixel = 1; ds.PhotometricInterpretation = "MONOCHROME2"; ds.PixelSpacing = [0.7, 0.7]; ds.SliceThickness = 3
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]; ds.ImagePositionPatient = [0, 0, 3.0 * i]
        ds.PixelData = (np.ones((16, 16), np.uint16) * (i + 1)).tobytes()
        ds.save_as(str(d / ("i%d.dcm" % i)), enforce_file_format=True) if hasattr(ds, "save_as") else None
    st = Study(str(tmp_path / "w"))
    info = importer.import_study(st, str(d))
    assert info["source_kind"] == "dicom" and info["shape"] == [16, 16, 5]
    assert abs(info["voxel_mm"][0] - 0.7) < 1e-3 and abs(info["voxel_mm"][2] - 3.0) < 1e-3
    saved = json.dumps(st.load("study.json"))
    assert "Test" not in saved and "XYZ123" not in saved
    assert b"Test^Person" not in open(st.path("volume.nii.gz"), "rb").read()


def test_model_compare_view(tmp_path):
    p = str(tmp_path / "s.nii.gz"); make_scan(p)
    st = Study(str(tmp_path / "w")); importer.import_study(st, p); fake_masks(st)
    rep, n = model.build_meshes(st)
    assert n == 4 and rep["clear"] + rep["less sure"] + rep["guess"] == 4
    assert all(p["source"]["tool"] == "fake" and len(p["source"]["voxel_range"]) == 3 for p in st.load("meshes.json")["parts"])   # no part without its source
    assert st.load("meshes.json")["watertight"]["no"] == []          # every part is a closed surface (filled cuts later)
    meshes = {x["name"]: x for x in st.load("meshes.json")["parts"]}
    assert meshes["vertebra_C2"]["sure"] in ("clear", "less sure") and meshes["spinal_cord"]["sure"] == "less sure"  # cord touches scan edge
    m = compare.measure(st)
    assert 45 < m["cord_area_C2_C3"]["value"] < 55 and m["cord_area_C2_C3"]["error"] > 0
    assert m["height_vertebra_C2"]["value"] == 30
    ref = {"source": "t", "title": "t", "license": "t", "kind": "repeatability",
           "measures": {"cord_area_C2_C3": {"n": 5, "mean": 80.0, "sd": 1.0, "unit": "mm2"}}}
    st.save("normal.json", {"references": [ref]})
    c = compare.compare(st)
    assert c["n_above_error"] == 1 and c["rows"][0]["difference"] < -20
    ref["measures"]["cord_area_C2_C3"]["mean"] = m["cord_area_C2_C3"]["value"] + 0.5
    st.save("normal.json", {"references": [ref]})
    c = compare.compare(st)
    assert c["n_above_error"] == 0 and c["n_within_error"] == 1      # small difference is not reported as a finding
    out = view.build_page(st)
    page = open(out, encoding="utf-8").read()
    assert "http://" not in page.replace("http://www.w3.org", "") and "<script src" not in page   # one file, no outside scripts
    assert "not a medical device" in page.lower()


def test_sureness_rules():
    a = np.zeros((30, 30, 30), bool); a[8:20, 8:20, 8:20] = True
    assert model.sureness(a)[0] == "clear"
    b = a.copy(); b[0:3, 8:20, 8:20] = True
    assert model.sureness(b)[0] == "less sure"
    t = np.zeros((30, 30, 30), bool); t[10:12, 10:12, 10:12] = True
    assert model.sureness(t)[0] == "guess"
    assert model.sureness(a, [np.roll(a, 9, 0)])[0] == "guess"


def test_normal_source_format_and_matching(tmp_path, monkeypatch):
    monkeypatch.setattr(normal, "CACHE", str(tmp_path / "cache"))
    csvp = tmp_path / "t.csv"
    csvp.write_text("sex,age,height,lvl,csa\nM,30,180,2:3,80\nM,32,178,2:3,84\nF,31,165,2:3,70\nM,70,170,2:3,60\n")
    src = {"id": "x", "title": "x", "kind": "table", "license": "CC0", "files": [{"url": csvp.as_uri(), "save_as": "t.csv", "table": {
        "format": "csv", "people_columns": {"sex": "sex", "age": "age", "height": "height"},
        "measures": [{"name": "cord_area_C2_C3", "column": "csa", "where": {"lvl": "2:3"}, "unit": "mm2"}]}}]}
    r = normal.reference_from(src, {"sex": "M", "age": 31, "height_cm": 179}, log=lambda *_: None)
    assert r["n_matched"] == 2 and abs(r["measures"]["cord_area_C2_C3"]["mean"] - 82) < 1e-9
    with pytest.raises(RuntimeError):                                   # wrong pinned hash -> refused
        src["files"][0]["sha256"] = "0" * 64
        os.remove(str(tmp_path / "cache" / "x" / "t.csv"))
        normal.reference_from(src, {})


def test_plugins_licences():
    reg = segment.registry()
    for n in ("nninteractive", "nv-segment-ctmr", "spinenet"):
        assert not reg[n].default and not reg[n].bundled           # non-commercial: never default, never bundled
    for n in ("totalspineseg", "totalsegmentator-mr", "musclemap"):
        assert reg[n].default and reg[n].license_code and reg[n].license_weights and reg[n].license_checked
    done, skipped = segment.run_plugins(Study(os.path.join(os.path.dirname(__file__), "..", "ace-work", "t_skip")) if False else _dummy(), ["nninteractive"])
    assert not done and "non-commercial" in skipped[0][1]


def _dummy():
    import tempfile
    return Study(tempfile.mkdtemp())


def _study_with_masks(tmp, name, cord_r, left_vox, right_vox, **imp):
    p = str(tmp / (name + ".nii.gz")); make_scan(p)
    st = Study(str(tmp / name)); importer.import_study(st, p, **imp)
    shape = (40, 40, 120)
    lab = np.zeros(shape, np.int16)
    yy, xx = np.ogrid[:40, :40]
    for z in range(120):
        lab[(xx - 20) ** 2 + (yy - 20) ** 2 <= cord_r ** 2, z] = 1
    lab[10:30, 27:37, 10:40] = 11; lab[10:30, 27:37, 40:50] = 63; lab[10:30, 27:37, 50:80] = 12
    lab[2:2 + left_vox, 2:12, 90:100] = 21
    lab[2:2 + right_vox, 26:36, 90:100] = 22
    nib.save(nib.Nifti1Image(lab, np.diag([1, 1, 1, 1.0])), st.path("masks", "fake.nii.gz"))
    st.save("masks/fake.json", {"plugin": {"name": "fake"}, "labels": {"1": "spinal_cord", "11": "vertebra_C2", "63": "disc_C2_C3", "12": "vertebra_C3",
                                                                      "21": "muscle_left", "22": "muscle_right"}})
    compare.measure(st)
    return st


def test_left_right_is_mirror_corrected(tmp_path):
    # a tool that makes the LEFT 20 percent smaller on a perfectly symmetric body: raw says "left smaller", corrected says equal
    st = _study_with_masks(tmp_path, "a", 4, 8, 10)          # as the tool saw it: left 8, right 10
    mir = _study_with_masks(tmp_path, "m", 4, 8, 10)         # mirrored run: tool again 8 vs 10 -> same bias
    assert compare.sides(st) == []                           # no mirror run -> no left-right result at all
    assert st.load("sides.json")["needs_mirror"]
    rows = compare.sides(st, mirror=mir)
    assert abs(rows[0]["mirror_test"]["scan_left_over_right"] - 0.8) < 0.01
    assert abs(rows[0]["corrected_ratio"] - 1.0) < 0.01 and rows[0]["above_error"] is False
    # a real asymmetry: the tool is unbiased, the body is 30 percent bigger on the right: mirrored run flips the ratio
    st2 = _study_with_masks(tmp_path, "b", 4, 8, 14)
    mir2 = _study_with_masks(tmp_path, "n", 4, 14, 8)
    r2 = compare.sides(st2, mirror=mir2)[0]
    assert abs(r2["corrected_ratio"] - 8 / 14) < 0.01 and r2["above_error"] is True


def test_change_over_time_rules(tmp_path):
    from ace import change
    a = _study_with_masks(tmp_path, "t1", 4, 8, 8, date="2024-01-01", position="lying")
    b = _study_with_masks(tmp_path, "t2", 4, 8, 8, date="2025-01-01", position="lying")
    c = change.compare_studies(a, b)
    assert c["n_changed"] == 0 and c["n_compared"] > 5                 # the same body twice: no change beyond the error
    big = _study_with_masks(tmp_path, "t3", 6, 8, 8, date="2026-01-01", position="lying")
    c = change.compare_studies(a, big)
    assert any(r["measure"] == "cord_area_C2_C3" and r["above_error"] for r in c["rows"])
    # position: a posture-sensitive number is never compared lying against standing
    st = _study_with_masks(tmp_path, "t4", 4, 8, 8, date="2026-02-01", position="standing", scan_type="XRAY")
    for s in (a, st):
        m = s.load("measures.json"); m["measures"]["curve_test"] = {"value": 10, "error": 1, "unit": "degrees", "position_sensitive": True, "scan_types": ["MRI", "XRAY"]}
        s.save("measures.json", m)
    c = change.compare_studies(a, st)
    assert any(x["measure"] == "curve_test" and "posture" in x["why"] for x in c["not_compared"])
    assert not any(r["measure"] == "cord_area_C2_C3" for r in c["rows"])    # cord is MRI only: not valid MRI against X-ray
    assert any(x["measure"] == "cord_area_C2_C3" for x in c["not_compared"])


def test_calibrate_gives_a_floor(tmp_path):
    studies = [_study_with_masks(tmp_path, "c%d" % i, 4 + (i % 2), 8, 8) for i in range(4)]
    fl = compare.calibrate(studies, str(tmp_path / "cal.json"))
    assert "cord_area" in fl and fl["cord_area"]["cv"] > 0
