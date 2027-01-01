# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace model: one mesh per part, with how sure ACE is: clear, less sure, guess.

How sure comes from the mask itself, never from a hidden score:
  clear      one solid piece, big enough, not cut off by the edge of the scan, (and the other tool agrees if two ran)
  less sure  in several pieces, or touches the edge of the scan, or small, or the two tools only partly agree
  guess      tiny, or the two tools disagree, or more than half of it lies in pieces apart from the main one
Mesh format (docs/MESH-FORMAT.md): {"name","group","sure","sure_why","verts":[[x,y,z]...mm, right-anterior-superior],"faces":[[a,b,c]...]}
"""
import json, os
import numpy as np
import nibabel as nib
from scipy import ndimage as ndi
from skimage import measure

MIN_CLEAR_VOXELS = 400
MIN_ANY_VOXELS = 40
MAX_FACES = 12000


def _group(name):
    n = name.lower()
    for key, g in (("vertebra", "bone"), ("sacrum", "bone"), ("disc", "disc"), ("cord", "nerve"), ("canal", "nerve"),
                   ("muscle", "muscle"), ("psoas", "muscle"), ("autochthon", "muscle")):
        if key in n:
            return g
    return "other"


def _dice(a, b):
    s = a.sum() + b.sum()
    return 2.0 * np.logical_and(a, b).sum() / s if s else 1.0


def sureness(mask, other_masks=()):
    n = int(mask.sum())
    lab, k = ndi.label(mask)
    sizes = np.bincount(lab.ravel())[1:] if k else np.array([0])
    main = int(sizes.max()) if k else 0
    apart = 1 - main / n if n else 1.0
    idx = np.argwhere(mask)
    touches = bool(n) and any(idx[:, d].min() == 0 or idx[:, d].max() == mask.shape[d] - 1 for d in range(3))
    why = []
    level = "clear"
    if n < MIN_ANY_VOXELS or apart > 0.5:
        level = "guess"; why.append("tiny or mostly in separate pieces")
    else:
        if k > 1 and apart > 0.02:
            level = "less sure"; why.append("%d pieces" % k)
        if touches:
            level = "less sure"; why.append("cut off by the edge of the scan")
        if n < MIN_CLEAR_VOXELS:
            level = "less sure"; why.append("small")
    for o in other_masks:
        d = _dice(mask, o)
        if d < 0.5:
            level = "guess"; why.append("tools disagree (overlap %.2f)" % d)
        elif d < 0.8 and level == "clear":
            level = "less sure"; why.append("tools partly agree (overlap %.2f)" % d)
    return level, "; ".join(why) or "one solid piece, whole, inside the scan"


def watertight(faces):
    """closed surface: every edge is shared by exactly two faces (needed for filled cut faces later)"""
    f = np.asarray(faces)
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, counts = np.unique(e, axis=0, return_counts=True)
    return bool((counts == 2).all())


def build_meshes(study, only=None):
    vol = nib.load(study.path("volume.nii.gz"))
    A = vol.affine
    mdir = study.path("masks", "x")[:-1]
    PRIORITY = ["totalspineseg", "musclemap", "totalsegmentator-mr"]
    plugins = sorted((f[:-7] for f in os.listdir(mdir) if f.endswith(".nii.gz")),
                     key=lambda n: (PRIORITY.index(n) if n in PRIORITY else len(PRIORITY), n))
    data = {}
    for p in plugins:
        a = np.asarray(nib.load(os.path.join(mdir, p + ".nii.gz")).dataobj).astype(np.int16)
        names = study.load("masks/%s.json" % p)["labels"]
        data[p] = (a, {int(k): v for k, v in names.items()})
    # same part name found by two tools -> compare them
    by_name = {}
    for p, (a, names) in data.items():
        for v, nm in names.items():
            by_name.setdefault(nm, []).append((p, v))
    parts, report = [], {"clear": 0, "less sure": 0, "guess": 0}
    for nm, srcs in sorted(by_name.items()):
        if only and nm not in only:
            continue
        p, v = srcs[0]
        mask = data[p][0] == v
        others = [data[q][0] == w for q, w in srcs[1:]]
        level, why = sureness(mask, others)
        step = 1
        while True:
            try:
                verts, faces, _, _ = measure.marching_cubes(np.pad(mask, 1).astype(np.uint8), 0.5, step_size=step)
            except Exception:
                verts = None
                break
            if len(faces) <= MAX_FACES or step >= 6:
                break
            step += 1
        if verts is None or len(faces) == 0:
            continue
        verts = verts - 1.0  # undo padding
        tight = watertight(faces)
        ras = nib.affines.apply_affine(A, verts)
        idx = np.argwhere(mask)
        info = study.load("study.json", {})
        card = study.load("masks/%s.json" % p)["plugin"]
        source = {"study": info.get("study_id", ""), "series": info.get("source_kind", ""), "scan_type": info.get("scan_type", ""),
                  "scan_date": info.get("scan_date", ""), "voxel_range": [[int(idx[:, d].min()), int(idx[:, d].max())] for d in range(3)],
                  "tool": p, "tool_version": card.get("version", ""), "tool_licence": [card.get("license_code", ""), card.get("license_weights", "")],
                  "scale": "read from the file" if info.get("scale_is_real", False) else "fitted, not read from a file",
                  "other_tools_agree": [q for q, w in srcs[1:]], "outline_per_slice": "masks/%s.nii.gz, label %d" % (p, v)}
        parts.append({"name": nm, "source": source, "group": _group(nm), "tool": p, "sure": level, "sure_why": why, "watertight": tight,
                      "voxels": int(mask.sum()), "verts": np.round(ras, 1).tolist(), "faces": faces.tolist()})
        report[level] += 1
    study.save("meshes.json", {"unit": "mm", "axes": "RAS", "parts": parts,
                               "watertight": {"yes": sum(p["watertight"] for p in parts), "no": [p["name"] for p in parts if not p["watertight"]]}})
    return report, len(parts)
