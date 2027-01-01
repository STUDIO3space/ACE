# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace: command line. One folder per study; every step reads and writes plain files there."""
import argparse, json, os, sys
from . import NOTICE, __version__
from .study import Study


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    import os
    if os.environ.get("ACE_GUARD_ROOT"):      # the guard is on for this process (ace/guard.py)
        from . import guard
        guard.install_from_env()
    if argv and argv[0] == "start":       # the one start: scans in, traced, points database, level 1, merge, body (see README)
        if "--detach" in argv:           # a start that survives its parent: WMI on Windows, setsid elsewhere (ace/detach.py); same command, output in WORK/start.out
            import os
            from . import detach
            rest = [a for a in argv if a != "--detach"]; work = rest[rest.index("--work") + 1] if "--work" in rest else "."
            print(detach.spawn([sys.executable, "-c", "import sys; from ace.cli import main; sys.argv[0] = \"ace\"; sys.exit(main())"] + rest, os.path.join(work, "start.out")))
            return 0
        from .pipeline.start import main as start_main
        return start_main(argv[1:])
    if argv and argv[0] == "reference":   # the reference body tables the merge needs, for M and F (its own options)
        from .pipeline.reference import main as reference_main
        return reference_main(argv[1:])
    if argv and argv[0] == "page":        # one body in, one finished page folder out, with the page checks and one picture sheet
        import subprocess                    # ready.py is a program of its own, it reads its own arguments
        return subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page', 'ready.py')] + argv[1:]).returncode
    ap = argparse.ArgumentParser(prog="ace", description="ACE, Anatomical Comparison Environment. " + NOTICE)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("page", help="one body in, one finished page folder out + page checks + picture sheet (ace page BODY.pkl male|female OUT --person ID --scans DIR --refs DIR)")
    sub.add_parser("start", help="the one start: scans in, traced, points database, level 1, merge, body (ace start --work DIR NAME=SCANFOLDER:M|F ...)")

    def study_arg(p):
        p.add_argument("--study", default="ace-work/study", help="folder for this study (default ace-work/study)")

    p = sub.add_parser("import", help="DICOM folder/CD/zip, NIfTI, or pictures (with --spacing)")
    p.add_argument("path"); study_arg(p)
    p.add_argument("--spacing", type=float, help="pictures only: mm per pixel")
    p.add_argument("--slice-spacing", type=float, help="pictures only: mm between pictures")
    p.add_argument("--series", type=int, help="DICOM: which series (0 = the one with most images)")
    p.add_argument("--sex"); p.add_argument("--age", type=float); p.add_argument("--height-cm", type=float)
    p.add_argument("--date", help="scan date YYYY-MM-DD (DICOM has it)"); p.add_argument("--scan-type", choices=["MRI", "CT", "XRAY"])
    p.add_argument("--position", choices=["lying", "standing", "unknown"])

    p = sub.add_parser("plugins", help="list segmentation plug-ins, their licences, and whether they are installed")
    p = sub.add_parser("segment", help="run segmentation plug-ins"); study_arg(p)
    p.add_argument("--plugin", action="append", help="name (repeatable). Default: every installed default plug-in")
    p.add_argument("--i-accept-license", action="store_true", help="needed for non-commercial plug-ins you installed yourself")

    p = sub.add_parser("model", help="make meshes with how sure"); study_arg(p)
    p = sub.add_parser("normal", help="get reference data from open databases"); study_arg(p)
    p.add_argument("--source", action="append"); p.add_argument("--list", action="store_true")
    p = sub.add_parser("compare", help="measure and compare"); study_arg(p)
    p.add_argument("--no-mirror", action="store_true", help="skip the left-right mirror test (then no left-right result is shown)")
    p = sub.add_parser("view", help="write the one-file page"); study_arg(p); p.add_argument("--out")
    p = sub.add_parser("run", help="the whole chain: import to page")
    p.add_argument("path"); study_arg(p)
    p.add_argument("--spacing", type=float); p.add_argument("--slice-spacing", type=float)
    p.add_argument("--sex"); p.add_argument("--age", type=float); p.add_argument("--height-cm", type=float)
    p.add_argument("--date"); p.add_argument("--scan-type", choices=["MRI", "CT", "XRAY"]); p.add_argument("--position", choices=["lying", "standing", "unknown"])
    p.add_argument("--source", action="append"); p.add_argument("--plugin", action="append")
    p = sub.add_parser("calibrate", help="scan-to-scan error floor from several scans of one person (STUDY folders)")
    p.add_argument("studies", nargs="+"); p.add_argument("--out", required=True)
    p = sub.add_parser("change", help="compare two studies of the same person over time (OLDER NEWER)")
    p.add_argument("older"); p.add_argument("newer")
    p = sub.add_parser("intake", help="level 1 intake: any health file -> one internal record"); study_arg(p)
    p.add_argument("path")
    sub.add_parser("reference", help="make the reference body tables the merge needs (std_parts, contacts, encl, mirror, parts) for M and F (ace reference [--sex M|F] [--out DIR])")
    p = sub.add_parser("materials", help="get the materials: public scans, bodies and models, from their official places (list | show | get | build)")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)

    if a.cmd == "materials":
        from . import materials
        return materials.main(a.rest)

    if a.cmd == "plugins":
        from .segment import registry
        for n, pl in sorted(registry().items()):
            ok, how = pl.available()
            print("%-22s %-9s code: %s | weights: %s | %s" % (n, "installed" if ok else "missing",
                  pl.license_code, pl.license_weights, "default" if pl.default else "optional, you install it"))
        return 0
    if a.cmd == "normal" and a.list:
        from .normal import list_sources
        for i, s in list_sources().items():
            print("%-22s %-13s %s | %s" % (i, s["kind"], s["title"], s["license"]))
        return 0
    if a.cmd == "calibrate":
        from .compare import calibrate
        fl = calibrate([Study(x) for x in a.studies], a.out)
        print("calibrate: %d groups of numbers from %d scans -> %s" % (len(fl), len(a.studies), a.out)); return 0
    if a.cmd == "change":
        from .change import compare_studies
        c = compare_studies(Study(a.older), Study(a.newer))
        print("change: %d numbers compared, %d changed by more than both errors, %d not compared (posture or scan type)" %
              (c["n_compared"], c["n_changed"], len(c["not_compared"])))
        return 0
    st = Study(a.study)
    if a.cmd == "intake":
        from .intake import ingest
        print(json.dumps(ingest(st, a.path), indent=1)); return 0
    steps = [a.cmd] if a.cmd != "run" else ["import", "segment", "model", "normal", "compare", "view"]
    for s in steps:
        if s == "import":
            from .importer import import_study
            info = import_study(st, a.path, a.spacing, a.slice_spacing, getattr(a, "series", None),
                                {"sex": a.sex, "age": a.age, "height_cm": a.height_cm},
                                getattr(a, "date", None), getattr(a, "scan_type", None), getattr(a, "position", None))
            print("import: %s, shape %s, voxel mm %s, scale real: %s" % (info["source_kind"], info["shape"], info["voxel_mm"], info["scale_is_real"]))
        elif s == "segment":
            from .segment import run_plugins
            done, skipped = run_plugins(st, getattr(a, "plugin", None), getattr(a, "i_accept_license", False))
            for n, c in done: print("segment: %s found %d structures" % (n, c))
            for n, why in skipped: print("segment: %s skipped: %s" % (n, why))
            if not done:
                print("segment: nothing ran. Install a plug-in (ace plugins)."); return 2
        elif s == "model":
            from .model import build_meshes
            rep, n = build_meshes(st)
            print("model: %d parts: %d clear, %d less sure, %d guess" % (n, rep["clear"], rep["less sure"], rep["guess"]))
        elif s == "normal":
            from .normal import run as nrun
            refs = nrun(st, getattr(a, "source", None))
            print("normal: %s" % ", ".join("%s (%d numbers)" % (r["source"], len(r["measures"])) for r in refs))
        elif s == "compare":
            from .compare import measure, compare, sides, make_mirror
            m = measure(st); c = compare(st)
            if not getattr(a, "no_mirror", False):
                make_mirror(st)
            sd = sides(st)
            print("compare: %d numbers measured, %d compared, %d above error, %d within error; %d left/right pairs" %
                  (len(m), c["n_compared"], c["n_above_error"], c["n_within_error"], len(sd)))
        elif s == "view":
            from .view import build_page
            print("view:", build_page(st, getattr(a, "out", None)))
    print(NOTICE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
