# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace import: a DICOM folder or CD (first choice), NIfTI, or plain pictures with a known scale.

Everything stays on the user's own computer. Names are stripped: the study folder keeps only the
image, its geometry, and a short whitelist of non-identifying scan facts. The original is only read.
"""
import hashlib, io, json, os, re, zipfile
import numpy as np
import nibabel as nib

KEEP_TAGS = ["Modality", "StudyDate", "MagneticFieldStrength", "SliceThickness", "RepetitionTime", "EchoTime"]  # no names, ids, dates, sites


def _files(path):
    """-> [(name, getter)] for a folder, a CD mount, or a ZIP. Nothing is unpacked."""
    if os.path.isdir(path):
        for d, _, names in os.walk(path):
            for n in sorted(names):
                p = os.path.join(d, n)
                yield p, (lambda p=p: open(p, "rb").read())
    else:
        z = zipfile.ZipFile(path)
        for i in z.infolist():
            if not i.is_dir() and "__MACOSX" not in i.filename:
                yield i.filename, (lambda i=i: z.read(i))


def detect(path):
    low = path.lower()
    if low.endswith((".nii", ".nii.gz")):
        return "nifti"
    if os.path.isdir(path) or low.endswith(".zip"):
        names = [n.lower() for n, _ in _files(path)]
        if any(n.endswith(".dcm") or n.endswith("dicomdir") for n in names):
            return "dicom"
        if any(n.endswith((".nii", ".nii.gz")) for n in names):
            return "nifti-in-folder"
        if any(n.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff")) for n in names):
            return "pictures"
        # CDs often have DICOM files without extension
        return "dicom"
    raise ValueError("ACE does not know this input. Use a DICOM folder or CD, a NIfTI file, or a folder of pictures.")


def read_dicom(path, series=None):
    import pydicom
    groups = {}
    for name, get in _files(path):
        low = name.lower()
        if low.endswith(("dicomdir", ".txt", ".xml", ".jpg", ".html", ".exe", ".dll", ".inf")):
            continue
        try:
            d = pydicom.dcmread(io.BytesIO(get()), force=False)
            _ = d.SeriesInstanceUID, d.pixel_array.shape
        except Exception:
            continue
        groups.setdefault(str(d.SeriesInstanceUID), []).append(d)
    if not groups:
        raise ValueError("no readable DICOM images found")
    ordered = sorted(groups, key=lambda k: -len(groups[k]))
    key = ordered[series] if series is not None else ordered[0]
    ds = groups[key]
    first = ds[0]
    if all(hasattr(d, "ImagePositionPatient") for d in ds) and hasattr(first, "ImageOrientationPatient"):
        iop = np.array(first.ImageOrientationPatient, float)
        row, col = iop[:3], iop[3:]
        nrm = np.cross(row, col)
        ds.sort(key=lambda d: float(np.dot(np.array(d.ImagePositionPatient, float), nrm)))
        pos0 = np.array(ds[0].ImagePositionPatient, float)
        if len(ds) > 1:
            step = (np.array(ds[-1].ImagePositionPatient, float) - pos0) / (len(ds) - 1)
        else:
            step = nrm * float(getattr(first, "SliceThickness", 1.0))
        ps = [float(v) for v in first.PixelSpacing]   # [row spacing (between rows), col spacing]
        A = np.eye(4)
        A[:3, 0] = row * ps[1]
        A[:3, 1] = col * ps[0]
        A[:3, 2] = step
        A[:3, 3] = pos0
        lps2ras = np.diag([-1, -1, 1, 1])
        A = lps2ras @ A
        spacing_known = True
    else:  # no geometry in the files: unknown scale
        ps = [float(v) for v in getattr(first, "PixelSpacing", [1, 1])]
        A = np.diag([ps[1], ps[0], float(getattr(first, "SliceThickness", 1.0)), 1])
        spacing_known = hasattr(first, "PixelSpacing")
    arr = np.stack([d.pixel_array.astype(np.float32) * float(getattr(d, "RescaleSlope", 1)) +
                    float(getattr(d, "RescaleIntercept", 0)) for d in ds], axis=-1)  # (cols, rows... fixed below)
    arr = np.transpose(arr, (1, 0, 2))  # pixel_array is [row, col]; voxel axes are (col, row, slice)
    facts = {}
    for t in KEEP_TAGS:
        if hasattr(first, t):
            try:
                facts[t] = float(getattr(first, t)) if t != "Modality" else str(getattr(first, t))
            except Exception:
                pass
    return arr, A, facts, spacing_known, {"series_found": len(groups), "series_used_slices": len(ds)}


def read_nifti(path):
    if os.path.isdir(path) or path.lower().endswith(".zip"):
        cand = [(n, g) for n, g in _files(path) if n.lower().endswith((".nii", ".nii.gz"))]
        name, get = cand[0]
        suffix = ".nii.gz" if name.lower().endswith(".gz") else ".nii"
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = os.path.join(td, "in" + suffix)
            open(tmp, "wb").write(get())
            img = nib.load(tmp)
            arr = np.asarray(img.dataobj).astype(np.float32)
            return arr, img.affine, {}, True, {}
    img = nib.load(path)
    return np.asarray(img.dataobj).astype(np.float32), img.affine, {}, True, {}


def read_pictures(path, spacing, slice_spacing):
    from PIL import Image
    if not spacing:
        raise ValueError("pictures have no scale: give --spacing MM (size of one pixel in mm) and --slice-spacing MM")
    names = sorted([(n, g) for n, g in _files(path) if n.lower().endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff"))],
                   key=lambda t: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", t[0])])
    sl = [np.asarray(Image.open(io.BytesIO(g())).convert("L"), dtype=np.float32) for _, g in names]
    arr = np.transpose(np.stack(sl, -1), (1, 0, 2))
    A = np.diag([spacing, spacing, slice_spacing or spacing, 1.0])
    return arr, A, {}, True, {"pictures": len(sl)}


def import_study(study, path, spacing=None, slice_spacing=None, series=None, profile=None, date=None, scan_type=None, position=None):
    kind = detect(path)
    if kind == "dicom":
        arr, A, facts, known, extra = read_dicom(path, series)
    elif kind in ("nifti", "nifti-in-folder"):
        arr, A, facts, known, extra = read_nifti(path)
    else:
        arr, A, facts, known, extra = read_pictures(path, spacing, slice_spacing)
        facts["scale_given_by_user"] = True
    img = nib.Nifti1Image(arr, A)
    img.set_qform(A, 1); img.set_sform(A, 1)
    nib.save(img, study.path("volume.nii.gz"))
    vox = [float(np.linalg.norm(A[:3, i])) for i in range(3)]
    date = date or str(facts.pop("StudyDate", "") or "")
    if re.fullmatch(r"\d{8}", date):
        date = "%s-%s-%s" % (date[:4], date[4:6], date[6:])
    facts.pop("StudyDate", None)
    if not scan_type:
        scan_type = {"MR": "MRI", "CT": "CT", "CR": "XRAY", "DX": "XRAY"}.get(str(facts.get("Modality", "")), "MRI")
    anon = hashlib.sha256(os.urandom(16)).hexdigest()[:8]
    info = {"study_id": "study-" + anon, "source_kind": kind, "shape": list(arr.shape),
            "voxel_mm": [round(v, 4) for v in vox], "axcodes": "".join(nib.aff2axcodes(A)),
            "scale_is_real": bool(known), "scan_facts": facts, "scan_date": date or "", "scan_type": scan_type.upper(),
            "position": position or ("lying" if scan_type.upper() in ("MRI", "CT") else "unknown"), "names_stripped": True, **extra}
    study.save("study.json", info)
    prof = {k: v for k, v in (profile or {}).items() if k in ("sex", "age", "height_cm") and v is not None}
    if prof:
        study.save("profile.json", prof)  # typed by the user for matching; stays in this folder
    return info
