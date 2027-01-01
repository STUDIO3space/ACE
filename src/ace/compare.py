# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace compare: distances, error, range. Only differences bigger than the error are shown as differences.

measure(): numbers from the masks, each with its own error (half a voxel at the edge, and how far two tools differ).
compare(): each number against a reference. Reference error is its own spread. A difference smaller than the
combined error is reported as "within error", never as a finding. Words are neutral: no diagnosis.
"""
import math, os
import numpy as np
import nibabel as nib
from scipy import ndimage as ndi


def _axes(A):
    """voxel axis index for (R, A, S) and the voxel size along each."""
    M = A[:3, :3]
    ax = [int(np.argmax(np.abs(M[i]))) for i in range(3)]   # world axis i (RAS) -> voxel axis
    size = [float(np.linalg.norm(M[:, a])) for a in range(3)]
    return ax, size


def _load_masks(study):
    import os
    out = {}
    mdir = study.path("masks", "x")[:-1]
    PRIORITY = ["totalspineseg", "musclemap", "totalsegmentator-mr"]    # the specialist tool first, the general one second
    files = sorted((f for f in os.listdir(mdir) if f.endswith(".nii.gz")),
                   key=lambda f: (PRIORITY.index(f[:-7]) if f[:-7] in PRIORITY else len(PRIORITY), f))
    for f in files:
        if f.endswith(".nii.gz"):
            p = f[:-7]
            a = np.asarray(nib.load(os.path.join(mdir, f)).dataobj).astype(np.int16)
            for k, nm in study.load("masks/%s.json" % p)["labels"].items():
                out.setdefault(nm, []).append(a == int(k))
    return out


POSITION_WORDS = ("curve", "angle", "lordosis", "kyphosis", "disc_height", "height_disc", "volume_disc", "canal")


def position_sensitive(name):
    """Measures that change between standing and lying (curve, disc height under load): never compared across positions."""
    return any(w in name for w in POSITION_WORDS)


def scan_types_for(name):
    """Scan types a measure may be compared across. Soft tissue (cord, discs) is seen on MRI only; bone heights also on CT."""
    if name.startswith(("height_vertebra", "volume_vertebra", "curve", "angle")):
        return ["MRI", "CT", "XRAY"] if name.startswith(("curve", "angle")) else ["MRI", "CT"]
    return ["MRI"]


def measure(study):
    A = nib.load(study.path("volume.nii.gz")).affine
    ax, size = _axes(A)
    s_ax = ax[2]
    plane = [a for a in range(3) if a != s_ax]
    px = [size[a] for a in plane]
    masks = _load_masks(study)
    flip = A[:3, :3][2, s_ax] < 0      # voxel index grows toward inferior
    res = {}
    skipped_cut = []

    def slices(m):
        idx = np.where(m.any(axis=tuple(plane)))[0]
        return idx

    def add(name, value, err, unit, tool_note=""):
        fl, calibrated = _floor_for(name, value)
        err = math.sqrt(err ** 2 + fl ** 2)
        res[name] = {"value": round(float(value), 2), "error": round(float(err), 2), "unit": unit, "note": tool_note,
                     "position_sensitive": position_sensitive(name), "scan_types": scan_types_for(name)}

    for nm, ms in sorted(masks.items()):
        m = ms[0]
        n = int(m.sum())
        if n < 20:
            continue
        vv = float(np.prod(size))
        edge_cut = any(np.take(m, i, axis=d).any() for d in range(3) for i in (0, m.shape[d] - 1))
        if edge_cut:       # the part runs off the edge of the scan: its size cannot be measured, so no number is given
            skipped_cut.append(nm)
            continue
        vols = [float(x.sum()) * vv for x in ms]
        # error of a volume: the outline can be half a voxel off all around the surface, plus how far two tools differ
        faces = sum(int((m != np.roll(m, 1, d)).sum()) for d in range(3))
        shell = 0.5 * min(size) * faces * min(size) ** 2 * 0.5      # half a voxel over half of the boundary faces (random sign)
        add("volume_" + nm, vols[0], math.sqrt(shell ** 2 + (0.5 * (max(vols) - min(vols))) ** 2), "mm3",
            "two tools" if len(ms) > 1 else "")
        if nm.startswith(("vertebra_", "disc_", "sacrum")):
            s_ = slices(m)
            add("height_" + nm, (s_.max() - s_.min() + 1) * size[s_ax], math.sqrt(2) * size[s_ax], "mm",
                "top and bottom edge each half a voxel off")
    # cord area at the C2-C3 disc: mean over the disc's S-I extent, in slices perpendicular to the S-I axis.
    # If two tools found the cord, the first (specialist) one gives the number and half the difference joins the error.
    def cord_mean(cord, k0, k1):
        areas = [np.take(cord, k, axis=s_ax).sum() * px[0] * px[1] for k in range(k0, k1 + 1)]
        perims = []
        for k in range(k0, k1 + 1):
            sl = np.take(cord, k, axis=s_ax)
            if sl.sum():
                perims.append((sl & ~ndi.binary_erosion(sl)).sum() * 0.5 * (px[0] + px[1]) / 2)
        areas = [x for x in areas if x > 0]
        return (float(np.mean(areas)), float(np.mean(perims)) * 0.5 * (px[0] + px[1]) / 2, len(areas)) if areas else None

    def cord_number(name, level_mask_sets, note):
        vals = []
        for cord in masks["spinal_cord"]:
            for lv in level_mask_sets[:1]:
                s_ = slices(lv)
                if len(s_):
                    r = cord_mean(cord, s_.min(), s_.max())
                    if r:
                        vals.append(r)
        if vals:
            spread = 0.5 * (max(v[0] for v in vals) - min(v[0] for v in vals))
            add(name, vals[0][0], math.sqrt(vals[0][1] ** 2 + spread ** 2), "mm2",
                note % vals[0][2] + ("; two tools differ by %.0f mm2 and that is in the error" % (2 * spread) if spread else ""))

    if "spinal_cord" in masks and "disc_C2_C3" in masks:
        cord_number("cord_area_C2_C3", masks["disc_C2_C3"],
                    "mean over %d slices at the C2-C3 disc, cut straight across the scan axis, not along the cord")
    if "spinal_cord" in masks:
        for lvl in ("C3", "C4", "C5", "C6", "C7"):
            v = masks.get("vertebra_" + lvl)
            if v:
                cord_number("cord_area_at_" + lvl, v, "mean over the %d slices of vertebra " + lvl)
    cents = {}
    for lvl in ("C2", "C4", "C7"):
        v = masks.get("vertebra_" + lvl)
        if v:
            cents[lvl] = nib.affines.apply_affine(A, np.argwhere(v[0]).mean(0))
    if len(cents) == 3:   # neck curve from three vertebra centres, in the front-back / up-down plane
        a, b, c = (cents[k][[1, 2]] for k in ("C2", "C4", "C7"))
        u, w = b - a, c - b
        ang = math.degrees(math.atan2(u[0] * w[1] - u[1] * w[0], u @ w))
        d = min(np.linalg.norm(u), np.linalg.norm(w))
        add("curve_C2_C7_centres_angle", abs(ang), math.degrees(math.atan2(2 * max(size), d)), "degrees",
            "angle between the C2-C4 and C4-C7 lines through the vertebra centres: a rough neck-curve number, changes with posture")
    info = study.load("study.json", {})
    study.save("measures.json", {"cut_off_not_measured": skipped_cut, "scan_to_scan_floor_calibrated": os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "calibration.json")), "meta": {"scan_date": info.get("scan_date", ""), "scan_type": info.get("scan_type", "MRI"),
                                          "position": info.get("position", "lying")}, "voxel_mm": [round(s, 3) for s in size], "measures": res})
    return res


def compare(study):
    meas = study.load("measures.json")["measures"]
    normal = study.load("normal.json", {"references": []})
    rows, within = [], 0
    for ref in normal["references"]:
        for mname, r in ref.get("measures", {}).items():
            m = meas.get(mname)
            if not m or m["unit"] != r.get("unit", m["unit"]):
                continue
            ref_err = r["sd"] if ref["kind"] == "repeatability" else 0.0
            total_err = math.sqrt(m["error"] ** 2 + ref_err ** 2)
            diff = m["value"] - r["mean"]
            row = {"measure": mname, "yours": m["value"], "reference": round(r["mean"], 2), "unit": m["unit"],
                   "difference": round(diff, 2), "error": round(total_err, 2), "reference_n": r["n"],
                   "source": ref["source"], "source_kind": ref["kind"], "above_error": abs(diff) > total_err}
            if ref["kind"] == "table" and r["sd"] > 0:
                row["z"] = round(diff / r["sd"], 2)
                row["range_1_96sd"] = [round(r["mean"] - 1.96 * r["sd"], 2), round(r["mean"] + 1.96 * r["sd"], 2)]
                row["outside_range"] = abs(diff) > 1.96 * r["sd"]
                row["above_error"] = row["above_error"] and row["outside_range"]   # a norm table: must beat the error AND leave the range
                c = ref.get("cohort")
                age = (normal.get("profile_used") or {}).get("age")
                if c and age is not None and abs(age - c["age_mean"]) > 2 * c["age_sd"]:
                    row["caution"] = "the people in this database are %s; your age is outside that, so this comparison may not fit you" % c["ages"]
            if row["above_error"]:
                row["says"] = "differs from the reference by more than the error. Something to ask your doctor about, not a diagnosis."
            else:
                row["says"] = "within error of the reference: no difference to report."
                within += 1
            rows.append(row)
    out = {"rows": rows, "n_compared": len(rows), "n_within_error": within, "n_above_error": len(rows) - within,
           "note": "Differences are shown only when larger than the error. For learning and talking with your doctor. Not a diagnosis."}
    study.save("compare.json", out)
    return out


def _pairs(meas):
    return [k[len("volume_"):-5] for k in meas if k.startswith("volume_") and k.endswith("_left") and k[:-5] + "_right" in meas]


def make_mirror(study, log=print):
    """The MIRROR TEST. A segmentation tool can be better on one side than the other. So the scan is turned left-for-right,
    the same tools run on it, and the same numbers are measured. If the tool makes the left smaller, the mirrored run shows the
    same 'left smaller' even though the body is turned round: that part is the tool, not the person."""
    import os
    from .study import Study
    from . import segment
    meas = study.load("measures.json")["measures"]
    if not _pairs(meas):
        return None
    vol = nib.load(study.path("volume.nii.gz"))
    ax, _ = _axes(vol.affine)
    m = Study(study.path("mirror", "x")[:-1])
    nib.save(nib.Nifti1Image(np.flip(np.asarray(vol.dataobj), axis=ax[0]).copy(), vol.affine), m.path("volume.nii.gz"))
    m.save("study.json", study.load("study.json"))
    names = sorted({p for p in os.listdir(study.path("masks", "x")[:-1]) if p.endswith(".json")})
    tools = [study.load("masks/" + f)["plugin"]["name"] for f in names]
    tools = [t for t in tools if any(n.endswith(("_left", "_right")) for n in study.load("masks/%s.json" % t)["labels"].values())]
    log("mirror test: running %s on the left-right turned scan" % ", ".join(tools))
    segment.run_plugins(m, tools)
    measure(m)
    return m


def sides(study, mirror=None):
    """Left against right. EVERY number is mirror-corrected: rho = sqrt(L/R of the scan divided by L/R of the mirrored scan).
    The raw (uncorrected) ratio is shown only beside it as the mirror test, never as the result. Without a mirror run no
    left-right result is given at all."""
    import os
    from .study import Study
    meas = study.load("measures.json")["measures"]
    pairs = _pairs(meas)
    if mirror is None and os.path.isfile(study.path("mirror", "measures.json")):
        mirror = Study(study.path("mirror", "x")[:-1])
    if not pairs:
        study.save("sides.json", {"rows": [], "pairs": 0}); return []
    if mirror is None:
        study.save("sides.json", {"rows": [], "pairs": len(pairs), "needs_mirror": True,
                                  "note": "%d left/right pairs found but the mirror test has not been run: no left-right result is shown (a tool can favour one side)." % len(pairs)})
        return []
    mm = mirror.load("measures.json")["measures"]
    rows = []
    for nm in pairs:
        l, r = meas["volume_%s_left" % nm], meas["volume_%s_right" % nm]
        ml, mr = mm.get("volume_%s_left" % nm), mm.get("volume_%s_right" % nm)
        if not ml or not mr or min(l["value"], r["value"], ml["value"], mr["value"]) <= 0:
            continue
        raw, mraw = l["value"] / r["value"], ml["value"] / mr["value"]
        rho = math.sqrt(raw / mraw)
        rel = lambda x: x["error"] / x["value"]
        err = abs(rho) * 0.5 * math.sqrt(sum(rel(x) ** 2 for x in (l, r, ml, mr)))
        rows.append({"measure": nm, "unit": "ratio left/right", "corrected_ratio": round(rho, 3), "error": round(err, 3),
                     "mirror_test": {"scan_left_over_right": round(raw, 3), "mirrored_scan_left_over_right": round(mraw, 3),
                                     "tool_bias_factor": round(math.sqrt(raw * mraw), 3)},
                     "above_error": abs(rho - 1) > err,
                     "says": "left and right differ by more than the error after the mirror correction. People are rarely perfectly symmetric: not a diagnosis."
                     if abs(rho - 1) > err else "left and right equal within the error after the mirror correction. The raw ratio beside it is the tool, not you."})
    study.save("sides.json", {"rows": rows, "pairs": len(pairs), "corrected": True})
    return rows


def calibrate(studies, out_path):
    """Scan-to-scan floor from several scans of ONE healthy person (e.g. the public Spine Generic single-subject set).
    Heights: pooled standard deviation in mm. Volumes and areas: pooled coefficient of variation. Written to a json that
    measure() then adds to every error. Parts cut off by the scan edge are not in the numbers, as everywhere else."""
    import json, statistics
    fam = {}
    for st in studies:
        for k, m in st.load("measures.json")["measures"].items():
            fam.setdefault(k, []).append(m["value"])
    groups = {}
    for k, v in fam.items():
        if len(v) < 3:
            continue
        f = _family(k)
        sd = statistics.stdev(v)
        groups.setdefault(f, []).append((sd, sd / statistics.fmean(v) if statistics.fmean(v) else 0, len(v)))
    floor = {}
    for f, rows in groups.items():
        floor[f] = {"sd_abs": round(math.sqrt(sum(r[0] ** 2 for r in rows) / len(rows)), 3),
                    "cv": round(math.sqrt(sum(r[1] ** 2 for r in rows) / len(rows)), 4), "measures": len(rows),
                    "scans_min": min(r[2] for r in rows)}
    json.dump({"what": "scan-to-scan floor from several scans of one person", "scans": len(studies), "floor": floor},
              open(out_path, "w"), indent=1, sort_keys=True)
    return floor


def _family(name):
    for f in ("height_vertebra", "height_disc", "volume_vertebra", "volume_disc", "volume_spinal", "cord_area", "volume_", "height_", "curve"):
        if name.startswith(f):
            return f
    return "other"


def _floor_for(name, value):
    import json, os
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "calibration.json")
    if not os.path.isfile(p):
        return 0.0, False
    f = json.load(open(p)).get("floor", {}).get(_family(name))
    if not f:
        return 0.0, True
    return (f["sd_abs"] if name.startswith(("height_", "curve")) else f["cv"] * abs(value)), True
