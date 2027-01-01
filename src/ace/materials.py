# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""materials: the public scans, bodies and models ACE uses are NOT in this package. This file reads materials.json
(the list: name, used for, official page, license, credit, size, checksum), shows name, size and license FIRST,
then downloads from the official place to your own computer, checks the checksum, and goes on after a break.

Only the Python standard library. No account is made and no agreement is accepted for you: where the source asks
for either, ACE shows the link and what to do there, and does nothing else for that item.
"""
import hashlib, http.client, json, os, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
def _list_path():
    """the one list: materials.json at the top of the package (a copy beside this file is read if the package was installed without it)"""
    for p in (os.environ.get("ACE_MATERIALS_LIST"), os.path.join(os.path.dirname(os.path.dirname(HERE)), "materials.json"), os.path.join(HERE, "data", "materials.json")):
        if p and os.path.isfile(p):
            return p
    return os.path.join(os.path.dirname(os.path.dirname(HERE)), "materials.json")


LIST = _list_path()
UA = "ACE-materials/1 (education; fetches from the official place only)"


def home():
    """where the person's own downloads live (set ACE_MATERIALS to move it)"""
    if os.environ.get("ACE_MATERIALS"):
        return os.environ["ACE_MATERIALS"]
    top = os.path.dirname(os.path.dirname(HERE))          # a clone: the folder `materials` inside it (the copy stands on its own)
    if os.path.isfile(os.path.join(top, "materials.json")) and os.path.isdir(os.path.join(top, "src", "ace")):
        return os.path.join(top, "materials")
    return os.path.join(os.path.expanduser("~"), "ACE", "materials")


def load_list(path=None):
    with open(path or LIST, encoding="utf-8") as f:
        return json.load(f)


def human(n):
    if n is None:
        return "size not stated"
    for u in ("bytes", "KB", "MB", "GB"):
        if n < 1000 or u == "GB":
            return ("%d %s" % (n, u)) if u == "bytes" else ("%.1f %s" % (n, u))
        n /= 1000.0


def item_files(item):
    return [f for f in item.get("files", []) if f.get("url")]


def file_path(item, f, dest=None):
    return os.path.join(dest or home(), item["folder"], f["name"])


def digest(path, kind):
    h = hashlib.new(kind)
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def lock_path(dest=None):
    return os.path.join(dest or home(), "materials-lock.json")


def read_lock(dest=None):
    try:
        with open(lock_path(dest), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_lock(lock, dest=None):
    os.makedirs(dest or home(), exist_ok=True)
    with open(lock_path(dest) + ".tmp", "w", encoding="utf-8") as f:
        json.dump(lock, f, indent=1, sort_keys=True)
    os.replace(lock_path(dest) + ".tmp", lock_path(dest))


def status(item, dest=None):
    """-> 'here' | 'partly' | 'missing' | 'by hand' (account or agreement at the source: ACE only shows the link)"""
    fs = item_files(item)
    if item.get("access", {}).get("needs_account") or not fs:
        return "by hand"
    have = 0
    for f in fs:
        p = file_path(item, f, dest)
        if os.path.isfile(p) and (f.get("bytes") is None or os.path.getsize(p) == f["bytes"]):
            have += 1
        elif os.path.isfile(p + ".part"):
            return "partly"
    return "here" if have == len(fs) else ("partly" if have else "missing")


def card(item, dest=None):
    """what the person sees BEFORE anything is downloaded"""
    a = item.get("access") or {}
    lines = ["%s" % item["name"],
             "  for:      %s" % item.get("used_for", ""),
             "  size:     %s" % human(item.get("size_bytes")),
             "  license:  %s" % item.get("license", "not stated"),
             "  credit:   %s" % item.get("credit", ""),
             "  official: %s" % item.get("official_page", "")]
    if a.get("script_refused"):
        lines.append("  by hand:  %s" % a["script_refused"])
    if a.get("needs_account"):
        lines.append("  by hand:  %s" % a.get("what_to_do", "the source asks for an account or an agreement; do it there"))
    lines.append("  here:     %s" % status(item, dest))
    return "\n".join(lines)


def _replace(src, dst, tries=12):
    """os.replace that waits out a virus scanner or indexer holding the new file (Windows: WinError 32)."""
    for i in range(tries):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(min(1 + i, 5))


def local_dirs():
    """folders with copies of the same public files you already have (ACE_LOCAL_COPIES, or --local FOLDER): a copy stands in for the download
    ONLY when its sha256 is the one in the list. For a site that refuses scripts (HTTP 403) or a file you already hold."""
    return [d for d in (os.environ.get("ACE_LOCAL_COPIES") or "").split(os.pathsep) if d]


def _from_local(item, f, p, say):
    k = f.get("sha256")
    if not k:
        return False
    for d in local_dirs():
        for c in (os.path.join(d, f["name"]), os.path.join(d, item["folder"], f["name"])):
            if os.path.isfile(c) and (f.get("bytes") is None or os.path.getsize(c) == f["bytes"]) and digest(c, "sha256") == k.lower():
                import shutil
                shutil.copyfile(c, p + ".part"); _replace(p + ".part", p)
                say("%s: the copy in %s has the listed sha256; used instead of downloading" % (f["name"], d))
                return "local copy in " + d
    return False


def fetch_one(item, f, dest=None, say=lambda s: None, tries=4):
    """one file: resume a .part, check the checksum, move into place. -> path. Raises on a bad checksum (the file is kept as .bad)."""
    p = file_path(item, f, dest)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.isfile(p) and _ok(p, f):
        return p
    src = _from_local(item, f, p, say)
    if src:
        lock = read_lock(dest)
        lock["%s/%s" % (item["id"], f["name"])] = {"sha256": f["sha256"].lower(), "bytes": os.path.getsize(p), "from": f["url"], "checked_against": "published sha256 (" + src + ")"}
        write_lock(lock, dest)
        return p
    part = p + ".part"
    last = None
    for attempt in range(tries):
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        req = urllib.request.Request(f["url"], headers={"User-Agent": UA})
        if have:
            req.add_header("Range", "bytes=%d-" % have)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                code = getattr(r, "status", 200)
                if have and code != 206:          # the source ignored the range: start again
                    have = 0
                total = r.headers.get("Content-Length")
                total = int(total) + have if total and total.isdigit() else f.get("bytes")
                with open(part, "ab" if have else "wb") as out:
                    while True:
                        b = r.read(1 << 18)
                        if not b:
                            break
                        out.write(b); have += len(b)
                        say("%s: %s of %s" % (f["name"], human(have), human(total)))
                if r.headers.get("Content-Length") and total is not None and have != total:
                    raise OSError("the connection closed early (%d of %d bytes)" % (have, total))
            last = None
            break
        except urllib.error.HTTPError as e:
            if e.code == 416 and os.path.isfile(part):          # the .part already holds everything
                last = None
                break
            last = e
            if e.code in (401, 403):
                raise RuntimeError("the source asks for an account or an agreement, or refuses scripts (HTTP %d). Open %s, get %s by hand, put it in a folder and run again with --local FOLDER (it is used only if its sha256 matches the list)." % (e.code, item.get("official_page"), f["name"]))
            time.sleep(min(2 ** attempt, 8))
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            last = e
            time.sleep(min(2 ** attempt, 8))
    if last is not None:
        raise RuntimeError("could not finish %s (%s); run the same command again to go on from where it stopped" % (f["name"], last))
    if not _ok(part, f):
        _replace(part, p + ".bad")
        raise RuntimeError("%s did not match its checksum; kept as %s.bad. Do not use it." % (f["name"], f["name"]))
    _replace(part, p)
    lock = read_lock(dest)
    lock["%s/%s" % (item["id"], f["name"])] = {"sha256": digest(p, "sha256"), "bytes": os.path.getsize(p), "from": f["url"],
                                               "checked_against": "published " + _kind(f) if _kind(f) else "nothing published: this is the first copy you took"}
    write_lock(lock, dest)
    return p


def _kind(f):
    for k in ("sha256", "sha1", "md5"):
        if f.get(k):
            return k
    return None


def _ok(path, f):
    if f.get("bytes") is not None and os.path.getsize(path) != f["bytes"]:
        return False
    k = _kind(f)
    return True if not k else digest(path, k) == f[k].lower()


def get(items, dest=None, say=print):
    """download every item that can be. -> {id: 'done' | 'by hand: ...' | 'failed: ...'}"""
    out = {}
    for it in items:
        a = it.get("access") or {}
        if a.get("needs_account") or not item_files(it):
            out[it["id"]] = "by hand: open %s. %s" % (it.get("official_page"), a.get("what_to_do", ""))
            continue
        try:
            for f in item_files(it):
                fetch_one(it, f, dest, say)
            out[it["id"]] = "done"
        except Exception as e:                       # one failing item never stops the others
            out[it["id"]] = "failed: %s" % e
    return out


def pick(data, names):
    ids = {i["id"]: i for i in data["items"]}
    if not names or names == ["default"]:
        return [i for i in data["items"] if i.get("default")]
    if names == ["all"]:
        return list(data["items"])
    miss = [n for n in names if n not in ids]
    if miss:
        raise SystemExit("not in the list: %s. See: ace materials list" % ", ".join(miss))
    return [ids[n] for n in names]


def main(argv=None, say=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    data = load_list()
    cmd = argv.pop(0) if argv and argv[0] in ("list", "get", "show", "status", "build") else "list"
    yes = "--yes" in argv
    argv = [a for a in argv if a != "--yes"]
    dest = None
    if "--local" in argv:
        i = argv.index("--local"); os.environ["ACE_LOCAL_COPIES"] = os.pathsep.join(filter(None, [argv[i + 1], os.environ.get("ACE_LOCAL_COPIES")])); del argv[i:i + 2]
    if "--to" in argv:
        i = argv.index("--to"); dest = argv[i + 1]; del argv[i:i + 2]
    if cmd == "list" or cmd == "status":
        say("Materials read on %s. Downloads go to %s" % (data.get("read_on"), dest or home()))
        for it in data["items"]:
            say("%-22s %-9s %-12s %s | %s" % (it["id"], status(it, dest), human(it.get("size_bytes")), it["name"], it.get("license")))
        return 0
    if cmd == "show":
        for it in pick(data, argv):
            say(card(it, dest)); say("")
        return 0
    if cmd == "get":
        items = pick(data, argv)
        for it in items:
            say(card(it, dest)); say("")
        todo = [i for i in items if status(i, dest) != "here"]
        total = sum(f.get("bytes") or 0 for i in todo if not (i.get("access") or {}).get("needs_account") for f in item_files(i))
        say("To download: %s into %s" % (human(total), dest or home()))
        if todo and not yes:
            try:
                answer = input("Download these from the official places now? [y/N] ").strip().lower() if sys.stdin.isatty() else ""
            except EOFError:
                answer = ""
            if answer not in ("y", "yes"):
                say("Nothing downloaded. Add --yes to go ahead."); return 1
        last = [0.0]

        def tick(msg):                                  # one line that updates in place, at most 4 times a second
            if time.time() - last[0] > 0.25:
                last[0] = time.time(); sys.stdout.write("\r" + msg[:78].ljust(78)); sys.stdout.flush()
        res = get(todo, dest, say=tick)
        say("")
        for k, v in res.items():
            say("%-22s %s" % (k, v))
        if res.get("bodyparts3d") == "done":
            try:
                from .stdbuild import build_all
                for line in build_all(dest):
                    say(line)
            except ImportError:
                pass
        return 0 if all(v == "done" or v.startswith("by hand") for v in res.values()) else 2
    if cmd == "build":
        if "reference" in argv:      # the body the pipeline places on your scanned bones, from Z-Anatomy with Blender
            from .refbuild import build as build_reference
            return 0 if build_reference(dest, say) else 2
        from .stdbuild import build_all
        for line in build_all(dest):
            say(line)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
