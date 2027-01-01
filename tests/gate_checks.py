# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""gate_checks.py : the OLD-FAULTS gate on one body folder or one built page. One line per row of OLD-FAULTS.tsv.
  python tests/gate_checks.py --kind body|page --path FOLDER --refs REFS_DIR --tag M|F --ref-file std_parts-M.pkl [--other-ref-file std_parts-F.pkl]
         [--left-out LEFT.tsv] [--page-js app.js|app.bundle.js] [--out RESULT.tsv]
body: every *.glb in FOLDER (a merged body).  page: FOLDER/person/*.glb (the built page).  Exit code 1 when any row is not 'pass'. tested 0 = NOT CHECKED = not a pass."""
import argparse, glob, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))
from ace import gate as g
from ace.pipeline.merge.body import load_ref


def start_row():
    """row 10: two tracers at once / run dies with its job / finished work redone: the package's own tests for it"""
    env = dict(os.environ, PYTHONPATH=os.path.abspath(os.path.join(HERE, '..', 'src')))
    r = [subprocess.run([sys.executable, '-m', 'pytest', '-q', os.path.join(HERE, 'test_restart.py')], capture_output=True, text=True, env=env),
         subprocess.run([sys.executable, os.path.join(HERE, 'detach_check.py')], capture_output=True, text=True, env=env)]
    ok = [x.returncode == 0 for x in r]
    return g.Result('two tracers at once, run dies with its job, finished work redone', 2, 2 - sum(ok), float(2 - sum(ok)), 'test_restart %s, detach_check %s (package tests, no person data)' % tuple('pass' if o else 'FAIL' for o in ok))


def main(argv=None):
    ap = argparse.ArgumentParser(); a = ap.add_argument
    a('--kind', required=True, choices=('body', 'page')); a('--path', required=True); a('--refs', required=True); a('--tag', required=True); a('--ref-file', required=True)
    a('--other-ref-file'); a('--left-out'); a('--merged-tsv'); a('--page-js'); a('--out'); a('--skip-start', action='store_true')
    o = ap.parse_args(argv); G = g.gate_table()
    files = sorted(glob.glob(os.path.join(o.path, '*.glb') if o.kind == 'body' else os.path.join(o.path, 'person', '*.glb')))
    files = [f for f in files if not os.path.basename(f).startswith('moved-')]
    tab = g.read_tables(o.refs, o.tag); body_raw = g.read_glbs(files, tab['ids']); ref = load_ref(o.ref_file)
    ref = {k.strip().lower(): v for k, v in ref.items()}
    body, M = g.align(body_raw, ref)
    print('%s: %d parts read from %d glb files; %d in the reference; fitted onto it: %s' % (o.path, len(body_raw), len(files), len(ref), 'scale %.3f' % M['s'] if M else 'NOT POSSIBLE'), file=sys.stderr)
    res = []
    if body is None:
        res = [g.Result(r, 0, 0, 0, 'body cannot be fitted onto the reference (fewer than 6 shared parts)') for r in ('head', 'cover', 'torn', 'vert', 'joints', 'hang', 'count', 'sex', 'chest', 'start')]
    else:
        allr = [v for v, f in ref.values()]; import numpy as np
        top = max(v[:, g.UP].max() for v in allr); bot = min(v[:, g.UP].min() for v in allr); H = top - bot
        chest = lambda V: bot + .55 * H < V[:, g.UP].mean() < bot + .8 * H
        res.append(g.check_head(body, ref, tab, G))
        res.append(g.check_cover(body, ref, tab, G))
        res.append(g.check_torn(body, ref, tab, G))
        res.append(g.check_chain(body, ref, tab, G))
        res.append(g.check_joint_gaps(body, ref, tab, G))
        res.append(g.check_hang(body, ref, tab, G))
        lo = {}
        if o.left_out:
            for r in g.read_tsv(o.left_out):
                nm = g.norm(r.get('name') or r.get('part') or ''); lo[nm] = r.get('reason') or r.get('why') or ''
        failed = 0
        if o.merged_tsv:       # body folder: every part has a row of the merge table; a status other than failed is its reason (kept as the reference, merged, removed ...)
            for r in g.read_tsv(o.merged_tsv):
                st = (r.get('status') or '').strip(); nm = tab['ids'].get(str(r.get('id') or '').strip())
                if st.startswith('failed'): failed += 1
                elif nm and st: lo[nm] = st
        res.append(g.check_count(body, ref, lo, G, failed=failed))
        other = {k.strip().lower(): v for k, v in load_ref(o.other_ref_file).items()} if o.other_ref_file else {}
        res.append(g.check_sex_area(body, ref, other, G) if other else g.Result('part of the other sex or outside its area', 0, 0, 0, 'no other-sex reference file given'))
        c = g.check_cover(body, ref, tab, G, row='breast seen as fat over a pressed muscle, glands drawn on top', zone=chest)
        if o.kind == 'page' and o.page_js:
            d = g.check_draw_order(tab, g.page_priority(open(o.page_js, encoding='utf8', errors='replace').read()), G, set(body))
            c = g.Result(c.row, c.tested + d.tested, c.bad + d.bad, max(c.worst, d.worst), 'chest cut: ' + c.detail + ' | draw order: ' + d.detail)
        elif o.kind == 'page': c = g.Result(c.row, 0, 0, 0, 'no --page-js given: the draw order half cannot be read')
        else: c = g.Result(c.row, c.tested, c.bad, c.worst, 'chest cut: ' + c.detail + ' | draw order: only on a built page')
        res.append(c)
        res.append(start_row() if not o.skip_start else g.Result('two tracers at once, run dies with its job, finished work redone', 0, 0, 0, 'skipped'))
    for r in res: print(r.line())
    if o.out:
        with open(o.out, 'w', encoding='utf8') as f:
            f.write('row\tverdict\ttested\tbad\tworst\tdetail\n'); f.writelines(r.line() + '\n' for r in res)
    return 0 if all(r.verdict == 'pass' for r in res) else 1


if __name__ == '__main__':
    sys.exit(main())
