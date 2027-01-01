# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace normal: links to open databases. ACE ships NO database. The user's own program downloads each one
from its source (checked by sha256 the first time and then pinned), keeps it in ~/.ace/cache, and matches
people by sex, age and height. A source is one small JSON file (docs/SOURCE-FORMAT.md): anyone can add one.
"""
import csv, hashlib, io, json, os, re, statistics, urllib.request, zipfile

CACHE = os.path.join(os.path.expanduser("~"), ".ace", "cache")


def source_dirs():
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sources")
    mine = os.path.join(os.path.expanduser("~"), ".ace", "sources")
    return [d for d in (here, mine) if os.path.isdir(d)]


def list_sources():
    out = {}
    for d in source_dirs():
        for f in sorted(os.listdir(d)):
            if f.endswith(".json") and not f.endswith(".example.json"):
                s = json.load(open(os.path.join(d, f), encoding="utf-8"))
                out[s["id"]] = s
    return out


def fetch(source, log=print):
    """Download the files of a source from where it lives. Returns local paths."""
    paths = []
    for fl in source.get("files", []):
        dest = os.path.join(CACHE, source["id"], fl["save_as"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not os.path.isfile(dest):
            log("downloading %s from %s" % (fl["save_as"], fl["url"].split("/")[2]))
            req = urllib.request.Request(fl["url"], headers={"User-Agent": "ace-anatomy"})
            with urllib.request.urlopen(req, timeout=300) as r, open(dest + ".part", "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            os.replace(dest + ".part", dest)
        h = hashlib.sha256(open(dest, "rb").read()).hexdigest()
        pin = dest + ".sha256"
        if fl.get("sha256") and fl["sha256"] != h:
            os.remove(dest)
            raise RuntimeError("%s: file does not match the sha256 in the source file; removed" % fl["save_as"])
        if not os.path.isfile(pin):
            open(pin, "w").write(h)
        elif open(pin).read() != h:
            raise RuntimeError("%s changed since it was first downloaded" % fl["save_as"])
        paths.append(dest)
    return paths


def _text(path, member):
    raw = open(path, "rb").read()
    if member:
        raw = zipfile.ZipFile(io.BytesIO(raw)).read(member)
    return raw.decode("utf-8-sig")


def _rows(path, member, fmt):
    text = _text(path, member)
    return list(csv.DictReader(io.StringIO(text), delimiter="\t" if fmt == "tsv" else ","))


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def match_people(rows, cols, profile, tol_age=5, tol_height=8):
    """Rows whose sex matches and whose age/height are within tolerance. A missing profile field is not used."""
    out = []
    for r in rows:
        if profile.get("sex") and cols.get("sex") and r.get(cols["sex"]):
            if r[cols["sex"]].strip().lower()[:1] != profile["sex"].strip().lower()[:1]:
                continue
        if profile.get("age") is not None and cols.get("age"):
            a = _num(r.get(cols["age"]))
            if a is None or abs(a - float(profile["age"])) > tol_age:
                continue
        if profile.get("height_cm") is not None and cols.get("height"):
            h = _num(r.get(cols["height"]))
            if h is None or abs(h - float(profile["height_cm"])) > tol_height:
                continue
        out.append(r)
    return out


def reference_from(source, profile, log=print):
    """-> {"source","license","kind","n_matched","n_total","measures":{name:{n,mean,sd}}, "notes":[...]}"""
    paths = fetch(source, log)
    res = {"source": source["id"], "title": source["title"], "license": source["license"], "citation": source.get("citation", ""),
           "kind": source["kind"], "measures": {}, "notes": []}
    for fl, p in zip(source.get("files", []), paths):
        t = fl.get("table")
        if not t:
            continue
        if t.get("format") == "meansd":      # a printed norm table: rows like "Disc C2-C3", cells like "74.84 ± 8.03"
            a = t.get("applies_to", {})
            if a.get("sex") and profile.get("sex") and a["sex"].lower() != profile["sex"].strip().lower()[:1]:
                continue
            if a.get("sex") and not profile.get("sex"):
                continue
            if not a.get("sex") and profile.get("sex") and any(f2.get("table", {}).get("applies_to", {}).get("sex") == profile["sex"].strip().upper()[:1]
                                                                for f2 in source["files"]):
                continue          # a table for the user's sex exists: skip the whole-cohort one
            rows = list(csv.reader(io.StringIO(_text(p, fl.get("member")))))
            head = rows[0]
            for m in t["measures"]:
                col = head.index(m["column"])
                for r in rows[1:]:
                    if r[0].strip() == m["row"]:
                        mm = re.match(r"\s*(-?[\d.]+)\s*±\s*([\d.]+)", r[col])
                        if mm:
                            res["measures"][m["name"]] = {"n": t["n"], "mean": float(mm.group(1)), "sd": float(mm.group(2)), "unit": m.get("unit", "")}
            res["n_matched"] = res.get("n_matched", 0) + t["n"]
            res["n_total"] = res.get("n_total", 0) + t["n"]
            continue
        rows = _rows(p, fl.get("member"), t.get("format", "csv"))
        res["n_total"] = res.get("n_total", 0) + len(rows)
        if source["kind"] == "repeatability":
            use = rows  # same person, many scanners: not matched by sex/age
        else:
            use = match_people(rows, t.get("people_columns", {}), profile)
        for m in t.get("measures", []):
            sub = [r for r in use if all(r.get(k) == v for k, v in m.get("where", {}).items())]
            vals = [_num(r.get(m["column"])) for r in sub]
            vals = [v for v in vals if v is not None]
            if len(vals) >= 2:
                res["measures"][m["name"]] = {"n": len(vals), "mean": statistics.fmean(vals), "sd": statistics.stdev(vals),
                                              "unit": m.get("unit", "")}
        res["n_matched"] = res.get("n_matched", 0) + len(use)
    res["notes"] += source.get("notes", [])
    if source.get("cohort"):
        res["cohort"] = source["cohort"]
    if source["kind"] == "demographics":
        res["notes"].append("only counts who in this database looks like you; it holds no measurements by itself")
    return res


def run(study, ids, log=print):
    prof = study.load("profile.json", {})
    allsrc = list_sources()
    refs = []
    for i in ids or list(allsrc):
        s = allsrc[i]
        if s["kind"] in ("link",):
            refs.append({"source": s["id"], "title": s["title"], "license": s["license"], "kind": "link",
                          "measures": {}, "notes": [s.get("notes", [""])[0] if s.get("notes") else "link only"]})
            continue
        try:
            refs.append(reference_from(s, prof, log))
        except Exception as e:  # a source that is down must not stop the others
            refs.append({"source": s["id"], "title": s["title"], "license": s["license"], "kind": s["kind"], "measures": {},
                         "notes": ["could not be read: %s" % type(e).__name__]})
    study.save("normal.json", {"profile_used": prof, "references": refs})
    return refs
