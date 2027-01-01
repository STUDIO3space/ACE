# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace segment: segmentation tools as plug-ins behind ONE interface.

A plug-in is a class with a name, version, license (code AND weights), and what it finds.
Plug-ins whose code and weights both allow open use are `default=True`. Plug-ins with a
non-commercial licence are `bundled=False, default=False`: ACE never ships or installs them;
the user installs them himself and turns them on with --plugin NAME --i-accept-license.

Add your own: put a .py file with a Plugin subclass in ~/.ace/plugins/ or register an entry
point in the group "ace.plugins".
"""
import importlib.util, json, os, shutil, subprocess, sys, tempfile
import numpy as np
import nibabel as nib


class Plugin:
    name = ""
    version = ""                # version of the tool the plug-in was written against
    license_code = ""
    license_weights = ""
    default = False             # runs when the user does not choose
    bundled = False             # ACE may ship it (never True for non-commercial licences)
    finds = ""                  # what it finds, in plain words
    modalities = ("MR",)
    source = ""                 # where to get it (and read its LICENSE)
    license_checked = ""        # date the licence was read at the source

    def available(self):
        """-> (True, '') or (False, 'how to install')"""
        raise NotImplementedError

    def run(self, volume_path, workdir):
        """Segment volume_path (NIfTI). Return (label_nifti_path, {int_label: 'name'}) on the SAME grid."""
        raise NotImplementedError

    def card(self):
        return {k: getattr(self, k) for k in ("name", "version", "license_code", "license_weights", "default",
                                              "bundled", "finds", "modalities", "source", "license_checked")}


def _find_exe(env_var, names):
    p = os.environ.get(env_var)
    if p and os.path.exists(p):
        return p
    for n in names:
        w = shutil.which(n)
        if w:
            return w
    return None


def _spine_names():
    n = {1: "spinal_cord", 2: "spinal_canal", 50: "sacrum"}
    for i in range(7): n[11 + i] = "vertebra_C%d" % (i + 1)
    for i in range(12): n[21 + i] = "vertebra_T%d" % (i + 1)
    for i in range(5): n[41 + i] = "vertebra_L%d" % (i + 1)
    discs = ("C2_C3 C3_C4 C4_C5 C5_C6 C6_C7 C7_T1 T1_T2 T2_T3 T3_T4 T4_T5 T5_T6 T6_T7 T7_T8 T8_T9 T9_T10 T10_T11 "
             "T11_T12 T12_L1 L1_L2 L2_L3 L3_L4 L4_L5 L5_S").split()
    vals = [63, 64, 65, 66, 67, 71] + list(range(72, 83)) + [91, 92, 93, 94, 95, 100]
    for v, s in zip(vals, discs): n[v] = "disc_" + s
    return n


class TotalSpineSeg(Plugin):
    name = "totalspineseg"
    version = "r20260730 (weights), package 20261119"
    license_code = "LGPL-3.0 (read in the package LICENSE file)"
    license_weights = "released with the code on GitHub; no separate weights licence is stated in its README: re-read before any commercial use"
    default = True
    bundled = False             # installed by the user's own pip/venv, never copied into ACE
    finds = "spinal cord, spinal canal, every vertebra C1 to L5 and sacrum, every disc, in MR"
    source = "https://github.com/neuropoly/totalspineseg"
    license_checked = "2026-12-26"

    def available(self):
        exe = _find_exe("ACE_TOTALSPINESEG", ["totalspineseg", "totalspineseg.exe"])
        return (bool(exe), "" if exe else "pip install totalspineseg (in its own environment) and put `totalspineseg` on PATH, or set ACE_TOTALSPINESEG")

    def run(self, volume_path, workdir):
        exe = _find_exe("ACE_TOTALSPINESEG", ["totalspineseg", "totalspineseg.exe"])
        out = os.path.join(workdir, "tss")
        with open(os.path.join(workdir, "tss.log"), "w") as log:
            subprocess.run([exe, volume_path, out], check=True, stdout=log, stderr=subprocess.STDOUT)
        base = os.path.basename(volume_path).replace(".nii.gz", "").replace(".nii", "")
        lab = os.path.join(out, "step2_output", base + ".nii.gz")
        if not os.path.isfile(lab):
            raise RuntimeError("totalspineseg ran but its step2 output was not found")
        return lab, _spine_names()


class TotalSegmentatorMR(Plugin):
    name = "totalsegmentator-mr"
    version = "2.18.0 (task total_mr)"
    license_code = "Apache-2.0"
    license_weights = "Apache-2.0 for task total_mr (its README lists it under 'openly available for any usage'); other tasks need a licence: not used"
    default = True
    finds = "50 whole-body structures in MR: organs, large muscles, bones, vessels"
    source = "https://github.com/wasserth/TotalSegmentator"
    license_checked = "2026-12-26"

    def available(self):
        exe = _find_exe("ACE_TOTALSEGMENTATOR", ["TotalSegmentator", "TotalSegmentator.exe"])
        return (bool(exe), "" if exe else "pip install TotalSegmentator, or set ACE_TOTALSEGMENTATOR")

    def run(self, volume_path, workdir):
        exe = _find_exe("ACE_TOTALSEGMENTATOR", ["TotalSegmentator", "TotalSegmentator.exe"])
        out = os.path.join(workdir, "ts.nii.gz")
        dev = "gpu" if _has_cuda() else "cpu"
        with open(os.path.join(workdir, "ts.log"), "w") as log:
            subprocess.run([exe, "-i", volume_path, "-o", out, "--task", "total_mr", "--ml", "--device", dev],
                           check=True, stdout=log, stderr=subprocess.STDOUT)
        # label numbers -> names: the class list of task total_mr, kept as a plain table (facts, not code) in data/
        tab = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "total_mr_classes.json")
        names = {int(k): v for k, v in json.load(open(tab, encoding="utf-8")).items()}
        return out, names


class MuscleMap(Plugin):
    name = "musclemap"
    version = "mm_segment, model from Zenodo (latest at run time)"
    license_code = "MIT"
    license_weights = "MIT (Zenodo records of the MuscleMap models list 'mit-license')"
    default = True
    finds = "muscles by region (whole body / abdomen / thigh ...), contrast-agnostic"
    source = "https://github.com/MuscleMap/MuscleMap"
    license_checked = "2026-12-26"

    def available(self):
        exe = _find_exe("ACE_MM_SEGMENT", ["mm_segment", "mm_segment.exe"])
        return (bool(exe), "" if exe else "install MuscleMap (see its README), or set ACE_MM_SEGMENT")

    def run(self, volume_path, workdir):
        exe = _find_exe("ACE_MM_SEGMENT", ["mm_segment", "mm_segment.exe"])
        region = os.environ.get("ACE_MM_REGION", "abdomen")
        out = os.path.join(workdir, "mm")
        with open(os.path.join(workdir, "mm.log"), "w") as log:
            subprocess.run([exe, "-i", volume_path, "-r", region, "-o", out], check=True, stdout=log, stderr=subprocess.STDOUT)
        lab = [os.path.join(out, f) for f in os.listdir(out) if f.endswith("dseg.nii.gz")][0]
        a = np.unique(np.asarray(nib.load(lab).dataobj).astype(int))
        return lab, {int(v): "muscle_%d" % v for v in a if v}   # label names come from the model's json: see docs/PLUGINS.md


class _NonCommercial(Plugin):
    default = False
    bundled = False
    needs_accept = True

    def available(self):
        return False, "not installed by ACE. Install it yourself from %s, read its licence, then set ACE_%s" % (
            self.source, self.name.upper().replace("-", "_"))


class NNInteractive(_NonCommercial):
    name = "nninteractive"
    version = "any"
    license_code = "Apache-2.0 (per the MRI survey, MODELS.md)"
    license_weights = "CC-BY-NC-SA-4.0, non-commercial: optional, you install it yourself"
    finds = "click-guided segmentation of any structure"
    source = "https://github.com/MIC-DKFZ/nnInteractive"
    license_checked = "2026-12-26 (from the MRI models survey, docs/MODELS.md; re-read at source before use)"


class NVSegmentCTMR(_NonCommercial):
    name = "nv-segment-ctmr"
    version = "any"
    license_code = "Apache-2.0 (per the MRI survey, MODELS.md)"
    license_weights = "NVIDIA OneWay Non-Commercial (academic research): optional, you install it yourself"
    finds = "CT and MR whole-body segmentation"
    source = "https://github.com/NVIDIA-Medtech/NV-Segment-CTMR"
    license_checked = "2026-12-26 (from the MRI models survey, docs/MODELS.md; re-read at source before use)"


class SpineNet(_NonCommercial):
    name = "spinenet"
    version = "any"
    license_code = "terms of access in its LICENCE.md; commercial use prohibited (SpineNetV2)"
    license_weights = "same terms: non-commercial. Optional, you install it yourself"
    finds = "lumbar vertebra and disc labelling and grading"
    source = "https://github.com/rwindsor1/SpineNet"
    license_checked = "2026-12-26 (from the MRI models survey, docs/MODELS.md; re-read at source before use)"


def _has_cuda():
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def registry():
    reg = {}
    for cls in (TotalSpineSeg, TotalSegmentatorMR, MuscleMap, NNInteractive, NVSegmentCTMR, SpineNet):
        reg[cls.name] = cls()
    home = os.path.join(os.path.expanduser("~"), ".ace", "plugins")
    if os.path.isdir(home):  # user's own plug-ins: any .py with Plugin subclasses
        for f in sorted(os.listdir(home)):
            if f.endswith(".py"):
                spec = importlib.util.spec_from_file_location("ace_user_" + f[:-3], os.path.join(home, f))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                for v in vars(mod).values():
                    if isinstance(v, type) and issubclass(v, Plugin) and v is not Plugin and v.name:
                        reg[v.name] = v()
    try:
        from importlib.metadata import entry_points
        eps = entry_points(group="ace.plugins") if sys.version_info >= (3, 10) else entry_points().get("ace.plugins", [])
        for ep in eps:
            p = ep.load()()
            reg[p.name] = p
    except Exception:
        pass
    return reg


def run_plugins(study, names=None, accept=False):
    """Run the chosen plug-ins (default: every available default one). Masks go to masks/<plugin>.nii.gz + .json"""
    reg = registry()
    chosen = [reg[n] for n in names] if names else [p for p in reg.values() if p.default]
    vol = study.path("volume.nii.gz")
    done, skipped = [], []
    for p in chosen:
        if getattr(p, "needs_accept", False) and not accept:
            skipped.append((p.name, "non-commercial licence: add --i-accept-license after reading it at " + p.source)); continue
        ok, how = p.available()
        if not ok:
            skipped.append((p.name, how)); continue
        with tempfile.TemporaryDirectory() as td:
            lab, names_map = p.run(vol, td)
            img = nib.load(lab)
            ref = nib.load(vol)
            a = np.asarray(img.dataobj).astype(np.int16)
            if a.shape != ref.shape or not np.allclose(img.affine, ref.affine, atol=1e-3):   # joint check: same size and same orientation/position
                raise RuntimeError("%s: its output grid differs from the input" % p.name)
            present = {int(v): nm for v, nm in names_map.items() if (a == v).any()} if names_map else \
                      {int(v): "label_%d" % v for v in np.unique(a) if v}
            keep = np.where(np.isin(a, list(present)), a, 0).astype(np.int16)
            nib.save(nib.Nifti1Image(keep, ref.affine), study.path("masks", p.name + ".nii.gz"))
            study.save("masks/%s.json" % p.name, {"plugin": p.card(), "settings": {"cuda_available": _has_cuda()}, "labels": {str(k): v for k, v in present.items()}})
            done.append((p.name, len(present)))
    return done, skipped
