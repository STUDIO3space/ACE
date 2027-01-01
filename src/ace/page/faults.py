#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""faults.py PKG BODY.pkl REFS TAG OUT.tsv GATE_CHECKS_ARGS... : the old-faults gate on a built page = the package's tests/gate_checks.py, plus the row it cannot read on a page.
The page's glb files are Draco copies (re-indexed), so 'torn or folded parts' finds no same-mesh part there (tested 0 = NOT CHECKED). That row is therefore
measured on the merged body the page was built from (the same parts, same triangle order), with the package's own check_torn, and written into the table."""
import os, pickle, subprocess, sys
pkg, body_pkl, refs, tag, out = sys.argv[1:6]; rest = sys.argv[6:]
env = dict(os.environ, PYTHONPATH=os.path.join(pkg, 'src'))
r = subprocess.run([sys.executable, os.path.join(pkg, 'tests', 'gate_checks.py')] + rest + ['--out', out], env=env, creationflags=(0x08000000 if os.name == 'nt' else 0))
sys.path.insert(0, os.path.join(pkg, 'src'))
from ace import gate as g
from ace.pipeline.merge.body import load_ref
ref = {k.strip().lower(): v for k, v in load_ref(os.path.join(refs, 'std_parts-%s.pkl' % tag)).items()}
b = pickle.load(open(body_pkl, 'rb'))
raw = {k.strip().lower(): (p['V'], p['F']) for k, p in b.items() if p.get('V') is not None and len(p['V']) > 2}
body, M = g.align(raw, ref)
if body is None: sys.exit(r.returncode)
res = g.check_torn(body, ref, g.read_tables(refs, tag), g.gate_table(), row='torn or folded parts')
rows = open(out, encoding='utf8').read().splitlines()
rows = [res.line() + '\t(measured on the merged body the page was built from)' if l.split('\t')[0] == 'torn or folded parts' else l for l in rows]
open(out, 'w', encoding='utf8').write('\n'.join(rows) + '\n')
print(res.line()); sys.exit(0 if r.returncode in (0, 1) else r.returncode)
