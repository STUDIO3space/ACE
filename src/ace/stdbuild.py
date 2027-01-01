# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""stdbuild: builds the standard body (std.json + std.bin.gz, the ace-std/1 files the viewer reads) ON YOUR COMPUTER from the
BodyParts3D download. Nothing of the body is in this package: the shapes come from the official archive, the names, groups,
colors and plain-language lines from data/std-catalog.json.  Standard library only.

Axes: BodyParts3D has x to the person's left, y to the back, z up, in mm. ACE draws x left, y up, z front, origin at the C3 vertebra centre.
"""
import gzip, json, os, re, struct, sys, zipfile
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "data", "std-catalog.json")
C3 = "FMA12521"                                   # Third cervical vertebra: the origin
BP3D_ZIP = "isa_BP3D_4.0_obj_99.zip"
BP3D_PARTS = "isa_element_parts.txt"
FOLDER = "bodyparts3d"


def _home(dest):
    from .materials import home
    return dest or home()


def std_dir(dest=None):
    return os.path.join(_home(dest), "built", "std")


def built_ok(dest=None):
    return os.path.isfile(os.path.join(std_dir(dest), "std.json")) and os.path.isfile(os.path.join(std_dir(dest), "std.bin.gz"))


def parse_obj(text):
    """-> (flat list of floats x y z ..., flat list of 0-based vertex indices of triangles)"""
    v, f = array("d"), array("I")
    for line in text.splitlines():
        if line.startswith("v "):
            v.extend(map(float, line.split()[1:4]))
        elif line.startswith("f "):
            ids = [int(t.split("/")[0]) for t in line.split()[1:]]
            ids = [i - 1 if i > 0 else len(v) // 3 + i for i in ids]
            for k in range(1, len(ids) - 1):          # fan: a polygon becomes triangles
                f.extend((ids[0], ids[k], ids[k + 1]))
    return v, f


def to_ace(v, origin):
    """BodyParts3D (x left, y back, z up) -> ACE (x left, y up, z front), minus the origin"""
    ox, oy, oz = origin
    out = array("f")
    for i in range(0, len(v), 3):
        out.extend((v[i] - ox, v[i + 2] - oz, -(v[i + 1] - oy)))
    return out


def weld(a, f):
    """a: flat ACE-axes floats (mm). -> (int16 points in 0.1 mm, triangle indices) with equal points joined and flat triangles dropped"""
    seen, remap, q = {}, array("I"), array("h")
    for i in range(0, len(a), 3):
        key = (max(-32768, min(32767, int(round(a[i] * 10)))), max(-32768, min(32767, int(round(a[i + 1] * 10)))), max(-32768, min(32767, int(round(a[i + 2] * 10)))))
        j = seen.get(key)
        if j is None:
            j = seen[key] = len(seen); q.extend(key)
        remap.append(j)
    out = array("I")
    for i in range(0, len(f), 3):
        x, y, z = remap[f[i]], remap[f[i + 1]], remap[f[i + 2]]
        if x != y and y != z and x != z:
            out.extend((x, y, z))
    return q, out


def merge(meshes):
    v, f = array("d"), array("I")
    for mv, mf in meshes:
        base = len(v) // 3
        v.extend(mv); f.extend(i + base for i in mf)
    return v, f


def build_all(dest=None, say=print):
    """-> list of report lines. Writes <home>/built/std/std.json, std.bin.gz, build-report.txt"""
    say = say if callable(say) else print
    lines = []
    root = os.path.join(_home(dest), FOLDER)
    zp, ep = os.path.join(root, BP3D_ZIP), os.path.join(root, BP3D_PARTS)
    if not (os.path.isfile(zp) and os.path.isfile(ep)):
        return ["The BodyParts3D download is not here yet (%s, %s). Get it first: ace materials get bodyparts3d" % (BP3D_ZIP, BP3D_PARTS)]
    with open(CATALOG, encoding="utf-8") as fh:
        cat = json.load(fh)
    el = {}
    with open(ep, encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            t = line.rstrip("\n").split("\t")
            if len(t) == 3:
                el.setdefault(t[0], []).append(t[2])
    z = zipfile.ZipFile(zp)
    names = {os.path.basename(n)[:-4]: n for n in z.namelist() if n.endswith(".obj")}

    def mesh_of(fj):                                  # not kept: all the text together would not fit in memory
        return parse_obj(z.read(names[fj]).decode("ascii", "ignore"))

    # origin = centre of the box around the C3 vertebra
    cv, _ = merge([mesh_of(j) for j in el.get(C3, []) if j in names])
    if not cv:
        return ["The archive has no third cervical vertebra (%s); cannot place the origin." % C3]
    xs, ys, zs = cv[0::3], cv[1::3], cv[2::3]
    origin = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    lines.append("origin (C3 centre) in the archive's own numbers: %.1f %.1f %.1f mm" % origin)

    rows, skipped = [], []
    pos, idx, nv, ni = array("h"), array("H"), 0, 0
    for p in cat["parts"]:
        pid = p["id"]
        fjs = [pid[5:]] if pid.startswith("BP3D-") and pid[5:] in names else [j for j in el.get(pid, []) if j in names]
        if p.get("source") != "BodyParts3D" or not fjs:
            skipped.append((pid, p["label"], "not in BodyParts3D" if p.get("source") != "BodyParts3D" else "no shape in this archive"))
            continue
        v, f = merge([mesh_of(j) for j in fjs])
        if len(v) == 0 or not f:
            skipped.append((pid, p["label"], "empty")); continue
        a = to_ace(v, origin)
        q, f = weld(a, f)                       # points that sit at the same place (0.1 mm) become one
        m = len(q) // 3
        if m > 65535:
            skipped.append((pid, p["label"], "more than 65,535 points after joining (%d)" % m)); continue
        if not f:
            skipped.append((pid, p["label"], "empty")); continue
        mn = [min(q[k::3]) / 10 for k in range(3)]; mx = [max(q[k::3]) / 10 for k in range(3)]
        row = {k: p[k] for k in ("id", "label", "layer", "color", "say", "norm", "source") if k in p}
        row.update(centre=[round((mn[k] + mx[k]) / 2, 1) for k in range(3)], size=[round(mx[k] - mn[k], 1) for k in range(3)],
                   v0=nv, vn=m, i0=ni, in_=len(f), connects=p.get("connects", []))
        rows.append(row); pos.extend(q); idx.extend(array("H", f)); nv += m; ni += len(f)
    have = {r["id"] for r in rows}
    for r in rows:
        r["connects"] = [c for c in r["connects"] if c in have]
    if sys.byteorder == "big":
        pos.byteswap(); idx.byteswap()
    pad = (-(nv * 6)) % 2
    ni_off = nv * 6 + pad
    ao_off = ni_off + ni * 2
    blob = pos.tobytes() + b"\0" * pad + idx.tobytes() + bytes([255]) * nv      # no baked shading: every point fully lit
    meta = {"format": "ace-std/1", "units": "mm", "axes": "x left, y up, z front", "origin": "C3 vertebra centre", "nv": nv, "ni": ni,
            "ni_off": ni_off, "ao_off": ao_off, "norm_sources": cat.get("norm_sources", {}), "parts": rows}
    out = std_dir(dest)
    os.makedirs(out, exist_ok=True)
    with gzip.open(os.path.join(out, "std.bin.gz.tmp"), "wb", 6) as fh:
        fh.write(blob)
    os.replace(os.path.join(out, "std.bin.gz.tmp"), os.path.join(out, "std.bin.gz"))
    with open(os.path.join(out, "std.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(os.path.join(out, "std.json.tmp"), os.path.join(out, "std.json"))
    lines.append("built the anatomical body reference: %d parts, %d points, %d triangles" % (len(rows), nv, ni // 3))
    if skipped:
        lines.append("left out %d parts of the catalog (see build-report.txt)" % len(skipped))
    with open(os.path.join(out, "build-report.txt"), "w", encoding="utf-8") as fh:
        fh.write("Standard body built on this computer from the BodyParts3D 4.0 download (CC BY 4.0, BodyParts3D, (c) The Database Center for Life Science).\n")
        fh.write("\n".join(lines) + "\n\nLeft out:\n" + "\n".join("%s\t%s\t%s" % s for s in skipped) + "\n")
    for ln in lines:
        say(ln)
    return lines


if __name__ == "__main__":
    build_all(sys.argv[1] if len(sys.argv) > 1 else None)
