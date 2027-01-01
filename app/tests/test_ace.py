#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
"""The one test, the same file on Mac and Windows. No real scan: the picture stacks are made up by make_stack.py.
Prints one line per check and ends 0 only if all pass."""
import glob, hashlib, importlib.util, json, os, shutil, struct, subprocess, sys, tempfile, threading, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
T = tempfile.mkdtemp(prefix="acetest-")
try:
    import pydicom
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--target", os.path.join(T, "lib"), "pydicom"])
    sys.path.insert(0, os.path.join(T, "lib")); os.environ["PYTHONPATH"] = os.path.join(T, "lib")
    import pydicom
sys.path.insert(0, HERE)
import make_stack
DATA = make_stack.make_all(os.path.join(T, "data"))
APP = os.path.join(T, "app"); shutil.copytree(ROOT, APP, ignore=shutil.ignore_patterns("__pycache__", "viewer", "tests", "src"))
ACE = os.path.join(APP, "ace.py")
spec = importlib.util.spec_from_file_location("ace_under_test", ACE); ace = importlib.util.module_from_spec(spec); spec.loader.exec_module(ace)
FAIL = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + ("  " + str(extra)[:600] if extra and not ok else ""), flush=True)
    if not ok: FAIL.append(name)
def run(*args, script=ACE, **env):
    p = subprocess.run([sys.executable, script] + list(args), capture_output=True, text=True, timeout=300, env=dict(os.environ, **env))
    return p.returncode, p.stdout + p.stderr
def j(*p):
    with open(os.path.join(*p), encoding="utf-8") as f: return json.load(f)

print("on", sys.platform, "python", sys.version.split()[0], "pydicom", pydicom.__version__)
# 1. one public DICOM study, as a folder
study = os.path.join(T, "study")
with zipfile.ZipFile(os.path.join(DATA, "mr-series.zip")) as z: z.extractall(study)
out = os.path.join(T, "o-study"); code, text = run(study, "--no-window", "--no-update", "--out", out)
sc = j(out, "person", "scans.json")["scans"]; body = j(out, "person", "body.json")
check("study: 27 slices placed", code == 0 and sum(len(s["slices"]) for s in sc) == 27, text)
check("study: age and sex read, height named missing", body["age"] == 70 and body["sex"] == "male" and body["weight_g"] == 90718 and "height (PatientSize)" in text, body)
check("study: slices in order along the stack", [s["n"] for s in sc[0]["slices"]] == list(range(1, 28)))
check("study: viewer folder whole", all(os.path.isfile(os.path.join(out, "person", f)) for f in ["parts.json", "parts.glb", "scans.json", sc[0]["slices"][0]["file"]]) and len(os.listdir(os.path.join(out, "originals", "s01-001"))) == 27)
names = ""
for f in ("person/scans.json", "person/body.json", "report.txt"):
    names += open(os.path.join(out, f), encoding="utf-8").read()
ds = pydicom.dcmread(glob.glob(os.path.join(study, "*.dcm"))[0])
check("study: no patient id in the written files", str(ds.PatientID) not in names)
# 2. one zip
out2 = os.path.join(T, "o-zip"); code, text = run(os.path.join(DATA, "mr-series.zip"), "--no-window", "--no-update", "--out", out2)
check("zip: same as the folder", code == 0 and sum(len(s["slices"]) for s in j(out2, "person", "scans.json")["scans"]) == 27, text)
code, text = run(os.path.join(DATA, "mr-series.zip"), "--no-window", "--no-update", "--out", out2)
check("zip: second run into the same folder does not pile up", len(glob.glob(os.path.join(out2, "person", "slices", "*"))) == 27)
out3 = os.path.join(T, "o-pt"); code, text = run(os.path.join(DATA, "pt-one.dcm"), "--no-window", "--no-update", "--out", out3)
b = j(out3, "person", "body.json"); check("all four tags read", (b["age"], b["sex"], b["height_mm"], b["weight_g"]) == (60, "female", 1600, 65000) and "VITALS" not in text, b)
# 3. a folder of screenshots
shots = os.path.join(T, "shots"); os.makedirs(shots)
for k, s in enumerate(sc[0]["slices"][:3]): shutil.copy(os.path.join(out, "person", s["file"]), os.path.join(shots, "screen %d.png" % k))
out4 = os.path.join(T, "o-shots"); code, text = run(shots, "--no-window", "--no-update", "--out", out4)
check("screenshots: taken, vitals asked", code == 0 and len(j(out4, "person", "scans.json")["pictures"]) == 3 and "VITALS NEEDED: age, sex, height_mm, weight_g" in text, text)
rep = j(out, "intake.json")
check("intake check: series counted, order and left-right from headers, spacing read", len(rep["check"]) == 1 and rep["check"][0]["spacing_mm"] and rep["check"][0]["left_right"].startswith("from") and "INTAKE CHECK: 1 series" in names, rep["check"])
check("pictures only: spacing marked estimated", all(x["spacing"] == "estimated" for x in j(out4, "person", "scans.json")["pictures"]) and any("estimated" in x for x in j(out4, "intake.json")["lacking"]))
gap = os.path.join(T, "gap"); shutil.copytree(study, gap); files = sorted(glob.glob(os.path.join(gap, "*.dcm")), key=lambda f: int(pydicom.dcmread(f).InstanceNumber))
os.remove(files[4]); o6 = os.path.join(T, "o-gap"); code, text = run(gap, "--no-window", "--no-update", "--out", o6)
check("intake check: a hole in a stack is named", "missing inside the stack" in text, text)
stop, _ = ace.preflight(os.path.join(T, "o-pre"), [os.path.join(T, "not-there")])
check("preflight: a missing input stops in one line", len(stop) == 1 and "Not found" in stop[0], stop)
# 4. broken files
bad = os.path.join(T, "bad"); os.makedirs(bad)
good = open(glob.glob(os.path.join(study, "*.dcm"))[0], "rb").read()
png = open(os.path.join(shots, "screen 0.png"), "rb").read()
for n, data in (("empty.dcm", b""), ("cut.dcm", good[:len(good) - 5000]), ("junk.dcm", os.urandom(4000)), ("cut.zip", b"PK\x03\x04" + os.urandom(300)), ("cut.png", png[:len(png) // 2])):
    open(os.path.join(bad, n), "wb").write(data)
out5 = os.path.join(T, "o-bad"); code, text = run(bad, "--no-window", "--no-update", "--out", out5)
check("broken: all 5 named, no crash", code == 2 and "Traceback" not in text and all(n in text for n in ("empty.dcm", "cut.dcm", "junk.dcm", "cut.zip", "cut.png")), text)
open(os.path.join(bad, "ok.dcm"), "wb").write(good)
code, text = run(bad, "--no-window", "--no-update", "--out", os.path.join(T, "o-bad2"))
check("broken: the good file beside them still goes in", code == 0 and "DICOM files read: 1." in text, text)
evil = os.path.join(T, "evil.zip")
with zipfile.ZipFile(evil, "w") as z: z.writestr("../../escaped.dcm", good); z.writestr("/abs.dcm", good)
run(evil, "--no-window", "--no-update", "--out", os.path.join(T, "o-evil"))
check("zip cannot write outside", not glob.glob(os.path.join(T, "**", "escaped.dcm"), recursive=True))
# 5. portal route and the local page
dl = os.path.join(T, "Downloads"); os.makedirs(dl); shutil.copy(os.path.join(DATA, "mr-series.zip"), dl)
check("portal: finds the new download", [os.path.basename(x) for x in ace.downloads_since(0, dl)] == ["mr-series.zip"])
def serve(out, paths, downloads=None):
    s = ace.make_server(out, paths, downloads); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
def post(url, body, **head):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=head), timeout=120); return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, {}
os.makedirs(os.path.join(T, "o-srv")); s = serve(os.path.join(T, "o-srv"), [], dl)
check("page: wrong key refused", post(s.url.rsplit("/", 2)[0] + "/nope/run", {})[0] == 403)
check("page: other host refused", post(s.url + "run", {}, Host="evil.example")[0] == 403)
check("page: other origin refused", post(s.url + "run", {}, Origin="http://evil.example")[0] == 403)
code, r = post(s.url + "run", {"paths": [study]}); check("page: cannot be told to read any folder", r.get("dicom") == 0, r)
code, r = post(s.url + "run", {"paths": [os.path.join(dl, "mr-series.zip")]}); check("page: reads the download the person picked", r.get("dicom") == 27, r)
s.shutdown(); s.server_close()
o7 = os.path.join(T, "o-resume"); os.makedirs(os.path.join(o7, "incoming"))
shutil.copy(os.path.join(DATA, "mr-series.zip"), os.path.join(o7, "incoming"))
json.dump({"paths": [], "since": 0, "done": False}, open(os.path.join(o7, "state.json"), "w"))
s = serve(o7, [], dl); code, r = post(s.url + "start", {}); check("resume: goes on from the copied files", r.get("dicom") == 27, r)
line = json.load(urllib.request.urlopen(s.url + "progress"))["line"]; check("progress: one line says the step", line.startswith("Step 5 of 5: done"), line)
s.shutdown(); s.server_close()
# 6. the pop-up, phone size
from playwright.sync_api import sync_playwright
os.makedirs(os.path.join(ROOT, "tests", "proof"), exist_ok=True)
with sync_playwright() as p:
    br = p.chromium.launch(); 
    try:
        pg = br.new_page(viewport={"width": 390, "height": 844}); pg.set_default_timeout(30000); errors = []; pg.on("pageerror", lambda e: errors.append(str(e)))
        o = os.path.join(T, "o-pop"); os.makedirs(o); s = serve(o, [shots]); pg.goto(s.url)
        pg.wait_for_selector(".acv", timeout=60000)
        check("pop-up opens for screenshots", pg.is_visible(".acv"))
        pg.evaluate("document.fonts.ready")
        check("pop-up: EB Garamond loaded", pg.evaluate("document.fonts.check('17px \"ACE Garamond\"')"))
        pg.screenshot(path=os.path.join(ROOT, "tests", "proof", "popup-%s.png" % sys.platform))
        check("pop-up: no sideways scroll", pg.evaluate("document.querySelector('.acv').scrollWidth <= document.querySelector('.acv').clientWidth+1 && document.documentElement.scrollWidth <= 390"))
        small = pg.evaluate("[...document.querySelectorAll('.acv button,.acv .acv-btn,.acv input')].filter(e=>e.offsetParent).map(e=>[e.textContent||e.name,e.getBoundingClientRect().height]).filter(x=>x[1]<43)")
        check("pop-up: tap targets 44 px", not small, small)
        check("pop-up: Save and Skip on the first screen", pg.evaluate("[...document.querySelectorAll('.acv button[type=submit],[data-skip]')].every(e=>e.getBoundingClientRect().bottom<=innerHeight)"))
        pg.set_input_files("[data-pick] >> nth=0", os.path.join(shots, "screen 0.png"))
        check("pop-up: one picture added", "1 picture added" in pg.inner_text("[data-count]"))
        pg.fill("input[name=dob]", "1980-01-01"); pg.fill("input[name=weight]", "9999"); pg.click(".acv button[type=submit]")
        check("pop-up: silly weight refused", "Check the weight" in pg.inner_text(".acv-err"))
        pg.fill("input[name=weight]", "150"); pg.fill("input[name=ft]", "5"); pg.fill("input[name=in]", "6")
        pg.click("text=Other / rather not say"); pg.click(".acv button[type=submit]")
        check("pop-up: asks which standard body", "Pick which standard body" in pg.inner_text(".acv-err"))
        pg.click("text=Female body"); pg.click(".acv button[type=submit]")
        pg.wait_for_function("document.querySelector('#log').textContent.includes('Saved: age')", timeout=60000)
        b = j(o, "person", "body.json")
        check("pop-up: values saved", b["sex"] == "female" and b["height_mm"] == 1676 and b["weight_g"] == 68039 and b["age"] >= 46, b)
        check("pop-up: the added picture joined the others", len(j(o, "person", "scans.json")["pictures"]) == 4)
        for how, act in (("X", lambda: pg.click(".acv-x")), ("tap away", lambda: pg.mouse.click(3, 3)), ("Skip", lambda: pg.click("[data-skip]"))):
            pg.evaluate("() => { localStorage.clear(); window.R=null; ACEVitals.open({have:{sex:'male'},on:'2026-01-01'}).then(r=>{window.R=r}); }")
            if how == "X": check("pop-up: asks only what is missing", pg.locator(".acv >> text=Female").count() == 0 and pg.locator("input[name=dob]").count() == 1)
            act(); pg.wait_for_function("window.R", timeout=10000); r = pg.evaluate("window.R")
            check("pop-up: %s closes, average used and said" % how, not pg.is_visible(".acv") and r["height_mm"] == 1760 and "average" in r["note"], r)
        check("pop-up: does not open when nothing is missing", pg.evaluate("ACEVitals.open({have:{age:1,sex:'male',height_mm:1,weight_g:1}}).then(()=>!document.querySelector('.acv'))"))
        check("page: no script errors", not errors, errors)
        s.shutdown(); s.server_close()
    finally:
        br.close()
# 7. updates
U = os.path.join(T, "upd"); os.makedirs(U); app = os.path.join(T, "app2"); shutil.copytree(ROOT, app, ignore=shutil.ignore_patterns("__pycache__", "viewer", "tests", "src"))
_v = [int(x) for x in ace.VERSION.split(".")]; V1, V2, V3, V4 = ("%d.%d.%d" % (_v[0], _v[1], _v[2] + k) for k in (1, 2, 3, 4))   # fake newer versions, always newer than the program
me = os.path.join(app, "ace.py"); src = open(me, "rb").read(); V = ace.VERSION.encode()
def publish(version, data, sha=None):
    open(os.path.join(U, "ace.py"), "wb").write(data)
    json.dump({"version": version, "url": "ace.py", "sha256": sha or hashlib.sha256(data).hexdigest()}, open(os.path.join(U, "version.json"), "w"))
def address(url): json.dump({"version_url": url}, open(os.path.join(app, "settings.json"), "w"))
def ver(f=me): return run("--version", script=f)[1].strip()
import pathlib
address(pathlib.Path(U, "version.json").as_uri())
new = lambda v: src.replace(b'VERSION = "%s"' % V, b'VERSION = "%s"' % v.encode())
args = (os.path.join(DATA, "pt-one.dcm"), "--no-window", "--out", os.path.join(T, "o-up"))
publish(V1, new(V1)); code, text = run(*args, script=me)
check("update: newer version taken and used", code == 0 and "Updated to " + V1 in text and "ACE intake " + V1 in text and ver() == V1 and ver(me + ".prior") == ace.VERSION, text)
publish(V2, new(V2).replace(b"def self_check():", b"def self_check():\n    raise SystemExit(1)\ndef _old():"))
code, text = run(*args, script=me); check("failed update: its own check fails, stays on the first update", code == 0 and "failed its own check" in text and ver() == V1 and "ACE intake " + V1 in text, text)
publish(V3, new(V3), sha="0" * 64); code, text = run(*args, script=me)
check("failed update: wrong checksum refused", "did not match its checksum" in text and ver() == V1, text)
publish(V4, new(V4).replace(b"    out = new_out(a.out or again)\n", b"    raise RuntimeError('broken in use')\n"))
code, text = run(*args, script=me); check("failed update: passes its check then breaks, goes back by itself", code == 0 and "Went back to " + V1 in text and ver() == V1, text)
address("http://127.0.0.1:9/version.json"); code, text = run(*args, script=me); check("offline: still works", code == 0 and "Could not check for updates" in text, text)
address("http://example.com/version.json"); code, text = run(*args, script=me); check("update address must be https", code == 0 and "Could not check" in text, text)
# 8. the starter for this system
env = dict(ACE_VENV=os.path.join(T, "venv"))
cmd = ["cmd", "/c", os.path.join(app, "ace.bat"), "--version"] if os.name == "nt" else ["bash", os.path.join(app, "ace.command"), "--version"]
address("")
p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=dict({k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, **env))
check("starter: sets up pydicom and runs", p.returncode == 0 and V1 in p.stdout, p.stdout[-600:] + p.stderr[-600:])
open(me, "wb").write(b"this is broken(")
p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=dict(os.environ, **env))
check("starter: broken program goes back to the last working one", p.returncode == 0 and "Went back" in p.stdout, p.stdout + p.stderr)
shutil.rmtree(T, ignore_errors=True)
print("RESULT", "all passed" if not FAIL else "%d failed: %s" % (len(FAIL), ", ".join(FAIL)))
sys.exit(1 if FAIL else 0)
