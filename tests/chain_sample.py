# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""The whole chain on the public Spine Generic scan (fetched by `ace materials get spine-generic-single`), import to page. Prints one line per step: PASS/FAIL, and N of N at the end.
usage: python tests/chain_sample.py [WORKDIR] [--cpu]
Needs TotalSpineSeg installed (see docs/PLUGINS.md; set ACE_TOTALSPINESEG if it is not on PATH). --cpu hides the graphics card."""
import json, os, sys, time, platform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if "--cpu" in sys.argv:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
work = args[0] if args else os.path.join(ROOT, "ace-work", "chain")
from ace.study import Study
from ace import importer, segment, model, normal, compare, view

st = Study(work)
from ace import materials
scan = os.path.join(materials.home(), "spine-generic-single", "sub-douglas_T2w.nii.gz")
if not os.path.isfile(scan):
    sys.exit("Get the public scan first:  ace materials get spine-generic-single")
results, t0 = [], time.time()


def step(name, fn):
    t = time.time()
    try:
        info = fn()
        results.append((name, True, info, time.time() - t))
        print("PASS %-9s %6.0fs  %s" % (name, time.time() - t, info), flush=True)
    except Exception as e:
        results.append((name, False, "%s: %s" % (type(e).__name__, str(e)[:200]), time.time() - t))
        print("FAIL %-9s %s" % (name, results[-1][2]), flush=True)


step("import", lambda: importer.import_study(st, scan, profile={"sex": "M", "age": 38, "height_cm": 175})["shape"])
step("segment", lambda: segment.run_plugins(st, ["totalspineseg"])[0] or (_ for _ in ()).throw(RuntimeError("no plug-in ran")))
step("model", lambda: model.build_meshes(st))
step("normal", lambda: [(r["source"], len(r["measures"])) for r in normal.run(st, ["spine-generic-single", "spine-generic-multi"], log=lambda *_: None)])
step("measure", lambda: len(compare.measure(st)))
step("compare", lambda: {k: v for k, v in compare.compare(st).items() if k.startswith("n_")})
step("view", lambda: os.path.getsize(view.build_page(st)))
ok = sum(1 for r in results if r[1])
summary = {"passed": ok, "of": len(results), "seconds": round(time.time() - t0), "python": platform.python_version(),
           "os": platform.system(), "cuda_visible": os.environ.get("CUDA_VISIBLE_DEVICES", "default"),
           "steps": [{"step": n, "ok": o, "info": str(i), "s": round(s)} for n, o, i, s in results]}
json.dump(summary, open(os.path.join(work, "chain_result.json"), "w"), indent=1)
print("chain: %d of %d steps passed" % (ok, len(results)))
sys.exit(0 if ok == len(results) else 1)
