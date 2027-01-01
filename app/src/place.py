#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
"""place.py: put a person's scans in their true place on the standard body. For education only. Not medical advice.

After intake (ace.py) the slices stand in scanner mm. This step, per study:
  1. builds a 3D volume from the ORIGINAL DICOM files of every real stack (not localizers),
  2. runs a published tool for landmarks (TotalSegmentator: CT task 'total', MR task 'total_mr'),
  3. takes the centre of each landmark part and matches it to the same part of the standard body (std.json),
  4. fits ONE rigid move (turn + shift, no stretching) and moves every slice of the study with it.
It is checked before it is used: too few landmarks, landmarks in a line, a turn that is not plausible, or a
leave-one-out error above the limit => the study is NOT placed, says why, and is left alone.
Frame: contract frame of the viewer = DICOM patient LPS (x left, y back, z up), origin at the C3 centre, same as std.json.
Usage: place.py OUT_FOLDER --viewer VIEWER_FOLDER [--quality fast|full] [--max-error-mm 35]
       place.py --fit-selftest      (the fit alone, known pose, no tool needed)
"""
import argparse, json, math, os, re, shutil, sys, tempfile

NTH = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth"]
NOTE = "For education only. Not medical advice. One rigid move per study; the standard body is not this person, so the error includes real differences of body size and shape."
MIN_LANDMARKS, MIN_SPREAD_MM, MAX_TURN_DEG, MIN_VOXELS = 4, 25.0, 45.0, 60


# ------------------------------------------------------------------ small maths (numpy only)
def np_():
    import numpy
    return numpy


def kabsch(P, Q):
    """Rigid move R,t (no stretching, no mirror) so that R@p + t is nearest q. P, Q: n x 3."""
    np = np_()
    P, Q = np.asarray(P, float), np.asarray(Q, float)
    pc, qc = P.mean(0), Q.mean(0)
    U, _, Vt = np.linalg.svd((P - pc).T @ (Q - qc))
    d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    R = Vt.T @ np.diag([1, 1, d]) @ U.T
    return R, qc - R @ pc


def turn_deg(R):
    np = np_()
    return math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2))))


def fit(scan_pts, std_pts, max_loo_mm=35.0):
    """-> dict(status, reason, R, t, used (indices), resid, loo, rms, loo_mean, loo_max, turn_deg).
    Drops landmarks that disagree (more than 2.5 x the median, at least 25 mm), then judges the rest."""
    np = np_()
    P, Q = np.asarray(scan_pts, float), np.asarray(std_pts, float)
    n = len(P)
    out = {"status": "not placed", "reason": "", "used": [], "resid": [], "loo": [], "landmarks_found": n}
    if n < MIN_LANDMARKS:
        out["reason"] = "only %d landmark part(s) found in the scan, %d are needed" % (n, MIN_LANDMARKS)
        return out
    keep = list(range(n))
    while True:
        R, t = kabsch(P[keep], Q[keep])
        r = np.linalg.norm((P[keep] @ R.T + t) - Q[keep], axis=1)
        limit = max(25.0, 2.5 * float(np.median(r)))
        bad = [keep[i] for i in range(len(keep)) if r[i] > limit]
        if not bad or len(keep) - 1 < MIN_LANDMARKS:
            break
        worst = max(range(len(keep)), key=lambda i: r[i])
        keep.pop(worst)
    out["used"] = keep
    if len(keep) < MIN_LANDMARKS:
        out["reason"] = "after leaving out landmarks that disagree, fewer than %d are left" % MIN_LANDMARKS
        return out
    Pk = P[keep] - P[keep].mean(0)
    sv = np.linalg.svd(Pk, compute_uv=False)
    spread = float(sv[1] / math.sqrt(len(keep)))                    # spread across the second axis, mm
    if spread < MIN_SPREAD_MM:
        out["reason"] = "the landmarks lie almost in a line (%.0f mm across); a turn about that line cannot be known" % spread
        return out
    R, t = kabsch(P[keep], Q[keep])
    resid = np.linalg.norm((P[keep] @ R.T + t) - Q[keep], axis=1)
    loo = []
    for i in range(len(keep)):
        rest = [k for j, k in enumerate(keep) if j != i]
        Ri, ti = kabsch(P[rest], Q[rest])
        loo.append(float(np.linalg.norm(P[keep[i]] @ Ri.T + ti - Q[keep[i]])))
    ang = turn_deg(R)
    out.update(R=R, t=t, resid=[float(x) for x in resid], loo=loo, rms=float(math.sqrt((resid ** 2).mean())),
               loo_mean=float(np.mean(loo)), loo_max=float(np.max(loo)), turn_deg=ang, spread_mm=spread,
               size_ratio=float(np.linalg.norm(Pk, axis=1).mean() / (np.linalg.norm(Q[keep] - Q[keep].mean(0), axis=1).mean() or 1)))
    if ang > MAX_TURN_DEG:
        out["reason"] = "the fit would turn the body %.0f degrees, which DICOM patient axes do not allow" % ang
    elif out["loo_mean"] > max_loo_mm:
        out["reason"] = "landmarks do not agree with the standard body: leave-one-out error %.0f mm is above %.0f mm" % (out["loo_mean"], max_loo_mm)
    else:
        out["status"] = "placed"
    return out


# ------------------------------------------------------------------ the standard body's landmark parts
def std_parts(viewer):
    base = os.environ.get("ACE_MATERIALS") or os.path.join(os.path.expanduser("~"), "ACE", "materials")
    with open(os.path.join(base, "built", "std", "std.json"), encoding="utf-8") as f:
        parts = json.load(f)["parts"]
    plain = lambda s: re.sub(r"[^a-z]+", " ", s.lower()).strip()
    return {plain(p["label"]): p for p in parts}, plain


def std_for(name, table):
    """TotalSegmentator class name -> (std part id, label, centre in contract mm: x left, y back, z up) or None."""
    n = name.lower()
    m = re.search(r"(?:^|_)(left|right)(?:_|$)", n)
    side = m.group(1) if m else ""
    base = re.sub(r"(^|_)(left|right)(?=_|$)", "", n).strip("_")
    S = side + " " if side else ""
    key = None
    m = re.fullmatch(r"vertebrae_([ctl])(\d+)", base)
    if m and int(m.group(2)) < len(NTH):
        key = "%s %s vertebra" % (NTH[int(m.group(2))], {"c": "cervical", "t": "thoracic", "l": "lumbar"}[m.group(1)])
    elif base in ("kidney", "femur", "humerus", "scapula", "tibia", "fibula", "patella"):
        key = S + base
    elif base == "clavicula":
        key = S + "clavicle"
    elif base == "hip":
        key = S + "hip bone"
    elif base in ("spleen", "stomach", "sacrum", "gallbladder", "urinary_bladder", "prostate"):
        key = base.replace("_", " ")
    p = table.get(key) if key else None
    if not p or not p.get("centre"):
        return None
    c = p["centre"]                                               # std.json is in app axes (x left, y up, z front)
    return p["id"], p["label"], [c[0], -c[2], c[1]]                 # -> contract axes (x left, y back, z up)


# ------------------------------------------------------------------ volume from original DICOM
def build_volume(files):
    """DICOM files of ONE stack -> (data[i,j,k], affine in RAS for nibabel, modality). Raises ValueError with plain words."""
    np = np_()
    import pydicom
    rows = []
    for f in files:
        ds = pydicom.dcmread(f, force=True)
        ipp, iop, ps = (getattr(ds, a, None) for a in ("ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing"))
        if ipp is None or iop is None or ps is None:
            raise ValueError("a slice has no place or pixel size in its header")
        try:
            arr = ds.pixel_array.astype(np.float32)
        except Exception:
            raise ValueError("the pixels are in a format this computer cannot decode")
        if arr.ndim != 2:
            raise ValueError("multi-frame or colour pictures are not used for placing")
        arr = arr * float(getattr(ds, "RescaleSlope", 1) or 1) + float(getattr(ds, "RescaleIntercept", 0) or 0)
        rows.append((np.array([float(x) for x in ipp]), [float(x) for x in iop], [float(x) for x in ps], arr, str(getattr(ds, "Modality", ""))))
    iop, ps = rows[0][1], rows[0][2]
    r_, c_ = np.array(iop[:3]), np.array(iop[3:])
    nrm = np.cross(r_, c_)
    if any(max(abs(np.array(x[1]) - np.array(iop))) > 1e-3 or x[3].shape != rows[0][3].shape for x in rows):
        raise ValueError("slices of this series do not share one orientation and size")
    rows.sort(key=lambda x: float(x[0] @ nrm))
    z = np.array([float(x[0] @ nrm) for x in rows])
    if len(z) < 8:
        raise ValueError("fewer than 8 slices")
    dz = np.diff(z)
    if dz.min() <= 1e-3 or (dz.max() - dz.min()) > 0.1 * dz.mean():
        raise ValueError("the slices are not evenly spaced (spacing %.1f to %.1f mm)" % (dz.min(), dz.max()))
    data = np.stack([x[3].T for x in rows], axis=2)                   # [col, row, slice]
    step = (rows[-1][0] - rows[0][0]) / (len(rows) - 1)
    aff = np.eye(4)
    aff[:3, 0], aff[:3, 1], aff[:3, 2], aff[:3, 3] = r_ * ps[1], c_ * ps[0], step, rows[0][0]
    flip = np.diag([-1, -1, 1, 1.0])                                  # LPS -> RAS for nibabel
    return data, flip @ aff, rows[0][4]


def run_totalsegmentator(nii_path, task, quality, workdir):
    """-> (label map array, affine, {id: name}). The published tool, run in this process (spawned workers die on Windows)."""
    import nibabel as nib
    import torch
    if os.name == "nt" or sys.platform == "darwin":
        from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor

        def inproc(self, lists, segs, ofiles, npp):
            from nnunetv2.preprocessing.preprocessors.default_preprocessor import skip_seg_kwargs
            pre = self.configuration_manager.preprocessor_class(verbose=False)
            kw = skip_seg_kwargs(pre.run_case)
            for i, l in enumerate(lists):
                d, _, props = pre.run_case(l, segs[i] if segs else None, self.plans_manager, self.configuration_manager, self.dataset_json, **kw)
                yield {"data": torch.from_numpy(d).to(dtype=torch.float32, memory_format=torch.contiguous_format),
                       "data_properties": props, "ofile": ofiles[i] if ofiles else None}
        nnUNetPredictor._internal_get_data_iterator_from_lists_of_filenames = inproc
    from totalsegmentator.python_api import totalsegmentator
    from totalsegmentator.map_to_binary import class_map
    out = os.path.join(workdir, "seg.nii.gz")
    totalsegmentator(nii_path, out, ml=True, task=task, fast=(quality == "fast"), device="gpu" if torch.cuda.is_available() else "cpu",
                     quiet=True, nr_thr_resamp=1, nr_thr_saving=1)
    img = nib.load(out)
    return img.get_fdata().astype("int16"), img.affine, class_map[task]


def landmarks_from_labels(lab, aff, names, table):
    """-> list of {tool, id, label, scan_mm (LPS), std_mm}. Parts that touch the edge of the picture are left out (cut off, centre is wrong)."""
    np = np_()
    out, skipped = [], []
    for k, name in names.items():
        sel = lab == k
        cnt = int(sel.sum())
        if cnt == 0:
            continue
        hit = std_for(name, table)
        if not hit:
            continue
        idx = np.argwhere(sel)
        lo, hi = idx.min(0), idx.max(0)
        if (lo == 0).any() or any(hi[a] == lab.shape[a] - 1 for a in range(3)):
            skipped.append("%s (touches the edge of the scan)" % name)
            continue
        if cnt < MIN_VOXELS:
            skipped.append("%s (only %d voxels)" % (name, cnt))
            continue
        mid = (lo + hi) / 2.0                                         # box centre, the same kind of centre std.json holds
        ras = aff @ np.append(mid, 1)
        out.append({"tool": name, "id": hit[0], "label": hit[1], "scan_mm": [float(-ras[0]), float(-ras[1]), float(ras[2])], "std_mm": [float(v) for v in hit[2]]})
    return out, skipped


# ------------------------------------------------------------------ the whole step
def say(out, step, total, note, stuck=""):
    line = "PLACE %d of %d: %s%s" % (step, total, note, ("  STUCK: " + stuck) if stuck else "")
    print(line, flush=True)


def apply_move(scan, R, t):
    np = np_()
    for s in scan["slices"]:
        s["origin"] = [round(float(x), 4) for x in R @ np.array(s["origin"]) + t]
        s["u"] = [round(float(x), 6) for x in R @ np.array(s["u"])]
        s["v"] = [round(float(x), 6) for x in R @ np.array(s["v"])]


def place_folder(out, viewer, quality="fast", max_error_mm=35.0, runner=None):
    """Reads out/person/scans.json and out/originals/, writes out/person/placement.json and moves the scans of placed studies.
    runner(nii_path, task, quality, workdir) -> (labels, affine, names) can be replaced (tests)."""
    runner = runner or run_totalsegmentator
    person = os.path.join(out, "person")
    sj = os.path.join(person, "scans.json")
    with open(sj, encoding="utf-8") as f:
        doc = json.load(f)
    if not os.path.exists(os.path.join(person, "scans.scanner.json")):
        shutil.copyfile(sj, os.path.join(person, "scans.scanner.json"))      # the scanner-mm version, kept
    else:
        with open(os.path.join(person, "scans.scanner.json"), encoding="utf-8") as f:
            doc = json.load(f)                                               # always start again from scanner mm
    studies = {}
    for sc in doc.get("scans", []):
        studies.setdefault(sc.get("study", "st01"), []).append(sc)
    results = []
    try:
        table, _ = std_parts(viewer)
    except Exception as e:
        table = None
        why_table = "the standard body (std/std.json) is not found: %s" % type(e).__name__
    for si, (study, scans) in enumerate(studies.items(), 1):
        rec = {"study": study, "status": "not placed", "reason": "", "series": [s["series"] for s in scans]}
        say(out, si, len(studies), "study %s, %d series" % (study, len(scans)))
        try:
            if table is None:
                raise RuntimeError(why_table)
            marks, skipped, tried = [], [], []
            for sc in scans:
                if sc.get("reference"):
                    tried.append("%s: localizer, not used" % sc["label"])
                    continue
                folder = os.path.join(out, "originals", sc["series"])
                files = sorted(os.path.join(folder, n) for n in os.listdir(folder)) if os.path.isdir(folder) else []
                try:
                    data, aff, mod = build_volume(files)
                except ValueError as e:
                    tried.append("%s: %s" % (sc["label"], e))
                    continue
                task = "total" if mod == "CT" else "total_mr" if mod == "MR" else None
                if not task:
                    tried.append("%s: %s is not a CT or MR" % (sc["label"], mod or "unknown modality"))
                    continue
                import nibabel as nib
                with tempfile.TemporaryDirectory(prefix="place-") as w:
                    nii = os.path.join(w, "in.nii.gz")
                    nib.save(nib.Nifti1Image(data.astype("float32"), aff), nii)
                    say(out, si, len(studies), "looking for landmarks in %s (%s, %d slices)" % (sc["label"], task, data.shape[2]))
                    lab, laff, names = runner(nii, task, quality, w)
                m, sk = landmarks_from_labels(lab, laff, names, table)
                marks += m
                skipped += sk
                tried.append("%s: %d landmark parts" % (sc["label"], len(m)))
            rec["series_notes"], rec["left_out"] = tried, skipped
            if not marks:
                raise RuntimeError("no stack with enough slices to find landmarks (%s)" % "; ".join(tried))
            # a part found in two stacks counts once (the first), so one body part never weighs double
            seen, uniq = set(), []
            for m in marks:
                if m["id"] not in seen:
                    seen.add(m["id"]); uniq.append(m)
            r = fit([m["scan_mm"] for m in uniq], [m["std_mm"] for m in uniq], max_error_mm)
            rec.update(landmarks_found=len(uniq), status=r["status"], reason=r["reason"])
            if "R" in r:
                used = r["used"]
                rec.update(rms_mm=round(r["rms"], 1), loo_mean_mm=round(r["loo_mean"], 1), loo_max_mm=round(r["loo_max"], 1),
                           turn_deg=round(r["turn_deg"], 1), size_ratio=round(r["size_ratio"], 2),
                           move={"R": [[round(float(x), 6) for x in row] for row in r["R"]], "t": [round(float(x), 2) for x in r["t"]]},
                           landmarks=[dict(uniq[k], resid_mm=round(r["resid"][j], 1), loo_mm=round(r["loo"][j], 1)) for j, k in enumerate(used)],
                           left_out_disagree=[uniq[k]["label"] for k in range(len(uniq)) if k not in used])
            if r["status"] == "placed":
                for sc in scans:
                    apply_move(sc, r["R"], r["t"])
                    sc["placed"] = True
        except Exception as e:                                           # a study that cannot be placed says why and stays alone
            rec["reason"] = rec["reason"] or "%s" % e
            rec["status"] = "not placed"
        if rec["status"] != "placed":
            for sc in scans:
                sc["unplaced"] = rec["reason"]
        results.append(rec)
    doc["frame"] = "body frame of the standard (x left, y back, z up, origin at the C3 centre); studies that could not be placed are marked unplaced and left in scanner mm"
    with open(sj, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    placement = {"version": 1, "note": NOTE, "tool": "TotalSegmentator (total / total_mr, %s)" % quality, "max_error_mm": max_error_mm,
                 "studies": results,
                 "all_placed": bool(results) and all(r["status"] == "placed" for r in results)}
    with open(os.path.join(person, "placement.json"), "w", encoding="utf-8") as f:
        json.dump(placement, f, indent=1)
    for r in results:
        if r["status"] == "placed":
            say(out, len(results), len(results), "study %s placed on the standard body: error %.0f mm (leave-one-out, %d landmarks). %s" % (r["study"], r["loo_mean_mm"], len(r["landmarks"]), "Not medical advice."))
        else:
            say(out, len(results), len(results), "study %s NOT placed: %s" % (r["study"], r["reason"]))
    return placement


def tool_ready():
    """-> '' if the published tools are here, else one plain line saying what to install."""
    try:
        import nibabel, numpy, pydicom, torch, totalsegmentator, nnunetv2  # noqa: F401
        return ""
    except ImportError as e:
        return "Placing needs TotalSegmentator (not found: %s). Install it once with: pip install TotalSegmentator (about 2 GB with PyTorch). The scans stay unplaced until then." % e.name


def selftest():
    """The fit alone: known pose, centres scattered like real segmentation centres. -> list of (case, mm error)."""
    np = np_()
    rng = np.random.default_rng(7)
    table_pts = np.array([[62, -393, 17], [-58, -412, 25], [85, -344, 31], [0, -388, 6], [0, -416, 12], [0, -356, 0], [92, -830, 18], [-90, -830, 18], [75, -577, 6], [-74, -577, 7]], float)
    res = []
    for case, (ax, ang, shift, jit) in enumerate([((0, 0, 1), 8, (15, -20, 40), 3), ((1, 0, 0), -12, (-30, 25, -60), 5), ((0, 1, 0), 15, (5, 5, 5), 8)]):
        ax = np.array(ax, float); th = math.radians(ang)
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        Rt = np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K
        scan = (table_pts - np.array(shift)) @ np.linalg.inv(Rt).T + rng.normal(0, jit, table_pts.shape)
        r = fit(scan, table_pts)
        # error of the recovered move against the true one, on points that were NOT landmarks (the whole body block)
        probe = rng.uniform(-100, 100, (200, 3)) + np.array([0, -400, 0])
        true = (probe - np.array(shift)) @ np.linalg.inv(Rt).T
        got = true @ r["R"].T + r["t"] if "R" in r else None
        err = float(np.linalg.norm(got - probe, axis=1).mean()) if got is not None else float("nan")
        res.append(("known pose %d: turn %d deg, scatter %d mm" % (case + 1, ang, jit), err, r["status"], r.get("loo_mean")))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(prog="place", description="Place scans on the standard body. For education only. Not medical advice.")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--viewer")
    ap.add_argument("--quality", default="fast", choices=["fast", "full"])
    ap.add_argument("--max-error-mm", type=float, default=35.0)
    ap.add_argument("--fit-selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.fit_selftest:
        for name, err, st, loo in selftest():
            print("%s -> %s, error on 200 body points %.1f mm, leave-one-out %.1f mm" % (name, st, err, loo or float("nan")))
        return 0
    if not a.out or not a.viewer:
        ap.error("give the intake folder and --viewer")
    miss = tool_ready()
    if miss:
        print("PLACE: " + miss, flush=True)
        # leave everything alone and say so
        person = os.path.join(a.out, "person")
        with open(os.path.join(person, "scans.json"), encoding="utf-8") as f:
            doc = json.load(f)
        for sc in doc.get("scans", []):
            sc["unplaced"] = miss
        with open(os.path.join(person, "scans.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1)
        with open(os.path.join(person, "placement.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "note": NOTE, "all_placed": False, "studies": [{"study": "all", "status": "not placed", "reason": miss}]}, f, indent=1)
        return 4
    p = place_folder(a.out, a.viewer, a.quality, a.max_error_mm)
    return 0 if p["all_placed"] else 4


if __name__ == "__main__":
    sys.exit(main())
