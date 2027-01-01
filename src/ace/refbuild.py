# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""refbuild: the anatomical body reference the pipeline places on your scanned bones, built ON YOUR COMPUTER from the
official Z-Anatomy download. Nothing of the body is in this package. Needs Blender (free, blender.org) and numpy.

    ace materials get z-anatomy --yes
    ace materials build reference

Writes <materials>/built/reference/std_parts.pkl. It is built from Z-Anatomy, so it stays under Z-Anatomy's own license
(CC BY-SA 4.0 before 2027; read materials.json).
With the Human Reference Atlas female file also downloaded (ace materials get hra-female), a female reference is built too
(reference/female/std_parts.pkl); its female organs are under CC BY 4.0."""
import glob, os, pickle, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DUMP = os.path.join(HERE, "data", "zanatomy_dump.py")
# top collection of the Blender file -> the system name the pipeline knows (by the word it starts with)
CATS = (("skelet", "skeleton"), ("joint", "joints"), ("muscul", "muscles"), ("muscle", "muscles"), ("cardio", "cardiovascular"),
        ("nervous", "nervous"), ("lymph", "lymphoid"), ("viscer", "viscera"), ("splanch", "viscera"), ("integu", "skin"))
MAX_FACES = 6000      # per part: the placing step gets slow on the full shapes


def blender():
    for c in (os.environ.get("ACE_BLENDER"), shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender",
              *sorted(glob.glob(r"C:\Program Files\Blender Foundation\*\blender.exe"), reverse=True)):
        if c and os.path.exists(c):
            return c
    return None


def cat_of(collections):
    for name in collections:
        low = name.lower()
        if "insertion" in low or "region" in low or "reference" in low:      # where muscles attach, surface areas, guide lines: not parts
            return None
        for start, cat in CATS:
            if start in low:
                return cat
    return None


def norm(name):
    """'Femur.l' -> 'femur_L', 'Atlas (C1)' -> 'atlas_(c1)': the pipeline's part names"""
    side = ""
    m = re.search(r"\.([lr])(\.\d+)?$", name)
    if m:
        side, name = "_" + m.group(1).upper(), name[:m.start()]
    return re.sub(r"\s+", "_", name.strip().lower()) + side


def parts_from_dump(dump, say=print):
    out, seen, left = [], set(), 0
    for name in sorted(dump):
        collections, V, F = dump[name]
        cat, n = cat_of(collections), norm(name)
        if cat is None or n in seen:
            left += 1
            continue
        seen.add(n)
        V = V * 1000.0                      # metres -> mm, axes kept: x to the body's left, y back, z up
        if len(F) > MAX_FACES:
            try:
                import fast_simplification
                V, F = fast_simplification.simplify(V.astype("float64"), F.astype("int32"), target_reduction=1 - MAX_FACES / len(F))
            except ImportError:
                pass
        out.append(dict(id=len(out) + 1, name=n, cat=cat, orig=name, match="name", V=V.astype("float32"), F=F.astype("int32"), nv_orig=len(V)))
    say("parts: %d taken, %d left out (no system or a repeated name)" % (len(out), left))
    return out


# parts of the male body that a female reference must not have
MALE_ONLY = r"prostat|testi(s|cular)|penis|scrot|epididym|seminal|deferens|ejaculat|cremaster|spermatic|cavernos|spongios|glans|foreskin|prepuce|^urethra|pampiniform|ischiocavern|bulbospong|fundiform"
PELVIC = r"(?<!o)uter|ovar|fallopian|cervix|cervicovaginal|cervical_os|fibria|fimbria|vagina"      # "(?<!o)": not "outer cortex"
BREAST = r"areol|nipple|lactiferous|mammary"


def female_name(node):
    """'VH_F_left_ovary' -> 'ovary_L', 'VH_F_nipple_R' -> 'nipple_R'"""
    n = re.sub(r"^vh_f_", "", node.strip(), flags=re.I)
    m = re.match(r"(left|right)_(.+)$", n, re.I)
    side = ""
    if m:
        side, n = "_" + m.group(1)[0].upper(), m.group(2)
    elif re.search(r"_[LR]$", n):
        side, n = n[-2:], n[:-2]
    return n.lower() + side


def female(male, glb, say=print):
    """the female reference: the published whole body without the male-only parts, plus the female organs of the Human Reference
    Atlas set into it by the pelvis (lower organs) and the breastbone (breasts). Placement only; nothing is drawn or invented."""
    import numpy as np
    import trimesh
    from scipy.spatial import cKDTree
    scene = trimesh.load(glb, force="scene")
    hra = {}
    for node in scene.graph.nodes_geometry:
        T, geo = scene.graph[node]
        m = scene.geometry[geo]
        V = trimesh.transformations.transform_points(m.vertices, T) * 1000.0
        hra[female_name(node)] = (np.c_[V[:, 0], -V[:, 2], V[:, 1]], np.asarray(m.faces))      # y-up metres -> x left, y back, z up, mm
    std = [dict(p) for p in male if not re.search(MALE_ONLY, p["name"])]

    def length(V):                                   # the long extent of a long bone
        c = V - V.mean(0)
        axis = np.linalg.svd(c[:: max(1, len(c) // 4000)], full_matrices=False)[2][0]
        return float(np.ptp(c @ axis))

    # ONE size for all her organs, from the thigh bones (whole in both). The female file's hip is only the ilium: a size fitted on it shrinks.
    ratios = []
    for side in "LR":
        mine = [v for n, (v, _) in hra.items() if "femur" in n and n.endswith("_" + side)]
        theirs = [p["V"] for p in std if p["name"] == "femur_" + side]
        if mine and theirs:
            ratios.append(length(np.vstack(theirs).astype(float)) / length(np.vstack(mine)))
    if not ratios:
        raise ValueError("female reference: no thigh bones to take the size from")
    size = float(np.mean(ratios))

    def fit(mine, theirs, what):
        P = [v for n, (v, _) in hra.items() if re.search(mine, n)]
        Q = [p["V"] for p in std if re.search(theirs, p["name"])]
        if not P or not Q:
            raise ValueError("female reference: no %s to set the organs by" % what)
        P, Q = np.vstack(P), np.vstack(Q).astype(float)
        P = P[:: max(1, len(P) // 6000)]
        tree = cKDTree(Q)
        s, R, t = size, np.eye(3), Q.mean(0) - size * P.mean(0)
        for _ in range(40):
            d, j = tree.query(s * P @ R.T + t)
            keep = d <= np.quantile(d, 0.85)
            A, B = P[keep], Q[j[keep]]
            a, b = A - A.mean(0), B - B.mean(0)
            U, D, Vt = np.linalg.svd(b.T @ a / len(a))
            S = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
            R = U @ S @ Vt
            t = B.mean(0) - s * R @ A.mean(0)
        mm = float(np.median(tree.query(s * P @ R.T + t)[0]))
        say("female organs set by the %s: size %.2f, median distance %.1f mm" % (what, s, mm))
        return s, R, t

    pelvis = fit(r"^(ilium|sacrum)", r"^(hip_bone|sacrum)", "pelvis")
    chest = fit(r"^(sternum|manubrium)", r"^(?!.*sterno).*(sternum|manubrium)", "breastbone")
    have = {p["name"] for p in std}
    nid, added = max(p["id"] for p in std) + 1, 0
    for n in sorted(hra):
        T = pelvis if re.search(PELVIC, n) else chest if re.search(BREAST, n) else None
        if T is None or n in have:
            continue
        V, F = hra[n]
        if len(F) > MAX_FACES:
            try:
                import fast_simplification
                V, F = fast_simplification.simplify(V.astype("float64"), F.astype("int32"), target_reduction=1 - MAX_FACES / len(F))
            except ImportError:
                pass
        cat = "cardiovascular" if re.search(r"artery|vein", n) else "joints" if "ligament" in n else "viscera"
        V = (T[0] * V @ T[1].T + T[2]).astype("float32")
        std.append(dict(id=nid, name=n, cat=cat, orig=n, match="HRA female", V=V, F=F.astype("int32"), nv_orig=len(V)))
        nid, added = nid + 1, added + 1
    say("female reference: %d parts (%d female organ parts, %d male-only parts left out)" % (len(std), added, len(male) - (len(std) - added)))
    return std


def write_female(parts, root, say=print):
    glb = os.path.join(root, "hra", "3d-vh-f-united.glb")
    if not os.path.isfile(glb):
        say("No female reference built (male only). For it: ace materials get hra-female --yes, then run this again.")
        return
    out = os.path.join(root, "built", "reference", "female")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "std_parts.pkl.tmp"), "wb") as f:
        pickle.dump(female(parts, glb, say), f, protocol=4)
    os.replace(os.path.join(out, "std_parts.pkl.tmp"), os.path.join(out, "std_parts.pkl"))


def build(dest=None, say=print):
    from .materials import home
    root = dest or home()
    zpath = os.path.join(root, "z-anatomy", "Z-Anatomy.zip")
    if not os.path.isfile(zpath):
        say("Z-Anatomy is not here yet. Get it first: ace materials get z-anatomy --yes")
        return False
    exe = blender()
    if not exe:
        say("Blender is needed to read the Z-Anatomy file. Install it from https://www.blender.org/download/ "
            "(or set ACE_BLENDER to the program), then run this again.")
        return False
    out = os.path.join(root, "built", "reference")
    work = os.path.join(out, "work")
    os.makedirs(work, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        member = next(n for n in z.namelist() if n.endswith("Startup.blend"))
        blend = os.path.join(work, "Startup.blend")
        with z.open(member) as src, open(blend, "wb") as dst:
            shutil.copyfileobj(src, dst)
    pkl = os.path.join(work, "dump.pkl")
    say("reading the file with Blender (this can take 10 minutes or more) ...")
    with open(os.path.join(work, "blender.log"), "w") as log:
        subprocess.run([exe, "-b", blend, "--disable-autoexec", "--python", DUMP, "--", pkl], stdout=log, stderr=subprocess.STDOUT)
    if not os.path.isfile(pkl):
        say("Blender did not finish; see %s" % os.path.join(work, "blender.log"))
        return False
    with open(pkl, "rb") as f:          # written a moment ago by our own script
        parts = parts_from_dump(pickle.load(f), say)
    have = {p["name"] for p in parts}
    missing = [n for n in ("femur_L", "femur_R", "sacrum", "atlas_(c1)", "axis_(c2)", "vertebra_c3", "vertebra_l5", "clavicle_L", "hip_bone_L") if n not in have]
    if missing:
        say("Parts the pipeline needs are not found by name: %s. Nothing was written." % ", ".join(missing))
        return False
    from . import winding               # mirrored left parts come in inside out
    winding.fix_std(parts)
    with open(os.path.join(out, "std_parts.pkl.tmp"), "wb") as f:
        pickle.dump(parts, f, protocol=4)
    os.replace(os.path.join(out, "std_parts.pkl.tmp"), os.path.join(out, "std_parts.pkl"))
    os.remove(pkl)
    os.remove(blend)
    say("built the anatomical body reference for the pipeline: %d parts -> %s" % (len(parts), out))
    write_female(parts, root, say)
    return True
