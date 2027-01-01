# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""The closest body: every person starts from the closest body of the database. Small synthetic bodies, no scans needed."""
import json, os, pathlib, pickle, re, sqlite3, sys
import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
from ace.pipeline import closest as C


def body(scale=1.0, sex="M", id="b", age=30.0, cut=()):
    """a made-up body: the landmark parts on a frame (hips left-right on x, head-foot on z, scaled)"""
    P = {}
    def put(k, c, ln=None):
        c = np.array(c, float) * scale; P[k] = dict(cen=c.tolist(), len=None if ln is None else ln * scale, pts=np.array([c + np.array(d) * scale for d in ([-20, -10, -10], [20, 10, 10], [-20, 10, -10], [20, -10, 10])]), cut=k in cut)
    put("hip_bone_l", [-80, 0, 0]); put("hip_bone_r", [80, 0, 0]); put("sacrum", [0, -20, 0]); put("clavicle_l", [-80, 0, 500]); put("clavicle_r", [80, 0, 500])
    put("vertebra_c7", [0, -30, 540]); put("femur_l", [-90, 0, -200], 450); put("femur_r", [90, 0, -200], 450); put("humerus_l", [-180, 0, 400], 320); put("humerus_r", [180, 0, 400], 320)
    for k, x in (("lung_l", -70), ("lung_r", 70)):
        c = np.array([x, 0, 400.0]) * scale; P[k] = dict(cen=c.tolist(), len=None, pts=np.array([c + np.array(d) * scale for d in ([-60, -90, -150], [60, 90, 150])]), cut=False)
    return P


def entry(id, scale, sex="M", age=30.0):
    P = body(scale)
    return dict(id=id, kind="test", source="test", sex=sex, age=age, height_mm=None, weight_kg=None, healthy=True, licence="test", licence_ok=True,
                m={k: (None if np.isnan(v) else float(v)) for k, v in C.measures(P).items()}, parts={k: dict(cen=v["cen"], cut=False) for k, v in P.items() if k in C.LM})


def test_measures_scale_with_the_body():
    a, b = C.measures(body(1.0)), C.measures(body(1.1))
    for k in C.SIZES:
        if not np.isnan(a[k]): assert abs(b[k] / a[k] - 1.1) < 1e-6, k
    assert a["hip_w"] == pytest.approx(160.0) and a["femur_len"] == pytest.approx(450.0)


def test_cut_parts_are_unknown_not_guessed():
    m = C.measures(body(1.0, cut=("femur_l", "femur_r", "clavicle_l")))
    assert np.isnan(m["femur_len"]) and np.isnan(m["shoulder_w"]) and not np.isnan(m["hip_w"])


def test_closest_body_wins_and_never_the_person_itself():
    db = dict(bodies=[entry("s%d" % i, 0.8 + 0.05 * i) for i in range(9)] + [entry("w%d" % i, 1.0 + 0.01 * i, "F") for i in range(9)], limit=3.0)
    q = dict(sex="M", age=None, height_mm=None, weight_kg=None, m=C.measures(body(1.0)))
    res = C.match(db, q)
    assert res["closest"]["id"] == "s4" and res["ranks"][0][0] < 0.5          # 0.8 + 0.05 * 4 = 1.0
    res2 = C.match(db, q, exclude={"s4"})
    assert res2["closest"]["id"] in ("s3", "s5")                              # never itself
    assert all(r[1]["sex"] == "M" for r in res["ranks"])


def test_too_far_from_everybody_is_said_so():
    db = dict(bodies=[entry("s%d" % i, 0.9 + 0.02 * i) for i in range(9)], limit=1.0)
    q = dict(sex="M", age=None, height_mm=None, weight_kg=None, m=C.measures(body(1.8)))
    res = C.match(db, q)
    assert res["closest"] is None and res["too_far"] and "plain reference" in res["why"]


def test_without_age_or_height_it_still_works_and_with_them_it_uses_them():
    db = dict(bodies=[entry("young", 1.0, age=20.0), entry("old", 1.0, age=80.0)] + [entry("s%d" % i, 0.7 + 0.05 * i) for i in range(8)], limit=3.0)
    q0 = dict(sex="M", age=None, height_mm=None, weight_kg=None, m=C.measures(body(1.0)))
    assert C.match(db, q0)["closest"] is not None
    q1 = dict(q0, age=78.0); assert C.match(db, q1)["closest"]["id"] == "old"


def test_too_few_sizes_cannot_be_matched():
    m = {k: float("nan") for k in C.SIZES}; m["hip_w"] = 150.0
    res = C.match(dict(bodies=[entry("a", 1.0)], limit=3.0), dict(sex="M", age=None, height_mm=None, weight_kg=None, m=m))
    assert res["closest"] is None


def test_vitals_parse():
    assert C.parse_vitals(30, 170, 60) == dict(age=30.0, height_mm=1700.0, weight_kg=60.0)
    assert C.parse_vitals(None, None, None) == dict(age=None, height_mm=None, weight_kg=None)
    assert C.parse_vitals("", 1750, "")["height_mm"] == 1750.0


def test_adapt_moves_landmarks_to_the_closest_body_and_keeps_ids(tmp_path):
    ref = []
    names = [k for k in C.LM][:40]
    rng = np.random.RandomState(0)
    for i, n in enumerate(names):
        c = rng.uniform(-200, 400, 3); V = c + rng.normal(0, 10, (50, 3)); ref.append(dict(id=i, name=n, cat="x", orig="", match="", V=V, F=np.array([[0, 1, 2], [2, 3, 4]]), nv_orig=50))
    pickle.dump(ref, open(tmp_path / "ref.pkl", "wb"))
    stretch = np.diag([1.1, 1.0, 1.2])
    tgt = {x["name"]: dict(cen=(x["V"].mean(0) @ stretch).tolist(), cut=False) for x in ref}
    info = C.adapt(str(tmp_path / "ref.pkl"), str(tmp_path / "out.pkl"), dict(parts=tgt), smooth=1.0)
    assert info["changed"] and info["used"] >= 30
    out = pickle.load(open(tmp_path / "out.pkl", "rb"))
    assert [x["name"] for x in out] == [x["name"] for x in ref] and [x["id"] for x in out] == [x["id"] for x in ref]
    assert all((a["F"] == b["F"]).all() for a, b in zip(out, ref))
    from ace.pipeline.level1.markers import kabsch      # the body frame and the reference frame differ by one rigid move: compare after it
    A = np.array([o["V"].mean(0) for o in out]); B = np.array([tgt[o["name"]]["cen"] for o in out]); s, R, t = kabsch(B, A, False)
    assert np.median(np.linalg.norm(B @ R.T + t - A, axis=1)) < 5


def test_the_shipped_database_reads_and_says_how_many():
    db = C.load_db()
    n = len(db["bodies"]); u = sum(1 for b in db["bodies"] if C.usable(b))
    assert n > 1000 and 0 < u <= n and db.get("limit")


def test_switch_and_options_in_start():
    src = (ROOT / "src" / "ace" / "pipeline" / "start.py").read_text(encoding="utf-8")
    for w in ("--closest", "--no-closest", "--age", "--height", "--weight"): assert w in src
    from ace.pipeline import start
    assert start.main([]) == 2


def test_no_value_of_an_example_person_in_the_code():
    bad = re.compile(r"sub-0\d\d|mac1[13]|\bwoman-|\bman-mac|startswith\('woman|startswith\(\"woman")
    for p in (ROOT / "src" / "ace" / "pipeline").rglob("*.py"):
        assert not bad.search(p.read_text(encoding="utf-8")), p
