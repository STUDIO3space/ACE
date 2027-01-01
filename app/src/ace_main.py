#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. Credit: Jamie Moshe Straz, AIA.
# License: not chosen yet (see LICENSE-NOTE.txt). For education only. Not medical advice.
"""ace: brings a person's scans into one folder the ACE viewer opens. Same file on Mac and Windows.

    python ace.py                       opens a page in your browser: files, folder, zip, disc, portal
    python ace.py PATH [PATH ...]       reads these, then asks for anything missing
    options: --out DIR  --vitals JSON|skip  --no-window  --self-check  --howto  --version  --no-update
It never asks for, sees or stores a password, code, cookie or sign-in token. Nothing leaves this computer.
"""
import argparse, array, base64, datetime, hashlib, io, json, math, os, re, secrets, shutil, struct, subprocess, sys
import tempfile, threading, time, urllib.parse, urllib.request, warnings, webbrowser, zipfile, zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "@VERSION@"
ASSETS = {}  # @ASSETS@
HERE = os.path.dirname(os.path.abspath(__file__))
MAX_UNPACKED = 8 * 1024 ** 3     # a zip may not unpack to more than this
MAX_FILES = 100000
LOCALIZER = re.compile(r"localizer|\bloc\b|scout|registration|survey|topogram|scano|\b3[ -]?pl(ane)?\b", re.I)
PICTURE_EXT = (".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif", ".bmp", ".tif", ".tiff")
FIELD_WORDS = {"age": "age (PatientAge, or PatientBirthDate with StudyDate)", "sex": "sex (PatientSex)",
               "height_mm": "height (PatientSize)", "weight_g": "weight (PatientWeight)", "slice_places":
               "slice places (ImagePositionPatient, ImageOrientationPatient, PixelSpacing)"}


def pydicom_mod():
    try:
        import pydicom
    except ImportError:
        sys.stderr.write("pydicom is missing. Start with ace.command (Mac) or ace.bat (Windows), or run: "
                         "python -m pip install pydicom\n")
        raise SystemExit(3)
    warnings.filterwarnings("ignore")
    return pydicom


# ---------------------------------------------------------------- progress and the check before anything starts

PROGRESS = {"line": "Waiting for you to choose what to bring in.", "quiet": False}
STEPS = ["checking this computer", "reading files", "making pictures", "checking what came in", "done"]


def progress(step, done=0, total=0, note="", stuck=""):
    """One line that always says which step, how many of how many, and what is stuck and how to fix it."""
    line = "Step %d of %d: %s" % (step, len(STEPS), STEPS[step - 1])
    if total:
        line += ", %d of %d" % (done, total)
    if note:
        line += " (%s)" % note
    if stuck:
        line += ". STUCK: " + stuck
    changed, PROGRESS["line"] = line != PROGRESS["line"], line
    if changed and not PROGRESS["quiet"] and (not total or done in (1, total) or done % 25 == 0 or stuck or step == 3):
        print(line, flush=True)


def std_folder():
    """The standard body is not shipped: it is built on this computer by `get the materials` (look.py button or `ace materials get`)."""
    base = os.environ.get("ACE_MATERIALS") or os.path.join(os.path.expanduser("~"), "ACE", "materials")
    return os.path.join(base, "built", "std")


def viewer_folder():
    """The ACE viewer with its standard body, if one is set up on this computer."""
    for f in (os.environ.get("ACE_VIEWER"), settings().get("viewer"), os.path.join(HERE, "viewer"),
              os.path.join(os.path.expanduser("~"), "ACE", "viewer")):
        if f and os.path.isfile(os.path.join(f, "index.html")) and os.path.isfile(os.path.join(std_folder(), "std.json")):
            return f
    return None


def size_of(paths):
    total = 0
    for p in paths:
        try:
            if os.path.isdir(p):
                for root, _, files in os.walk(p):
                    total += sum(os.path.getsize(os.path.join(root, f)) for f in files
                                 if os.path.isfile(os.path.join(root, f)))
            else:
                total += os.path.getsize(p)
        except OSError:
            pass
    return total


def preflight(out, paths=()):
    """-> (problems that stop the intake, plain notes). Nothing starts on a missing input."""
    stop, notes = [], []
    if sys.version_info < (3, 8):
        stop.append("Python is too old. Install Python 3.9 or newer from python.org.")
    try:
        import pydicom  # noqa: F401
    except ImportError:
        stop.append("pydicom is missing. Start with ace.command (Mac) or ace.bat (Windows); it installs it.")
    if ASSETS == {} and not os.path.isfile(os.path.join(HERE, "vitals.js")):
        stop.append("ace.py is not whole. Download it again.")
    for p in paths:
        if not os.path.exists(p):
            stop.append("Not found: %s. Choose it again." % os.path.basename(p))
    need = 2 * size_of(paths) + 200 * 1024 ** 2
    at = os.path.abspath(out)
    while not os.path.isdir(at):
        at = os.path.dirname(at)
    free = shutil.disk_usage(at).free
    if free < need:
        stop.append("Not enough disk space: %.1f GB free, %.1f GB needed. Free some space." % (free / 1e9, need / 1e9))
    if not os.access(at, os.W_OK):
        stop.append("Cannot write to %s. Choose another folder with --out." % at)
    if not viewer_folder():
        notes.append("The standard body is not on this computer yet: scans are read and saved, "
                     "but cannot be placed on it. Get it first: open look.py and press \"Get the materials\", or run: python app/look.py (see README).")
    try:
        import importlib.util
        if not (os.environ.get("ACE_PLACE_PYTHON") or settings().get("place_python") or importlib.util.find_spec("totalsegmentator")):
            notes.append("Placing scans on the standard body needs TotalSegmentator (pip install TotalSegmentator, about 2 GB). "
                         "Without it the scans are read and kept, and shown as not placed.")
    except (ImportError, ValueError):
        pass
    return stop, notes


class Stop(Exception):
    pass


def originals_elsewhere(paths, downloads=None):
    """When only pictures were given: where original DICOM might be waiting."""
    found = ["disc " + d for d in discs()]
    for f in downloads_since(time.time() - 60 * 86400, downloads):
        try:
            if f.lower().endswith(".zip"):
                with zipfile.ZipFile(f) as z:
                    if not any(n.lower().endswith((".dcm", ".ima")) or n.upper().endswith("DICOMDIR") for n in z.namelist()):
                        continue
            found.append("Downloads/" + os.path.basename(f))
        except (OSError, zipfile.BadZipFile):
            pass
    return found[:10]


def unit(v):
    d = math.sqrt(sum(x * x for x in v)) or 1
    return [x / d for x in v]


def check_stack(label, slices, items_total, expected, numbers_reversed):
    """Order, left-right and spacing of one series, from the headers alone."""
    out = {"order": "by place in the headers", "left_right": "from the headers (ImageOrientationPatient)",
           "spacing_mm": None, "problems": []}
    if not slices:
        out.update(order="not known", left_right="not known")
        return out
    for s in slices:
        u, v = unit(s["u"]), unit(s["v"])
        if abs(sum(a * b for a, b in zip(u, v))) > 0.02:
            out["left_right"] = "not sure"
            out["problems"].append("%s: the direction tags do not fit together; left and right are not sure" % label)
            break
    stacks = []
    for s in slices:
        d = unit(s["normal"])
        for group in stacks:
            if abs(sum(a * b for a, b in zip(group[0], d))) > 0.99:
                group[1].append(s)
                break
        else:
            stacks.append((d, [s]))
    holes, found = 0, []
    for first, group in stacks:
        big = max(range(3), key=lambda a: abs(first[a]))
        n = [-x for x in first] if first[big] < 0 else first
        at = sorted({round(sum(s["ipp"][a] * n[a] for a in range(3)), 2) for s in group})
        gaps = [b - a for a, b in zip(at, at[1:])]
        if gaps:
            mid = sorted(gaps)[len(gaps) // 2]
            found.append((len(group), round(mid, 3)))
            if len(gaps) > 2 and mid > 0:
                holes += sum(int(round(g / mid)) - 1 for g in gaps if g > 1.6 * mid)
    if found:
        out["spacing_mm"] = max(found)[1]
    if holes:
        out["problems"].append("%s: %d slice(s) seem to be missing inside the stack" % (label, holes))
    if len(stacks) > 1:
        out["order"] += " (%d stacks, slices face more than one way)" % len(stacks)
    elif numbers_reversed:
        out["order"] += " (the file numbers run the other way; the place was used)"
    if expected and items_total < expected:
        out["problems"].append("%s: %d of %d files are here" % (label, items_total, expected))
    return out


# ---------------------------------------------------------------- finding files

def sniff(path):
    with open(path, "rb") as f:
        head = f.read(132)
    if len(head) >= 132 and head[128:132] == b"DICM":
        return "dicom"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"PK\x03\x04"):
        return "zip"
    low = path.lower()
    if low.endswith(".zip"):
        return "zip"
    if low.endswith(PICTURE_EXT):
        return "picture"
    if low.endswith(".iso"):
        return "iso"
    return "maybe"


def unzip(path, dest, report, depth, budget):
    """Unpack safely: no paths that climb out, no links, a size limit."""
    try:
        z = zipfile.ZipFile(path)
        infos = z.infolist()
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError):
        report["broken"].append([os.path.basename(path), "zip file is damaged"])
        return []
    out = []
    with z:
        for n, info in enumerate(infos):
            if info.is_dir() or (info.external_attr >> 16) & 0o170000 == 0o120000:
                continue
            budget[0] -= info.file_size
            budget[1] -= 1
            if budget[0] < 0 or budget[1] < 0:
                report["broken"].append([os.path.basename(path), "zip is too large, stopped"])
                break
            ext = os.path.splitext(info.filename)[1].lower()
            ext = ext if re.fullmatch(r"\.[a-z0-9]{1,5}", ext) else ""
            # our own names, so nothing inside the zip can choose where it lands
            target = os.path.join(dest, "z%d-%06d%s" % (depth, n, ext))
            while os.path.exists(target):
                target = os.path.join(dest, "z%d-%s%s" % (depth, secrets.token_hex(6), ext))
            try:
                with z.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            except (zipfile.BadZipFile, zlib.error, OSError, RuntimeError, NotImplementedError, EOFError):
                report["broken"].append([os.path.basename(info.filename), "damaged or locked inside the zip"])
                continue
            out.append((target, os.path.basename(info.filename)))
    return out


def gather(paths, work, report):
    """Every file under the chosen paths, zips opened. -> [(path, shown name)]"""
    todo, budget = [], [MAX_UNPACKED, MAX_FILES]
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__MACOSX")
                todo += [(os.path.join(root, f), f) for f in sorted(files) if not f.startswith(".")]
        elif os.path.isfile(p):
            todo.append((p, os.path.basename(p)))
        else:
            report["broken"].append([os.path.basename(p), "not found"])
    out, depth, zips = [], 0, 0
    while todo:
        path, name = todo.pop(0)
        if name.upper() == "DICOMDIR":
            continue
        try:
            if os.path.getsize(path) == 0:
                report["broken"].append([name, "empty file"])
                continue
            kind = sniff(path)
        except OSError:
            report["broken"].append([name, "cannot be opened"])
            continue
        if kind == "zip":
            zips += 1
            if zips > 200:
                report["broken"].append([name, "too many zips inside zips"])
                continue
            depth += 1
            todo += unzip(path, work, report, depth, budget)
        elif kind == "iso":
            report["broken"].append([name, "disc image: double click it to open it, then choose Disc"])
        else:
            out.append((path, name, kind))
    return out


# ---------------------------------------------------------------- reading DICOM

def val(ds, key, default=None):
    v = ds.get(key, None) if key in ds else None
    if v is None:
        return default
    v = v.value if hasattr(v, "value") else v
    return default if v is None or v == "" else v


def floats(v, n):
    try:
        out = [float(x) for x in v]
    except (TypeError, ValueError):
        return None
    return out if len(out) == n and all(math.isfinite(x) for x in out) else None


def read_dicom(path, kind):
    pydicom = pydicom_mod()
    ds = pydicom.dcmread(path, force=(kind != "dicom"), defer_size=2048)
    if "SOPClassUID" not in ds and not ("Rows" in ds and "SeriesInstanceUID" in ds):
        raise ValueError("not a DICOM file")
    if "PixelData" in ds:
        ts = str(getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", "1.2.840.10008.1.2"))
        if ts in ("1.2.840.10008.1.2", "1.2.840.10008.1.2.1", "1.2.840.10008.1.2.2"):     # not compressed: size is known
            need = int(val(ds, "Rows", 0)) * int(val(ds, "Columns", 0)) * int(val(ds, "SamplesPerPixel", 1)) \
                * int(val(ds, "BitsAllocated", 16)) * int(val(ds, "NumberOfFrames", 1)) // 8
            if len(ds.PixelData) < need and val(ds, "PhotometricInterpretation", "") != "YBR_FULL_422":
                raise ValueError("picture data is cut short")
    elif val(ds, "Rows") is not None and str(val(ds, "Modality", "")) in ("MR", "CT", "CR", "DX", "US", "PT"):
        raise ValueError("picture data is missing")
    return ds


def body_of(ds):
    """age (years), sex, height (mm), weight (g) from one data set; only values that make sense."""
    out = {}
    m = re.fullmatch(r"(\d{1,3})([DWMY])", str(val(ds, "PatientAge", "")).strip().upper())
    if m and int(m.group(1)) > 0:
        out["age"] = int(int(m.group(1)) / {"D": 365.25, "W": 52.18, "M": 12, "Y": 1}[m.group(2)])
    else:
        b, s = str(val(ds, "PatientBirthDate", "")), str(val(ds, "StudyDate", ""))
        if re.fullmatch(r"\d{8}", b) and re.fullmatch(r"\d{8}", s):
            age = int(s[:4]) - int(b[:4]) - (s[4:] < b[4:])
            if 0 <= age <= 120:
                out["age"] = age
    sex = str(val(ds, "PatientSex", "")).strip().upper()
    if sex in ("M", "F"):
        out["sex"] = "male" if sex == "M" else "female"
    for key, field, low, high, scale in (("PatientSize", "height_mm", 0.3, 2.5, 1000),
                                         ("PatientWeight", "weight_g", 1, 400, 1000)):
        try:
            x = float(val(ds, key, 0))
        except (TypeError, ValueError):
            continue
        if low <= x <= high:
            out[field] = int(round(x * scale))
    return out


def shared_or_frame(ds, k, seq, key):
    for group in ("PerFrameFunctionalGroupsSequence", "SharedFunctionalGroupsSequence"):
        g = ds.get(group)
        if g is None:
            continue
        items = g.value
        item = items[k] if group.startswith("PerFrame") and k < len(items) else items[0]
        if seq in item and len(item[seq].value) and key in item[seq].value[0]:
            return item[seq].value[0][key].value
    return None


def place(ds, k, frames):
    """Where frame k sits, scanner mm (LPS): corner of pixel (0,0), one step along columns and rows."""
    if frames > 1 or "PerFrameFunctionalGroupsSequence" in ds:
        ipp = shared_or_frame(ds, k, "PlanePositionSequence", "ImagePositionPatient")
        iop = shared_or_frame(ds, k, "PlaneOrientationSequence", "ImageOrientationPatient")
        spacing = shared_or_frame(ds, k, "PixelMeasuresSequence", "PixelSpacing")
    else:
        ipp, iop, spacing = (val(ds, x) for x in ("ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing"))
    ipp, iop, spacing = floats(ipp, 3), floats(iop, 6), floats(spacing, 2)
    if not (ipp and iop and spacing and min(spacing) > 0):
        return None
    u = [iop[i] * spacing[1] for i in range(3)]
    v = [iop[i + 3] * spacing[0] for i in range(3)]
    n = [iop[1] * iop[5] - iop[2] * iop[4], iop[2] * iop[3] - iop[0] * iop[5], iop[0] * iop[4] - iop[1] * iop[3]]
    if not any(n):
        return None
    return {"origin": [round(ipp[i] - (u[i] + v[i]) / 2, 4) for i in range(3)],
            "u": [round(x, 6) for x in u], "v": [round(x, 6) for x in v], "normal": n, "ipp": ipp}


# ---------------------------------------------------------------- pictures (no extra libraries needed)

def png(w, h, data, channels=1):
    row = w * channels
    raw = b"".join(b"\x00" + data[y * row:(y + 1) * row] for y in range(h))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, {1: 0, 3: 2}[channels], 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def jpeg_frames(ds, frames):
    pydicom_mod()
    try:
        from pydicom.encaps import generate_frames
        return list(generate_frames(ds.PixelData, number_of_frames=frames))
    except ImportError:
        from pydicom.encaps import generate_pixel_data_frame
        return list(generate_pixel_data_frame(ds.PixelData, frames))


def pictures_of(ds):
    """-> (extension, [bytes per frame]) or (None, why). 8 bit view copies; the original is kept beside."""
    frames = int(val(ds, "NumberOfFrames", 1))
    if "PixelData" not in ds:
        return None, "no picture inside"
    ts = str(getattr(getattr(ds, "file_meta", None), "TransferSyntaxUID", "1.2.840.10008.1.2"))
    w, h = int(val(ds, "Columns", 0)), int(val(ds, "Rows", 0))
    bits, spp = int(val(ds, "BitsAllocated", 16)), int(val(ds, "SamplesPerPixel", 1))
    if ts == "1.2.840.10008.1.2.4.50":                       # baseline JPEG is a picture already
        got = jpeg_frames(ds, frames)
        return (".jpg", got) if len(got) == frames else (None, "JPEG frames do not match")
    values = None
    if ts in ("1.2.840.10008.1.2", "1.2.840.10008.1.2.1", "1.2.840.10008.1.2.2", "1.2.840.10008.1.2.1.99") \
            and bits in (8, 16) and spp in (1, 3):
        data = ds.PixelData
        need = w * h * spp * frames * bits // 8
        if len(data) < need:
            return None, "picture data is cut short"
        values = array.array("B" if bits == 8 else "H", data[:need])
        if bits == 16 and (ts.endswith(".2.2")) != (sys.byteorder == "big"):
            values.byteswap()
        if spp == 3 and int(val(ds, "PlanarConfiguration", 0)) == 1:
            n = w * h
            mixed = bytearray()
            for f in range(frames):
                block = values[f * n * 3:(f + 1) * n * 3].tobytes()
                one = bytearray(n * 3)
                for c in range(3):
                    one[c::3] = block[c * n:(c + 1) * n]
                mixed += one
            values = array.array("B", bytes(mixed))
    else:
        try:                                                  # other compressions need extra decoders, if present
            a = ds.pixel_array
            bits, values = a.dtype.itemsize * 8, array.array("B" if a.dtype.itemsize == 1 else "H", a.tobytes())
        except Exception:
            return None, "compressed in a way this computer cannot draw (original is kept)"
    per = w * h * spp
    if per <= 0 or len(values) < per * frames:
        return None, "picture size does not match"
    if spp == 3:
        if bits != 8:
            return None, "color picture deeper than 8 bit"
        return ".png", [png(w, h, values[f * per:(f + 1) * per].tobytes(), 3) for f in range(frames)]
    signed = int(val(ds, "PixelRepresentation", 0)) == 1
    stored = int(val(ds, "BitsStored", bits))
    mask, sign = (1 << stored) - 1, 1 << (stored - 1)
    slope, inter = float(val(ds, "RescaleSlope", 1)), float(val(ds, "RescaleIntercept", 0))

    def real(x):
        x &= mask
        if signed and x & sign:
            x -= 1 << stored
        return x * slope + inter

    def first(v):
        try:
            return float(v[0] if hasattr(v, "__len__") and not isinstance(v, str) else v)
        except (TypeError, ValueError, IndexError):
            return None
    centre, width = first(val(ds, "WindowCenter")), first(val(ds, "WindowWidth"))
    if centre is None or not width or width <= 0:
        sample = sorted(real(x) for x in values[::max(1, len(values) // 20000)])
        low, high = sample[int(len(sample) * 0.005)], sample[int(len(sample) * 0.995)]
        centre, width = (low + high) / 2, max(high - low, 1)
    low = centre - width / 2
    invert = str(val(ds, "PhotometricInterpretation", "")) == "MONOCHROME1"
    lut = bytearray(1 << bits)
    for x in range(1 << bits):
        y = int(min(255, max(0, (real(x) - low) * 255 / width)))
        lut[x] = 255 - y if invert else y
    look = lut.__getitem__
    return ".png", [png(w, h, bytes(map(look, values[f * per:(f + 1) * per]))) for f in range(frames)]


def picture_ok(path, kind):
    """A screenshot that is whole, not cut off."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if kind == "png":
            f.seek(max(0, size - 64))
            return b"IEND" in f.read()
        if kind == "jpg":
            return b"\xff\xd9" in f.read()
    return size > 32


# ---------------------------------------------------------------- the whole intake

def empty_glb():
    j = json.dumps({"asset": {"version": "2.0", "generator": "ace intake"}, "scene": 0, "scenes": [{"nodes": []}]},
                   separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    return struct.pack("<4sII", b"glTF", 2, 20 + len(j)) + struct.pack("<I4s", len(j), b"JSON") + j


def save_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(path + ".tmp", path)


def new_out(out=None):
    if not out:
        base = os.path.join(os.path.expanduser("~"), "ACE", "people")
        out = os.path.join(base, "intake-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out, exist_ok=True)
    return out


def clear_earlier(out, paths):
    """A second run into the same folder rebuilds it. Only ever touches a folder ACE itself wrote."""
    try:
        with open(os.path.join(out, "report.txt"), encoding="utf-8") as f:
            if not f.read(10).startswith("ACE intake"):
                return
    except OSError:
        return
    for sub in ("originals", os.path.join("person", "slices"), os.path.join("person", "pictures")):
        d = os.path.realpath(os.path.join(out, sub))
        if not any((os.path.realpath(p) + os.sep).startswith(d + os.sep) for p in paths):
            shutil.rmtree(d, ignore_errors=True)


def intake(paths, out, say=lambda s: None):
    """Read the chosen things, write out/person (for the viewer), out/originals, out/report.txt."""
    progress(1)
    stop, notes = preflight(out, paths)
    if stop:
        progress(1, stuck=" ".join(stop))
        raise Stop(" ".join(stop))
    report = {"notes": notes, "check": [], "lacking": [], "version": VERSION, "studies": [], "broken": [], "skipped": [], "pictures": 0, "dicom": 0,
              "missing": [], "warnings": [], "body": {}, "out": out}
    person, originals = os.path.join(out, "person"), os.path.join(out, "originals")
    clear_earlier(out, paths)
    for d in (os.path.join(person, "slices"), originals):
        os.makedirs(d, exist_ok=True)
    work = tempfile.mkdtemp(prefix="ace-")
    studies, shots, seen, who = {}, [], set(), {"sex": set(), "birth": set(), "id": set()}
    try:
        files = gather(paths, work, report)
        for i, (path, name, kind) in enumerate(files):
            progress(2, i + 1, len(files))
            if kind in ("png", "jpg", "picture"):
                if picture_ok(path, kind):
                    shots.append((path, name))
                else:
                    report["broken"].append([name, "picture is cut short"])
                continue
            try:
                ds = read_dicom(path, kind)
                sop = str(val(ds, "SOPInstanceUID", "")) or path
                study = str(val(ds, "StudyInstanceUID", "no-study"))
                series = str(val(ds, "SeriesInstanceUID", "no-series"))
                body = body_of(ds)
                number = int(val(ds, "InstanceNumber", 0) or 0)
            except Exception as e:
                if kind == "dicom" or name.lower().endswith((".dcm", ".ima")):
                    why = str(e) if isinstance(e, ValueError) else ""
                    report["broken"].append([name, why if "cut short" in why or "missing" in why else "damaged DICOM file"])
                else:
                    report["skipped"].append(name)
                continue
            if sop in seen:
                continue
            seen.add(sop)
            for key, tag in (("sex", "PatientSex"), ("birth", "PatientBirthDate"), ("id", "PatientID")):
                v = str(val(ds, tag, "")).strip()
                if v:
                    who[key].add(v)                            # compared only, never written out
            st = studies.setdefault(study, {"date": str(val(ds, "StudyDate", "")), "body": {}, "series": {},
                                            "about": str(val(ds, "StudyDescription", ""))})
            for k, v in body.items():
                st["body"].setdefault(k, v)
            se = st["series"].setdefault(series, {
                "label": str(val(ds, "SeriesDescription", "") or val(ds, "ProtocolName", "") or "series"),
                "number": str(val(ds, "SeriesNumber", "")), "modality": str(val(ds, "Modality", "")),
                "type": [str(x) for x in (val(ds, "ImageType", []) or [])], "items": [],
                "expected": int(val(ds, "ImagesInAcquisition", 0) or 0)})
            se["items"].append((number, path, kind))
            report["dicom"] += 1

        scans, used = [], 0
        ordered = sorted(studies.values(), key=lambda s: s["date"])
        all_series, done_series = sum(len(s["series"]) for s in ordered), 0
        for si, st in enumerate(ordered, 1):
            summary = {"date": st["date"], "about": st["about"], "body": st["body"], "series": []}
            places_ok = places_all = 0
            for ri, se in enumerate(sorted(st["series"].values(), key=lambda s: (len(s["number"]), s["number"])), 1):
                done_series += 1
                progress(3, done_series, all_series, se["label"])
                sid = "s%02d-%03d" % (si, ri)
                folder = os.path.join(originals, sid)
                os.makedirs(folder, exist_ok=True)
                reference = bool(LOCALIZER.search(se["label"])) or "LOCALIZER" in se["type"]
                slices, loose, failed = [], 0, ""
                for k, (number, path, kind) in enumerate(sorted(se["items"], key=lambda x: (x[0], x[1])), 1):
                    shutil.copyfile(path, os.path.join(folder, "%05d.dcm" % k))
                    if se["modality"] in ("REG", "SR", "PR", "KO", "SEG", "RTSTRUCT", "DOC"):
                        continue
                    try:
                        ds = read_dicom(path, kind)
                        ext, got = pictures_of(ds)
                        if ext is None:
                            failed = got
                            continue
                        frames = len(got)
                        for f, data in enumerate(got):
                            used += 1
                            file = "slices/%s-%05d%s" % (sid, used, ext)
                            with open(os.path.join(person, file), "wb") as fh:
                                fh.write(data)
                            where = place(ds, f, frames)
                            places_all += 1
                            if where:
                                places_ok += 1
                                where.update(file=file, size=[int(ds.Columns), int(ds.Rows)])
                                slices.append(where)
                            else:
                                loose += 1
                    except Exception:
                        report["broken"].append(["%s slice %d" % (se["label"], k), "picture could not be read"])
                stack = check_stack(se["label"], slices, len(se["items"]), se["expected"], False)
                if slices:                                     # sort by place along the stack
                    n = slices[0]["normal"]
                    big = max(range(3), key=lambda a: abs(n[a]))
                    n = [-x for x in n] if n[big] < 0 else n
                    along = [sum(s["ipp"][a] * n[a] for a in range(3)) for s in slices]    # in file-number order
                    reversed_ = len(along) > 1 and along[-1] < along[0]
                    stack = check_stack(se["label"], slices, len(se["items"]), se["expected"], reversed_)
                    slices.sort(key=lambda s: sum(s["ipp"][a] * n[a] for a in range(3)))
                    for k, s in enumerate(slices, 1):
                        s["n"] = k
                        del s["normal"], s["ipp"]
                    scans.append({"label": se["label"], "series": sid, "study": "st%02d" % si, "date": st["date"], "modality": se["modality"],
                                  "about": st["about"], "dataset": "", "url": "", "license": "", "reference": reference,
                                  "note": "registration (localizer) images, for reference" if reference else "",
                                  "slices": slices})
                stack.update(id=sid, label=se["label"], modality=se["modality"], files=len(se["items"]),
                             registration=reference or se["modality"] == "REG")
                report["check"].append(stack)
                report["lacking"] += stack["problems"]
                if failed:
                    report["warnings"].append("%s: %s" % (se["label"], failed))
                summary["series"].append({"id": sid, "label": se["label"], "modality": se["modality"],
                                          "files": len(se["items"]), "placed": len(slices), "no_place": loose,
                                          "reference": reference})
            missing = [f for f in ("age", "sex", "height_mm", "weight_g") if f not in st["body"]]
            if places_all == 0 or places_ok < places_all:
                missing.append("slice_places")
            summary["missing"] = [FIELD_WORDS[m] for m in missing]
            report["studies"].append(summary)
        # body: newest study that has the value; age from the newest study
        for st in ordered:
            report["body"].update(st["body"])
        if len(who["sex"]) > 1 or len(who["birth"]) > 1:
            report["warnings"].append("These files look like they belong to more than one person. Check before using.")
            report["body"] = {}

        unplaced = []
        for k, (path, name) in enumerate(shots, 1):
            ext = os.path.splitext(name)[1].lower()
            ext = ext if ext in PICTURE_EXT else (".png" if sniff(path) == "png" else ".jpg")
            os.makedirs(os.path.join(person, "pictures"), exist_ok=True)
            file = "pictures/shot-%04d%s" % (k, ext)
            shutil.copyfile(path, os.path.join(person, file))
            unplaced.append({"file": file, "scale": "not known", "spacing": "estimated", "place": "not known"})
        report["pictures"] = len(unplaced)
        report["originals_elsewhere"] = originals_elsewhere(paths) if unplaced and not report["dicom"] else []
    finally:
        shutil.rmtree(work, ignore_errors=True)

    progress(4)
    report["lacking"] += ["%s: damaged (%s)" % tuple(b) for b in report["broken"]]
    for st in report["studies"]:
        report["lacking"] += [x for x in st["missing"] if x not in report["lacking"]]
    if report["pictures"] and not report["dicom"]:
        report["lacking"].append("original DICOM files (with pictures only, spacing and scale are estimated)")
    scans_path = os.path.join(person, "scans.json")
    save_json(scans_path, {"frame": "scanner mm (DICOM patient LPS), not yet placed on a body",
                           "scans": scans, "pictures": unplaced})
    save_json(os.path.join(person, "parts.json"), [])
    with open(os.path.join(person, "parts.glb"), "wb") as f:
        f.write(empty_glb())
    report["missing"] = [f for f in ("age", "sex", "height_mm", "weight_g") if f not in report["body"]]
    report["readable"] = report["dicom"] + report["pictures"]
    write_body(out, report["body"], None)
    write_report(out, report)
    save_json(os.path.join(out, "intake.json"), report)
    progress(5, note="%d DICOM files, %d pictures" % (report["dicom"], report["pictures"]),
             stuck="" if report["readable"] else "nothing readable. Choose the original files, a ZIP or pictures again.")
    return report


def write_body(out, from_scan, entered):
    """person/body.json: the values that pick the standard body, and where each came from. No names, no birth date."""
    body, source = {}, {}
    estimated = (entered or {}).get("estimated", [])
    for f in ("age", "sex", "height_mm", "weight_g"):
        v = from_scan.get(f)
        s = "scan file"
        if v is None and entered:
            v = entered.get(f)
            s = "adult average" if f in estimated else "entered"
            if f == "sex" and v not in ("female", "male"):
                v = None
            if f != "sex" and v is not None:
                v = int(v) if isinstance(v, (int, float)) and 0 <= v <= 1000000 else None
        body[f], source[f] = v, (s if v is not None else "not known")
    body["from"] = source
    save_json(os.path.join(out, "person", "body.json"), body)
    return body


def write_report(out, r):
    lines = ["ACE intake %s. For education only. Not medical advice." % r["version"], ""]
    if not r["readable"]:
        lines.append("Nothing readable was found.")
    lines.append("DICOM files read: %d. Screenshots and pictures: %d." % (r["dicom"], r["pictures"]))
    for i, st in enumerate(r["studies"], 1):
        lines.append("Study %d %s %s" % (i, st["date"], st["about"]))
        for s in st["series"]:
            lines.append("  %s %s: %d files, %d slices placed%s%s" % (
                s["modality"], s["label"], s["files"], s["placed"],
                ", %d without a place" % s["no_place"] if s["no_place"] else "",
                " (registration, reference)" if s["reference"] else ""))
        if st["missing"]:
            lines.append("  Not in these files: " + "; ".join(st["missing"]))
    if not r["studies"]:
        lines.append("No DICOM, so these are not in any file: " + "; ".join(FIELD_WORDS.values()))
    if r["check"]:
        lines += ["", "INTAKE CHECK: %d series, %d of them registration (reference)" % (
            len(r["check"]), sum(1 for c in r["check"] if c["registration"]))]
        for c in r["check"]:
            lines.append("  %s: order %s; left-right %s%s" % (c["label"], c["order"], c["left_right"],
                         "; spacing %s mm" % c["spacing_mm"] if c["spacing_mm"] else ""))
    lines += ["Missing: " + x for x in r["lacking"] if not x.startswith(("age", "sex", "height", "weight"))]
    if r.get("originals_elsewhere"):
        lines.append("ORIGINALS FIRST: these may hold the original files, bring them in too: " + ", ".join(r["originals_elsewhere"]))
    lines += ["Note: " + w for w in r["warnings"] + r["notes"]]
    lines += ["Damaged: %s: %s" % tuple(b) for b in r["broken"]]
    if r["skipped"]:
        lines.append("Left out (not scans or pictures): %d" % len(r["skipped"]))
    lines += ["", "Viewer folder: " + os.path.join(out, "person"),
              "To open it, put that folder beside the ACE viewer's index.html.",
              "It holds your private scans. Screenshots may have your name in the picture itself."]
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------- discs and the portal route

def discs():
    roots = []
    if os.name == "nt":
        roots = ["%s:\\" % c for c in "DEFGHIJKLMNOPQRSTUVWXYZ"]
    else:
        for base in ("/Volumes", "/media/" + os.environ.get("USER", ""), "/run/media/" + os.environ.get("USER", "")):
            if os.path.isdir(base):
                roots += [os.path.join(base, n) for n in os.listdir(base)]
    found = []
    for r in roots:
        try:
            names = {n.upper() for n in os.listdir(r)}
        except OSError:
            continue
        if "DICOMDIR" in names or "DICOM" in names:
            found.append(r)
    return found


def downloads_since(since, folder=None):
    folder = folder or os.path.join(os.path.expanduser("~"), "Downloads")
    out = []
    try:
        for n in os.listdir(folder):
            p = os.path.join(folder, n)
            if n.startswith(".") or not n.lower().endswith((".zip", ".dcm", ".iso")):
                continue
            if os.path.isfile(p) and os.path.getmtime(p) >= since:
                out.append(p)
    except OSError:
        pass
    return sorted(out)


# ---------------------------------------------------------------- the page (only on this computer)

PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ACE intake</title><style>
@font-face{font-family:"ACE Garamond";src:url(font.woff2) format("woff2");font-weight:400 800}
*{box-sizing:border-box}body{margin:0;padding:10px;background:#008080;color:#000;font:18px/1.3 "ACE Garamond",Garamond,serif;touch-action:manipulation}
main{max-width:520px;margin:0 auto;background:#c0c0c0;border:2px solid;border-color:#fff #000 #000 #fff;padding:3px}
h1{margin:0;font-size:19px;background:linear-gradient(90deg,#000080,#1084d0);color:#fff;padding:6px}
section{padding:8px}button,label.b{display:block;width:100%;min-height:46px;margin:0 0 8px;padding:10px;text-align:left;font:inherit;background:#c0c0c0;color:#000;border:2px solid;border-color:#fff #000 #000 #fff;cursor:pointer}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#fff;border:2px solid;border-color:#808080 #fff #fff #808080;padding:8px;font:inherit;min-height:3em}
p{margin:6px 0}.fine{font-size:15px}</style>
<main><h1>ACE: bring in scans</h1><section id="pick">
<p>Original DICOM files are best. Screenshots work too.</p>
<label class="b">Choose files or a zip<input type="file" multiple hidden id="files"></label>
<label class="b">Choose a folder<input type="file" webkitdirectory hidden id="folder"></label>
<button id="disc">Disc in this computer</button>
<button id="portal">I am signed in at my portal</button>
<button id="shots">No DICOM: screenshots and my details</button>
<div id="more"></div></section><section><pre id="now" aria-live="polite">Waiting for you to choose what to bring in.</pre><pre id="log">Everything stays on this computer.</pre>
<button id="quit">Done, close</button>
<p class="fine">For education only. Not medical advice.<br>© 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3.</p></section></main>
<script src="vitals.js"></script><script>
const $=(s)=>document.querySelector(s), log=(t)=>{$('#log').textContent=t};
const api=async(path,body,raw)=>{const r=await fetch(path,{method:'POST',body:raw?body:JSON.stringify(body||{})});const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j};
const fail=(e)=>log('Something went wrong: '+e.message);
async function upload(list){let i=0;for(const f of list){i++;log('Copying '+i+' of '+list.length);await api('file?name='+encodeURIComponent(f.webkitRelativePath||f.name||('paste-'+i+'.png')),f,true)}}
async function show(r){log(r.text);if(r.need_vitals){const v=await ACEVitals.open({have:r.have,pictures:!r.dicom,force:false,on:r.on,font:'font.woff2'});
 if(v.pictures.length){await upload(v.pictures);r=await api('run');log(r.text)}
 const keep=Object.assign({},v);delete keep.pictures;const s=await api('vitals',keep);log(r.text+'\n\n'+s.text)}}
async function go(paths){log('Reading...');await show(await api('run',{paths}))}
async function files(input){try{await upload(input.files);await go([])}catch(e){fail(e)}input.value=''}
$('#files').onchange=(e)=>files(e.target);$('#folder').onchange=(e)=>files(e.target);
let asked=false;
$('#shots').onclick=async()=>{try{if(!asked){const o=await api('originals');asked=true;if(o.found.length){$('#more').textContent='';note('Original files are better than screenshots. Found on this computer:');for(const f of o.found)row('Read '+f.name,()=>go([f.path]).catch(fail));note('Or tap the screenshots button again to go on with pictures.');return}}
const v=await ACEVitals.open({have:{},pictures:true,force:true,font:'font.woff2'});
 if(v.pictures.length)await upload(v.pictures);const r=await api('run',{paths:[]});const keep=Object.assign({},v);delete keep.pictures;const s=await api('vitals',keep);log(r.text+'\n\n'+s.text)}catch(e){fail(e)}};
const row=(text,fn)=>{const b=document.createElement('button');b.textContent=text;b.onclick=fn;$('#more').appendChild(b)};
const note=(t)=>{const p=document.createElement('p');p.textContent=t;$('#more').appendChild(p)};
$('#disc').onclick=async()=>{try{$('#more').textContent='';const r=await api('discs');if(!r.discs.length)note('No disc with DICOM found. Put it in and tap Disc again, or choose its folder.');for(const d of r.discs)row('Read '+d,()=>go([d]).catch(fail))}catch(e){fail(e)}};
$('#portal').onclick=async()=>{try{$('#more').textContent='';const r=await api('portal');note('You sign in yourself, in your own browser. ACE never asks for or sees your password. Which site?');
 for(const a of r.adapters)row(a.name,()=>{$('#more').textContent='';note(a.name);a.steps.forEach((s,i)=>note((i+1)+'. '+s));note(a.no_button);
  row('Check Downloads',async()=>{const d=await api('downloads');if(!d.files.length){log('No new .zip, .dcm or .iso in Downloads yet.');return}for(const f of d.files)row('Read '+f.split(/[\\/]/).pop(),()=>go([f]).catch(fail))})})}catch(e){fail(e)}};
setInterval(async()=>{try{const r=await fetch('progress');$('#now').textContent=(await r.json()).line}catch(e){}},1000);
$('#quit').onclick=async()=>{await api('quit');log('Closed. You can close this tab.')};
api('start').then((r)=>{if(r.text)show(r).catch(fail)}).catch(fail);
</script></html>"""


def adapters():
    out = list(json.loads(base64.b64decode(ASSETS["adapters"]))) if ASSETS else []
    if not ASSETS:
        folder = os.path.join(HERE, "adapters")
        out = [json.load(open(os.path.join(folder, n), encoding="utf-8")) for n in sorted(os.listdir(folder))]
    return out


def place_python():
    """A Python that has the published landmark tool (TotalSegmentator), or None."""
    for py in (os.environ.get("ACE_PLACE_PYTHON"), settings().get("place_python"), sys.executable):
        if py and os.path.isfile(py):
            try:
                if subprocess.run([py, "-c", "import totalsegmentator, nibabel, pydicom, torch"], stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=120).returncode == 0:
                    return py
            except (OSError, subprocess.SubprocessError):
                pass
    return None


def do_place(out, say=print):
    """After intake: put each study in its true place on the standard body (place.py). A study that cannot be placed says why
    and is left alone (scans.json marks it "unplaced"). Never stops the intake."""
    if str(os.environ.get("ACE_PLACE") or settings().get("place", "auto")).lower() == "off":
        return
    viewer = viewer_folder()
    folder = os.path.join(out, ".place")
    os.makedirs(folder, exist_ok=True)
    script = os.path.join(folder, "place.py")
    with open(script, "wb") as f:
        f.write(asset("place", "place.py"))
    py = place_python() or sys.executable          # without the tool, place.py itself names what to install and leaves the scans alone
    if not viewer:
        say("PLACE: the standard body is not on this computer yet, so scans stay unplaced. Open look.py and press \"Get the materials\".")
        viewer = os.path.join(folder, "none")
    try:
        p = subprocess.Popen([py, script, out, "--viewer", viewer, "--quality", str(settings().get("place_quality", "fast"))],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:
            if line.startswith("PLACE"):
                say(line.rstrip())
        p.wait()
    except OSError as e:
        say("PLACE: could not start (%s). Scans stay unplaced." % e)


def asset(key, fallback):
    if ASSETS:
        return base64.b64decode(ASSETS[key])
    with open(os.path.join(HERE, fallback), "rb") as f:
        return f.read()


def summary_reply(rep):
    with open(os.path.join(rep["out"], "report.txt"), encoding="utf-8") as f:
        text = f.read()
    dates = [s["date"] for s in rep["studies"] if re.fullmatch(r"\d{8}", s["date"])]
    on = max(dates) if dates else ""
    return {"text": text, "need_vitals": bool(rep["missing"]) or not rep["dicom"], "have": rep["body"],
            "dicom": rep["dicom"], "pictures": rep["pictures"], "on": "%s-%s-%s" % (on[:4], on[4:6], on[6:]) if on else None}


def load_state(out):
    try:
        with open(os.path.join(out, "state.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def unfinished():
    """The newest intake under ACE/people that was started and not finished."""
    base = os.path.join(os.path.expanduser("~"), "ACE", "people")
    try:
        names = sorted(n for n in os.listdir(base) if n.startswith("intake-"))
    except OSError:
        return None
    if names and load_state(os.path.join(base, names[-1])).get("done") is False:
        return os.path.join(base, names[-1])
    return None


def make_server(out, first_paths=None, downloads=None):
    token = secrets.token_urlsafe(18)
    staged = os.path.join(out, "incoming")
    old = load_state(out)
    state = {"report": None, "paths": [p for p in old.get("paths", []) if os.path.exists(p)],
             "since": old.get("since") or time.time() - 15 * 60, "first": first_paths}
    if not state["first"] and (state["paths"] or os.path.isdir(staged)) and old.get("done") is False:
        state["first"] = list(state["paths"]) or [staged]          # resume where it stopped

    def remember(done=False):
        os.makedirs(out, exist_ok=True)
        save_json(os.path.join(out, "state.json"), {"paths": state["paths"], "since": state["since"], "done": done})

    def run(paths):
        for p in paths:
            if p not in state["paths"]:
                state["paths"].append(p)
        if os.path.isdir(staged) and staged not in state["paths"]:
            state["paths"].append(staged)
        remember()
        state["report"] = intake(state["paths"], out)
        do_place(out, lambda t: None)
        return summary_reply(state["report"])

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def route(self):
            port = self.server.server_address[1]
            u = urllib.parse.urlsplit(self.path)
            parts = u.path.split("/")
            # only this computer, only the page that was opened with the key
            if self.headers.get("Host") not in ("127.0.0.1:%d" % port, "localhost:%d" % port) \
                    or len(parts) < 3 or not secrets.compare_digest(parts[1].encode(), token.encode()):
                return None, None
            return parts[2], urllib.parse.parse_qs(u.query)

        def do_GET(self):
            what, _ = self.route()
            if what == "progress":
                self.send(200, {"line": PROGRESS["line"]})
            elif what == "":
                self.send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif what == "vitals.js":
                self.send(200, asset("vitals", "vitals.js"), "text/javascript; charset=utf-8")
            elif what == "font.woff2":
                self.send(200, asset("font", "font/ebgaramond-latin.woff2"), "font/woff2")
            else:
                self.send(404, {"error": "not here"})

        def do_POST(self):
            what, q = self.route()
            origin = self.headers.get("Origin")
            if what is None or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host")):
                return self.send(403, {"error": "not allowed"})
            length = int(self.headers.get("Content-Length") or 0)
            try:
                if what == "file":
                    parts = [re.sub(r"[^\w .()\-]", "_", x)[-80:] for x in re.split(r"[\\/]", q["name"][0])]
                    parts = [x for x in parts if x.strip(". ")] or ["file"]
                    target = os.path.join(staged, *parts[-6:])
                    remember()
                    if os.path.isfile(target) and os.path.getsize(target) == length:     # already copied before
                        while length > 0:
                            length -= len(self.rfile.read(min(length, 1 << 20))) or length
                        return self.send(200, {"ok": True, "kept": True})
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    stem, ext = os.path.splitext(target)
                    n = 1
                    while os.path.exists(target):
                        n += 1
                        target = "%s-%d%s" % (stem, n, ext)
                    with open(target + ".part", "wb") as f:
                        while length > 0:
                            block = self.rfile.read(min(length, 1 << 20))
                            if not block:
                                raise OSError("copy stopped early")
                            f.write(block)
                            length -= len(block)
                    os.replace(target + ".part", target)
                    PROGRESS["line"] = "Copying your files: %s" % os.path.basename(target)
                    return self.send(200, {"ok": True})
                body = json.loads(self.rfile.read(min(length, 1 << 20)) or b"{}")
                if what == "start":
                    first, state["first"] = state["first"], None
                    return self.send(200, run(first) if first else {})
                if what == "run":
                    allowed = set(discs()) | set(downloads_since(state["since"], downloads))
                    return self.send(200, run([p for p in body.get("paths", []) if p in allowed]))
                if what == "vitals":
                    if state["report"] is None:
                        run([])
                    b = write_body(out, state["report"]["body"], body)
                    text = "Saved: age %s, sex %s, height %s mm, weight %s g." % tuple(
                        "not known" if b[f] is None else b[f] for f in ("age", "sex", "height_mm", "weight_g"))
                    if body.get("note"):
                        text += " " + str(body["note"])[:300]
                    remember(done=True)
                    return self.send(200, {"text": text})
                if what == "originals":
                    state["since"] = min(state["since"], time.time() - 60 * 86400)
                    found = [{"name": "disc " + d, "path": d} for d in discs()]
                    found += [{"name": os.path.basename(f), "path": f} for f in downloads_since(state["since"], downloads)]
                    return self.send(200, {"found": found[:10]})
                if what == "discs":
                    return self.send(200, {"discs": discs()})
                if what == "portal":
                    state["since"] = min(state["since"], time.time() - 60)
                    remember()
                    return self.send(200, {"adapters": adapters()})
                if what == "downloads":
                    return self.send(200, {"files": downloads_since(state["since"], downloads)})
                if what == "quit":
                    self.send(200, {"ok": True})
                    return threading.Thread(target=self.server.shutdown, daemon=True).start()
                self.send(404, {"error": "not here"})
            except Stop as e:
                self.send(500, {"error": str(e)})
            except Exception as e:
                PROGRESS["line"] += ". STUCK: %s. Choose the files again; what was copied is kept." % type(e).__name__
                self.send(500, {"error": "%s: %s" % (type(e).__name__, e)})

    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    server.url = "http://127.0.0.1:%d/%s/" % (server.server_address[1], token)
    server.staged = staged
    server.state = state
    return server


def serve(out, first_paths, open_browser=True):
    server = make_server(out, first_paths)
    print("ACE intake %s is open at %s" % (VERSION, server.url), flush=True)
    print("It works only on this computer. Press Ctrl+C here to stop.", flush=True)
    if open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()
    if load_state(out).get("done"):
        shutil.rmtree(server.staged, ignore_errors=True)         # copies are in originals/ and person/ now


# ---------------------------------------------------------------- always updates

def settings():
    try:
        with open(os.path.join(HERE, "settings.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def newer(a, b):
    def key(v):
        return [int(x) for x in re.findall(r"\d+", str(v))]
    return key(a) > key(b)


def fetch(url, limit=20 * 1024 ** 2):
    u = urllib.parse.urlsplit(url)
    if not (u.scheme in ("https", "file") or (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))):
        raise ValueError("update address must be https")
    with urllib.request.urlopen(url, timeout=8) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("update is too large")
    return data


def passes_check(script):
    try:
        return subprocess.run([sys.executable, script, "--self-check"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=120).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def update(script):
    """-> (changed, words). Takes a newer version only if the checksum fits and it passes its own check."""
    url = str(settings().get("version_url", "")).strip()
    if not url:
        return False, ""
    bad_path = script + ".bad"
    try:
        info = json.loads(fetch(url))
        version, want = str(info["version"]), str(info["sha256"]).lower()
        if not newer(version, VERSION):
            return False, ""
        try:
            with open(bad_path) as f:
                if f.read().strip() == want:
                    return False, "Version %s failed its check before; keeping %s." % (version, VERSION)
        except OSError:
            pass
        data = fetch(urllib.parse.urljoin(url, str(info["url"])))
    except Exception as e:                                        # offline or a bad address: go on as we are
        return False, "Could not check for updates (%s); using %s." % (type(e).__name__, VERSION)
    if hashlib.sha256(data).hexdigest() != want:
        return False, "Update %s did not match its checksum; keeping %s." % (version, VERSION)
    fresh = script + ".new.py"
    try:
        with open(fresh, "wb") as f:
            f.write(data)
        if not passes_check(fresh):
            with open(bad_path, "w") as f:
                f.write(want)
            os.remove(fresh)
            return False, "Update %s failed its own check; keeping %s." % (version, VERSION)
        shutil.copyfile(script, script + ".prior")                # the last one that worked
        os.replace(fresh, script)
    except OSError as e:
        return False, "Could not write the update (%s); using %s." % (type(e).__name__, VERSION)
    return True, "Updated to %s." % version


def self_check():
    """A tiny made-up scan goes all the way through."""
    pydicom = pydicom_mod()
    from pydicom.dataset import Dataset, FileMetaDataset
    with tempfile.TemporaryDirectory() as t:
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.TransferSyntaxUID = "1.2.840.10008.1.2.1"
        ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4"
        ds.file_meta.MediaStorageSOPInstanceUID = "1.2.3.4"
        ds.SOPClassUID, ds.SOPInstanceUID = "1.2.840.10008.5.1.4.1.1.4", "1.2.3.4"
        ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.Modality = "1.2.3", "1.2.3.1", "MR"
        ds.PatientSex, ds.PatientAge, ds.PatientSize, ds.PatientWeight = "F", "040Y", "1.63", "60"
        ds.Rows = ds.Columns = 8
        ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
        ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
        ds.ImagePositionPatient, ds.ImageOrientationPatient, ds.PixelSpacing = [0, 0, 0], [1, 0, 0, 0, 1, 0], [1, 1]
        ds.PixelData = array.array("H", range(64)).tobytes()
        ds.is_little_endian, ds.is_implicit_VR = True, False
        src = os.path.join(t, "a.dcm")
        try:
            ds.save_as(src, enforce_file_format=True)
        except TypeError:
            ds.save_as(src, write_like_original=False)
        rep = intake([src], os.path.join(t, "out"))
        assert rep["dicom"] == 1 and not rep["missing"] and not rep["broken"], rep
        with open(os.path.join(t, "out", "person", "scans.json")) as f:
            assert len(json.load(f)["scans"][0]["slices"]) == 1
    assert b"ACEVitals" in asset("vitals", "vitals.js") and adapters()


# ---------------------------------------------------------------- start

def run_again(script, argv):
    """Run the (new or old) program again and pass its words on as they come. Returns its exit code."""
    p = subprocess.Popen([sys.executable, script] + argv + ["--no-update"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    try:
        for line in p.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
    except KeyboardInterrupt:
        p.terminate()
        return 130
    return p.wait()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(prog="ace", description="Bring scans into one folder for the ACE viewer. "
                                 "For education only. Not medical advice.")
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--out")
    ap.add_argument("--vitals", help="JSON {age,sex,height_mm,weight_g} or 'skip'")
    ap.add_argument("--no-window", action="store_true")
    ap.add_argument("--no-update", action="store_true")
    ap.add_argument("--no-place", action="store_true", help="do not place the scans on the standard body")
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument("--howto", action="store_true")
    ap.add_argument("--version", action="store_true")
    a = ap.parse_args(argv)
    if a.version:
        print(VERSION)
        return 0
    if a.howto:
        print(asset("howto", "howto.md").decode("utf-8"))
        return 0
    if a.self_check:
        self_check()
        print("self check ok", VERSION)
        return 0
    script = os.path.abspath(__file__)
    if not a.no_update:
        changed, words = update(script)
        if words:
            print(words, flush=True)
        if changed:
            code = run_again(script, argv)
            if code in (0, 2, 3, 130):          # ours: ok, nothing readable, stopped by the preflight, Ctrl+C
                return code
            shutil.copyfile(script + ".prior", script)            # the new one broke: go back and run the old one
            print("The new version did not run. Went back to %s." % VERSION, flush=True)
            return run_again(script, argv)
    pydicom_mod()
    again = None if (a.out or a.paths or a.no_window) else unfinished()
    if again:
        print("Going on with the intake that was not finished: " + again, flush=True)
    out = new_out(a.out or again)
    paths = [os.path.abspath(p) for p in a.paths]
    if not a.no_window and not (paths and a.vitals):
        serve(out, paths)
        return 0
    if not paths:
        ap.error("give files or folders with --no-window")
    try:
        rep = intake(paths, out)
    except Stop as e:
        print(e)
        return 3
    print(summary_reply(rep)["text"])
    if not a.no_place:
        do_place(out)
    if a.vitals:
        entered = {"estimated": ["age", "height_mm", "weight_g"]} if a.vitals == "skip" else json.loads(a.vitals)
        if a.vitals == "skip":
            entered.update(age=35, height_mm=1695, weight_g=66500)
            print("Skipped: an adult average is used where the files say nothing.")
        write_body(out, rep["body"], entered)
    elif rep["missing"]:
        print("VITALS NEEDED: " + ", ".join(rep["missing"]))
    return 0 if rep["readable"] else 2


if __name__ == "__main__":
    sys.exit(main())
