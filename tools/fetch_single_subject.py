# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""Download the public Spine Generic single-subject T2w neck scans (one healthy volunteer at many scanners, CC BY 4.0)
from the project's public mirror into a folder (NOT into this repository). Every file is checked against the sha256 inside its git-annex key.
usage: python tools/fetch_single_subject.py OUTDIR"""
import hashlib, json, os, re, sys, urllib.request
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "ace-anatomy"}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=300).read()
tree = json.loads(get("https://api.github.com/repos/spine-generic/data-single-subject/git/trees/master?recursive=1"))["tree"]
MIRROR = "https://object-arbutus.alliancecan.ca/4f21233170e74c7d8653d790029d4ce2:def-jcohen-data-single-subject/"
n_ok = 0
paths = sorted(t["path"] for t in tree if re.fullmatch(r"sub-[^/]+/anat/sub-[^/]+_T2w\.nii\.gz", t["path"]))
for p in paths:
    dest = os.path.join(OUT, os.path.basename(p))
    if os.path.isfile(dest):
        n_ok += 1; continue
    key = get("https://raw.githubusercontent.com/spine-generic/data-single-subject/master/" + p).decode().strip().split("/")[-1]
    want = re.search(r"--([0-9a-f]{64})", key).group(1)
    data = get(MIRROR + key)
    if hashlib.sha256(data).hexdigest() != want:
        print("HASH MISMATCH", os.path.basename(p)); continue
    open(dest, "wb").write(data); n_ok += 1
print("fetched and verified %d of %d" % (n_ok, len(paths)))
