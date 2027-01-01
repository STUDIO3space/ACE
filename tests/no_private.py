# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""THE WALL: the program and anyone's private data never mix.

Run before every commit:   python tests/no_private.py          (the pre-commit hook does it: tools/install-hooks.py)
Scans every file in the folder (and, if there is a .git, every line of the git history) for things that must
never be in a public program: user paths, machine and network addresses, e-mail addresses, any scan or mesh file,
patient-style identifiers, DICOM files, files over 1 MB that are not libraries.
It also reads an optional private deny-list kept OUTSIDE the repo (file named in env ACE_DENYLIST, or
~/.ace-denylist.txt, one word per line: names, machine names, anything only you know). That list is never committed.
Exit code 0 = clean. Anything else = do not commit.
"""
import gzip, hashlib, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", ".venv", "ace-work", ".pytest_cache", "node_modules", ".ace"}
# patterns are built from pieces so this file does not match itself
PATTERNS = {
    "windows user path": r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"']+",
    "mac user path": r"/Users/[A-Za-z0-9._-]+/",
    "linux home path": r"/home/[A-Za-z0-9._-]+/",
    "mounted volume path": r"/Volumes/[A-Za-z0-9._ -]+",
    "ipv4 address": r"(?<![\d.])(?!1\.2\.)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d]|\.\d)",
    "ipv6 address": r"\b(?:[0-9a-f]{1,4}:){5,7}[0-9a-f]{1,4}\b",
    "e-mail address": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}\b",
    "private network name": r"\.(?:ts\.net|local|lan|internal)\b|tail" + "scale",
    "patient id style": r"\b(?:MRN|PatientID|PatientName|AccessionNumber)\s*[:=]\s*\S+",
    "private key or token": r"-----BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}",
}
ALLOWED_EMAIL = re.compile(r"noreply@(?:anthropic\.com|github\.com)|users\.noreply\.github\.com")
ALLOWED_IP = {"0.0.0.0", "127.0.0.1", "255.255.255.255"}
BINARY_OK = (".png", ".gif", ".ico")                 # pictures: docs only, checked by name below
# names that must never come back (built from pieces so this file does not hold them)
NEVER = tuple("-".join(w) for w in (("leg", "axis"), ("forearm", "axis"), ("whole", "part", "gate"), ("loose", "before", "build"))) + ("LICENSE-" + "CHOOSE.md", "LICENSE-" + "CHOICE.md")
MEDICAL_FILES = (".dcm", ".nii", ".nii.gz", ".mgz", ".nrrd", ".mha", ".mhd", ".stl", ".obj", ".ply", ".npy", ".npz")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def denylist():
    p = os.environ.get("ACE_DENYLIST") or os.path.join(os.path.expanduser("~"), ".ace-denylist.txt")
    if os.path.isfile(p):
        return [w.strip() for w in open(p, encoding="utf-8") if w.strip() and not w.startswith("#")]
    return []


def scan_text(label, text, deny, problems):
    for i, line in enumerate(text.splitlines(), 1):
        for kind, rx in PATTERNS.items():
            for m in re.finditer(rx, line, re.I if kind == "patient id style" else 0):
                s = m.group(0)
                if kind == "e-mail address" and ALLOWED_EMAIL.search(line[m.start():m.start() + len(s) + 24]):
                    continue
                if kind == "ipv4 address" and (s in ALLOWED_IP or re.fullmatch(r"\d+\.\d+\.\d+\.\d+", s) and re.search(r"(?:version|v|==|>=|<=|~=)\s*" + re.escape(s), line)):
                    continue
                problems.append("%s:%d  %s" % (label, i, kind))   # the matched text is never printed
        low = line.lower()
        for w in deny:
            if w.lower() in low:
                problems.append("%s:%d  deny-list word" % (label, i))


def scan_tree():
    problems, deny = [], denylist()
    n = 0
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".venv")]
        for f in files:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            n += 1
            low = f.lower()
            if any(part in NEVER for part in rel.split("/")):
                problems.append("%s  a name that must never be in the package" % rel)
                continue
            if low.endswith(MEDICAL_FILES):
                problems.append("%s  scan or mesh file: the package holds code only, materials are links (MATERIALS.md)" % rel)
                continue
            if os.path.getsize(p) > 1 << 20 and not rel.startswith("app/viewer/lib/"):
                problems.append("%s  file over 1 MB that is not a library" % rel)
                continue
            if low.endswith(BINARY_OK + (".jpg", ".webp")) or low.endswith(".gz"):
                if rel.startswith("pipe-1229/page/") and low.endswith(".gz"):      # the packed page code: its text is checked too
                    scan_text(rel, gzip.decompress(open(p, "rb").read()).decode("utf-8", "replace"), deny, problems)
                    continue
                if rel.startswith(("docs/", "app/viewer/icon", "pipe-1229/page/icon")) or low.endswith(".ico"):
                    continue
                problems.append("%s  picture or archive outside docs/" % rel)
                continue
            if rel.startswith(("app/viewer/lib/", "pipe-1229/page/lib/", "pipe-1229/page/bvhworker.min")) or low.endswith((".woff2", ".wasm")):
                continue        # published libraries and fonts, named in THIRD-PARTY.md
            try:
                text = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                problems.append("%s  unknown binary file" % rel)
                continue
            scan_text(rel, text, deny, problems)
    return problems, n


def scan_history():
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        return [], 0
    out = subprocess.run(["git", "-C", ROOT, "log", "--all", "-p", "--no-color", "--format=commit %H%n%an <%ae>%n%cn <%ce>%n%s"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    problems = []
    scan_text("git-history", out, denylist(), problems)
    return problems, out.count("\ncommit ") + (1 if out.startswith("commit") else 0)


def main():
    p1, n = scan_tree()
    p2, c = scan_history()
    problems = p1 + p2
    print("no_private: %d files and %d commits scanned, %d problems" % (n, c, len(problems)))
    for p in problems[:50]:
        print("  PROBLEM", p)
    return 1 if problems else 0


def test_nothing_private():          # so `pytest` runs it too
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
