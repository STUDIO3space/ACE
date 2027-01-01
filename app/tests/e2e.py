#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
"""End to end with the real viewer, public scans only: intake -> placing -> viewer folder -> standard body and the scans on screen.
Usage: python tests/e2e.py VIEWER_APP_FOLDER   (the viewer is read where it is; its own person folders are never served)
Env:   ACE_PLACE_PYTHON = a Python that has TotalSegmentator (else the placing cases say SKIP, never PASS)
Cases: 1. made-up MR stack (cannot be placed: must say so on screen and not draw it on the body)
       2. made-up CT stack (must be placed on the standard body; error in mm is printed and gated)"""
import functools, json, os, subprocess, sys, tempfile, threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); APP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "viewer"))
T = tempfile.mkdtemp(prefix="acee2e-")
STD = os.path.join(os.environ.get("ACE_MATERIALS") or os.path.join(os.path.expanduser("~"), "ACE", "materials"), "built", "std")
if not os.path.isfile(os.path.join(STD, "std.json")):
    print("SKIP: the standard body is not built on this computer (press Get the materials in look.py, or: ace materials get bodyparts3d). This test did NOT run."); sys.exit(0)
sys.path.insert(0, HERE)
import make_stack
DATA = make_stack.make_all(os.path.join(T, "data"))
ACE = os.path.join(ROOT, "ace.py")
fails = []
def check(ok, text):
    print(("PASS " if ok else "FAIL ") + text); (ok or fails.append(text))
def ace(src, out):
    return subprocess.run([sys.executable, ACE, src, "--no-window", "--no-update", "--out", out, "--vitals", "skip"],
                          capture_output=True, text=True, env=dict(os.environ, ACE_VIEWER=APP))

def view(out, expect):
    """Open the viewer on the person folder in `out`; returns (counts, caption text)."""
    class H(SimpleHTTPRequestHandler):
        extensions_map = dict(SimpleHTTPRequestHandler.extensions_map, **{".js": "text/javascript"})
        def log_message(self, *a): pass
        def translate_path(self, path):
            clean = path.split("?")[0]
            if clean.startswith("/std/"):                      # the standard body is built on this computer, not shipped
                self.directory = STD; return super().translate_path(clean[len("/std"):])
            if clean.startswith("/person/"):
                self.directory = os.path.join(out, "person"); return super().translate_path(clean[len("/person"):])
            self.directory = APP
            got = super().translate_path(clean)
            return os.path.join(T, "blocked") if os.path.relpath(got, APP).startswith("person" + "-") or os.path.relpath(got, APP).startswith("person" + os.sep) else got
    s = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=APP)); threading.Thread(target=s.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--use-angle=metal", "--ignore-gpu-blocklist", "--enable-gpu"] if sys.platform == "darwin" else [])
        try:
            pg = br.new_page(viewport={"width": 390, "height": 844}); errors = []
            pg.on("pageerror", lambda e: errors.append(str(e))); pg.on("console", lambda m: m.type in ("error", "warning") and errors.append(m.text))
            bad = []; pg.on("response", lambda r: r.status >= 400 and bad.append(r.url.split("/", 3)[3]))
            pg.goto("http://127.0.0.1:%d/index.html?nosw=1&mode=images" % s.server_address[1])
            pg.wait_for_function("window.__aceTest && window.__aceTest.person() && window.__aceTest.partCount() > 0", timeout=90000)
            pg.wait_for_timeout(6000)
            n = pg.evaluate("""({std: window.__aceTest.partCount(), slices: window.__aceTest.person().scans.reduce((a,s)=>a+s.slices.length,0),
                planes: (window.__aceTest.planes()||{children:[]}).children.length,
                loaded: (window.__aceTest.planes()||{children:[]}).children.filter(m=>m.material.uniforms.map.value.image).length,
                centre: (()=>{const g=window.__aceTest.planes(); if(!g||!g.children.length) return null; const a=[0,0,0]; let k=0;
                  for(const m of g.children){const p=m.geometry.getAttribute('position'); for(let i=0;i<4;i++){a[0]+=p.getX(i);a[1]+=p.getY(i);a[2]+=p.getZ(i);k++}} return a.map(v=>v/k)})(),
                say: document.getElementById('say').textContent,
                gl: (()=>{const g=document.createElement('canvas').getContext('webgl2'),x=g.getExtension('WEBGL_debug_renderer_info');return g.getParameter(x?x.UNMASKED_RENDERER_WEBGL:g.RENDERER)})()})""")
            os.makedirs(os.path.join(HERE, "proof"), exist_ok=True)
            pg.screenshot(path=os.path.join(HERE, "proof", expect + ".png"))
            other = [b for b in bad if not b.startswith("person/dims/")]; errors = [e for e in errors if "404" not in e and "no dimensions for this person" not in e and "GL Driver Message" not in e]
            return n, errors, other
        finally:
            br.close(); s.shutdown()

# ---- case 1: the made-up MR stack. Landmarks cannot be found in three thin localizer planes: it must say so.
out1 = os.path.join(T, "o1")
p = ace(os.path.join(DATA, "mr-series.zip"), out1)
check(p.returncode == 0 and "27 slices placed" in p.stdout and "cannot be shown" not in p.stdout, "connect -> all series in")
pl = json.load(open(os.path.join(out1, "person", "placement.json")))
check(not pl["all_placed"] and all(s["reason"] for s in pl["studies"]), "study that cannot be placed says why: " + "; ".join(s["reason"][:140] for s in pl["studies"]))
n, errors, other = view(out1, "viewer")
print(n)
check(n["std"] > 50, "standard body in place")
check(n["slices"] == 27 and n["loaded"] == n["planes"], "scans loaded in the viewer (27 slices known; a scan that is not placed is not drawn on the body)")
check(n["planes"] == 0 and "Not placed on the body" in n["say"], "unplaced scan is said on screen and not drawn in a wrong place")
check(not errors and not other, "no other errors or missing files" if not errors and not other else "errors " + str(errors[:5] + other))

# ---- case 2: the made-up CT stack, placed on the standard body
tool = os.environ.get("ACE_PLACE_PYTHON") or sys.executable
have = subprocess.run([tool, "-c", "import totalsegmentator, nibabel, torch"], capture_output=True).returncode == 0
if not have:
    print("SKIP placed case: TotalSegmentator is not installed for %s (pip install TotalSegmentator). This case did NOT run." % tool)
else:
    ct = os.path.join(T, "ct"); __import__("shutil").copytree(os.path.join(DATA, "ct-series"), ct)
    out2 = os.path.join(T, "o2")
    p = ace(ct, out2); print(p.stdout[-600:] if p.returncode else "")
    pl = json.load(open(os.path.join(out2, "person", "placement.json"))); st = pl["studies"][0]
    check(st["status"] == "placed", "public CT placed on the standard body" + ("" if st["status"] == "placed" else ": " + st["reason"]))
    if st["status"] == "placed":
        print("ERROR IN MM: landmark fit %.1f mm rms, leave-one-out %.1f mm mean (max %.1f), %d landmarks, turn %.1f deg, size ratio %.2f"
              % (st["rms_mm"], st["loo_mean_mm"], st["loo_max_mm"], len(st["landmarks"]), st["turn_deg"], st["size_ratio"]))
        check(st["loo_mean_mm"] <= pl["max_error_mm"] and st["turn_deg"] < 45, "placing error %.1f mm is inside the limit of %.0f mm" % (st["loo_mean_mm"], pl["max_error_mm"]))
        n2, errors2, other2 = view(out2, "viewer-placed")
        print(n2)
        c = n2["centre"]
        check(n2["planes"] > 0 and n2["loaded"] == n2["planes"] and "Not placed on the body" not in n2["say"], "placed scan drawn on the viewer, nothing said as unplaced")
        check(c is not None and abs(c[0]) < 150 and -700 < c[1] < -150 and abs(c[2]) < 150, "placed scan stands in the trunk of the standard body (app mm %s)" % ([round(v) for v in c] if c else None))
        check(not errors2 and not other2, "no other errors or missing files (placed case)")
print("ALL PASS" if not fails else "FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
