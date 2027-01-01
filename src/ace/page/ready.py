#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""ready.py BODY.pkl male|female OUT --person sub-NNN  : ONE command, body in, finished page folder out + all page checks + one picture sheet.
  steps (each timed, written to OUT/../READY-<tag>/TIMES.tsv): build (run.py) > gate1 (part count, no other person) > old-faults gate (the package's
  tests/gate_checks.py, kind page) > ace-rules-check (RULES.tsv) > looks (real page in Chrome) > sheet (skill screen-sheet).
  Nothing is published, no link switched. Paths default to this machine's stand-in layout and can all be given: --scans --refs --code --pkg --rules --forbid --others
  Exit 0 only when every step ran; the old-faults/rules verdicts are written, not hidden (a FAIL row is a finding, listed, exit stays 0 unless --strict)."""
from concurrent.futures import ThreadPoolExecutor
import re, argparse, json, os, subprocess, sys, time, socket, threading, http.server, functools, shutil
H = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable
NOWIN = 0x08000000 if os.name == 'nt' else 0      # no console window on his screen
SK = os.environ.get('ACE_SKILLS', '')      # optional (not set = not used): folder with a screen-sheet and an ace-rules-check program
RC = os.environ.get('ACE_RULES_CHECK') or (os.path.join(SK, '_bench', 'ace-rules-check', 'run.py') if SK else '')
ap = argparse.ArgumentParser(); a = ap.add_argument
a('body', help='body.pkl, or a sources.tsv (columns name body sex scans person) = every row is one call'); a('sex', nargs='?', choices=['male', 'female']); a('out', nargs='?'); a('--person')
a('--scans'); a('--refs', default=os.environ.get('ACE_REFS')); a('--code', default=(os.path.join(H, 'code') if os.path.isdir(os.path.join(H, 'code')) else os.environ.get('ACE_PAGE_CODE')))
a('--other-refs', help='folder with the reference of the other sex, where it is not in --refs'); a('--pkg', help='folder of the ACE package (has src/ and tests/); default: the package this file sits in'); a('--rules', default=os.path.join(H, 'data', 'RULES.tsv'))
a('--forbid', default=''); a('--others', nargs='*', default=[]); a('--strict', action='store_true'); a('--reference', action='store_true', help='the body is the untouched reference body: every fail is then a fault of the page or of a check'); a('--no-look', action='store_true'); a('--any-name', action='store_true')
o = ap.parse_args()
if o.body.endswith('.tsv'):          # it finds its own input: one row = one body in, one page folder out (OUT = the folder for all of them, or sex slot unused)
    import csv; dest = o.sex if o.sex and o.sex not in ('male', 'female') else o.out
    rows = list(csv.DictReader(open(o.body, encoding='utf8'), delimiter='\t')); rc_ = 0
    for row in rows:
        cmd = [PY, os.path.abspath(__file__), row['body'], row['sex'], os.path.join(dest or '.', row['name']), '--person', row['person'], '--scans', row['scans']] + sys.argv[2:][0:0]
        for k in ('pkg', 'refs', 'code', 'rules', 'forbid'):
            if getattr(o, k, None): cmd += ['--' + k, getattr(o, k)]
        if o.others: cmd += ['--others'] + o.others
        rc_ |= subprocess.run(cmd, creationflags=NOWIN).returncode
    sys.exit(rc_)
if not (o.sex and o.out and o.person): sys.exit('usage: ready.py BODY.pkl male|female OUT --person ID --scans DIR  (or ready.py SOURCES.tsv DESTDIR)')
if not o.pkg: o.pkg = os.path.abspath(os.path.join(H, '..', '..', '..'))
if not o.code: sys.exit('--code DIR (or ACE_PAGE_CODE): the page program (app.bundle.js, index.html, lib, std ... as in a built page, no person folder)')
if not o.refs: sys.exit('--refs DIR (or ACE_REFS): the reference tables parts-F/M.tsv and std_parts-F/M.pkl (ace reference makes them)')
other = next((f for f in (os.path.join(d, 'std_parts-%s.pkl' % ('M' if o.sex == 'female' else 'F')) for d in (o.refs, o.other_refs) if d) if os.path.exists(f)), None)
out = os.path.abspath(o.out); tag = os.path.basename(out); par = os.path.dirname(out); R = os.path.join(par, 'READY-' + tag)
os.makedirs(R, exist_ok=True); T = []; t0 = time.time()
tx = 'F' if o.sex == 'female' else 'M'; ox = 'M' if tx == 'F' else 'F'


def step(name, cmd, log, env=None, ok=(0,)):
    t = time.time(); print('==', name, flush=True)
    with open(os.path.join(R, log), 'w', encoding='utf8') as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=dict(os.environ, **(env or {})), creationflags=NOWIN)
    s = round(time.time() - t, 1); T.append((name, s, r.returncode)); print('   ', s, 's, exit', r.returncode, flush=True); return r.returncode


if not o.scans: sys.exit('--scans DIR (one person\'s NIfTI series) is needed')
def check_input():
    import pickle, numpy as np
    b = pickle.load(open(o.body, 'rb'))
    if not isinstance(b, dict) or not b: sys.exit('INPUT REFUSED: the body is not a dict of parts, or empty')
    bad = [k for k, p in b.items() if not isinstance(p, dict) or not {'V', 'F', 'cat', 'status'} <= set(p)]
    if bad: sys.exit('INPUT REFUSED: %d parts lack V, F, cat or status, e.g. %s' % (len(bad), bad[:3]))
    ph = [k for k, p in b.items() if len(p['V']) < 3 or len(p['F']) < 1 or not np.isfinite(np.asarray(p['V'], dtype=float)).all()]
    print('input ok: %d parts, %d scanned, %d placeholders-to-be' % (len(b), sum(p['status'] == 'merged' for p in b.values()), len(ph)), flush=True)
    return len(b)
n_in = check_input()
if o.reference:      # the stand-in must BE the untouched reference body
    import pickle, numpy as np
    std = {x['name']: x for x in pickle.load(open(os.path.join(o.refs, 'std_parts-%s.pkl' % tx), 'rb')) if x.get('V') is not None}
    b_ = pickle.load(open(o.body, 'rb'))
    if set(b_) != set(std) or any(not np.array_equal(b_[k]['V'], std[k]['V']) for k in b_): sys.exit('INPUT REFUSED: --reference but the body is not the untouched reference body')
DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(o.body))), 'points.db')      # WORK/fit-PERSON/body.pkl: the run's own data points lie beside it
step('build', [PY, os.path.join(H, 'build.py'), o.body, o.sex, out, '--scans', o.scans, '--refs', o.refs, '--code', o.code, '--person', o.person] + (['--any-name'] if o.any_name else []) + (['--points-db', DB] if os.path.exists(DB) else []), 'build.log')
if not os.path.isdir(out): sys.exit('build failed, see ' + os.path.join(R, 'build.log'))
left = os.path.join(par, 'LEFT-OUT-%s.tsv' % tag)
shots = os.path.join(R, 'shots'); os.makedirs(shots, exist_ok=True)
sheet = os.path.join(R, 'SHEET.png')


def g1_job():
    step('gate1', [PY, os.path.join(H, 'gate1.py'), o.body, out] + o.others + ['--forbid', o.forbid], 'gate1.txt')
    shutil.copy(os.path.join(R, 'gate1.txt'), os.path.join(R, 'GATE-1.txt'))


def faults_job():
    step('old-faults gate (page)', [PY, os.path.join(H, 'faults.py'), o.pkg, o.body, o.refs, tx, os.path.join(R, 'OLD-FAULTS-page.tsv'),
         '--kind', 'page', '--path', out, '--refs', o.refs, '--tag', tx,
         '--ref-file', os.path.join(o.refs, 'std_parts-%s.pkl' % tx), *(['--other-ref-file', other] if other else []), '--left-out', left,
         '--page-js', os.path.join(out, 'app.bundle.js')], 'old-faults.log', ok=(0, 1))


def rules_job():
    if not (os.path.exists(RC) and os.path.exists(o.rules)): return
    step('page rules (ace-rules-check)', [PY, RC, out, '--rules', o.rules, '--out', os.path.join(R, 'RULES-result.tsv')], 'rules.txt', ok=(0, 1))


def look(g):        # a browser that timed out (a loaded computer) is tried once more: the picture is needed
    c = step('looks %s (Chrome)' % g, [PY, os.path.join(H, 'looks.py'), str(port_[0]), shots, g], 'looks-%s.log' % g)
    if c: c = step('looks %s (Chrome), second try' % g, [PY, os.path.join(H, 'looks.py'), str(port_[0]), shots, g], 'looks-%s-2.log' % g)
    return c


port_ = [0]


def looks_job():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close(); port_[0] = port
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *x): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), functools.partial(Q, directory=out)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with ThreadPoolExecutor(4) as lx:          # 4 browsers at once: the whole body (front, side, back) and the three cuts
            list(lx.map(look, ('whole', 'front', 'side', 'across')))
    finally:
        srv.shutdown(); srv.server_close()
    if os.path.exists(sheet): os.remove(sheet)
    SS = os.path.join(SK, 'screen-sheet', 'run.py') if SK else ''
    if SS and os.path.exists(SS): step('sheet (screen-sheet)', [PY, SS, shots, sheet, '--cols', '3', '--width', '390'], 'sheet.log')
    else:
        from PIL import Image
        ims = [Image.open(os.path.join(shots, f)) for f in sorted(os.listdir(shots)) if f.endswith('.png')]
        if ims:
            w, h = ims[0].size; cols = 3; rows_ = (len(ims) + cols - 1) // cols; S = Image.new('RGB', (w * cols, h * rows_), 'white')
            for i, im in enumerate(ims): S.paste(im, ((i % cols) * w, (i // cols) * h))
            S.save(sheet)


# the gates and the looks run AT THE SAME TIME (Jamie, 11:35 AM Dec 31); the sheet follows the looks
jobs = [g1_job, faults_job, rules_job] + ([] if o.no_look else [looks_job])
with ThreadPoolExecutor(len(jobs)) as ex:
    errs = [f.exception() for f in [ex.submit(j) for j in jobs]]
total = round(time.time() - t0, 1)
with open(os.path.join(R, 'TIMES.tsv'), 'w') as f:
    f.write('step\tseconds\texit\n' + ''.join('%s\t%s\t%s\n' % t for t in T) + 'total (wall)\t%s\t\n' % total)
rd_ = lambda n: open(os.path.join(R, n), encoding='utf8', errors='replace').read() if os.path.exists(os.path.join(R, n)) else ''
rows = [l.split('\t') for l in rd_('OLD-FAULTS-page.tsv').splitlines()[1:]]
res_ok = os.path.exists(os.path.join(out, 'index.html')) and os.path.isdir(os.path.join(out, 'person', 'lod'))
g1 = res_ok and 'GATE PASSED' in rd_('gate1.txt')
rl = rd_('rules.txt').splitlines()
feat = {}
try: feat = json.load(open(os.path.join(out, 'features.json'), encoding='utf8')).get('features', {})
except (OSError, ValueError): pass
appl = {}
if os.path.exists(os.path.join(H, 'data', 'APPLIES-ONLY-IF.tsv')):
    for l in open(os.path.join(H, 'data', 'APPLIES-ONLY-IF.tsv'), encoding='utf8').read().splitlines()[1:]:
        c = l.split('\t'); appl[c[0]] = (c[1], c[2] if len(c) > 2 else '')
r_fail, r_na = [], []
for l in rl:
    if re.match(r'\s*FAIL\b', l):
        rid = l.split()[1] if len(l.split()) > 1 else ''
        if rid in appl and feat.get(appl[rid][0]) is False: r_na.append('%s: not applicable, feature %s is off in this page' % (rid, appl[rid][0]))
        else: r_fail.append(l.strip()[:200])
r_eye = sum(1 for l in rl if re.search(r'\bEYE\b', l)); r_nc = sum(1 for l in rl if 'NOT CHECKED' in l)
looks_ok = o.no_look or len([f for f in os.listdir(shots) if f.endswith('.png')]) == 6 and os.path.exists(sheet)
why = []
if errs and any(errs): why.append('a step crashed: %s' % [str(e)[:80] for e in errs if e])
SOFT = ('old-faults gate (page)', 'page rules (ace-rules-check)')       # these exit 1 when a row fails: judged by their rows, not by the exit code
second = {n.replace(', second try', '') for n, s_, c_ in T if 'second try' in n and c_ == 0}
broken = [n for n, s_, c_ in T if (c_ not in (0, 1) or (c_ == 1 and n not in SOFT)) and n not in second]
if broken: why.append('a step exited with an error: %s' % broken)
if not g1: why.append('part-count / other-person gate (gate1) did not pass')
if not rows: why.append('old-faults gate gave no rows')
bad = [r[0] for r in rows if len(r) > 1 and r[1] != 'pass']
if bad: why.append('old-faults rows not passed (%d of %d): %s' % (len(bad), len(rows), '; '.join(bad)))
if r_fail: why.append('page rules failed: %d' % len(r_fail))
if not (os.path.exists(RC) and os.path.exists(o.rules)): why.append('page rules NOT CHECKED (checker or rules list missing)')
if not looks_ok: why.append('the 6 look pictures or the sheet are missing')
verdict = 'PAGE READY' if not why else 'NOT READY'
summary = {'verdict': verdict, 'why_not': why, 'page': out, 'seconds_wall': total, 'steps_seconds': {n: s for n, s, _ in T},
           'gate1': 'passed' if g1 else 'FAILED', 'old_faults': {r[0]: '%s %s/%s' % (r[1], r[3], r[2]) for r in rows if len(r) > 3},
           'rules': {'fail': len(r_fail), 'not applicable (feature off)': len(r_na), 'eye (a person must look)': r_eye, 'not checked': r_nc}, 'sheet': sheet if os.path.exists(sheet) else None}
json.dump(summary, open(os.path.join(R, 'READY.json'), 'w'), indent=1)
with open(os.path.join(R, 'FAILS.tsv'), 'w', encoding='utf8') as f:      # on the untouched reference body (--reference) every line here is a fault of the page or of a check, never of the body
    f.write('check\tverdict\tdetail\tbelongs to\n')
    for r_ in rows:
        if len(r_) > 5 and r_[1] != 'pass': f.write('%s\t%s\t%s\t%s\n' % (r_[0], r_[1], r_[5][:300], 'page or check (reference body)' if o.reference else 'body or page'))
    for l in r_fail: f.write('page rule\tFAIL\t%s\t%s\n' % (l, 'page or check (reference body)' if o.reference else 'page'))
    if not g1: f.write('gate1\tFAIL\tsee gate1.txt\t%s\n' % ('page builder' if o.reference else 'builder or body'))
print(json.dumps(summary, indent=1)); print(verdict + ('' if not why else ': ' + ' | '.join(why)))
if o.strict and why: sys.exit(1)
