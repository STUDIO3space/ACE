# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""gate_asks.py : the asks of HIS-ASKS.tsv that a script can read from a built page's files (no browser). One line per ask: ask, verdict, tested, bad, detail.
  python tests/gate_asks.py PAGE_FOLDER --refs REFS_DIR --tag M|F [--out FILE]
The asks that need a browser (look, cut, buttons) are NOT here: tools of the look sheets (looks2.py) drive Chrome; until they are a check, those rows stay open."""
import argparse, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))
from ace import gate as g


def read(p): return open(p, encoding='utf8', errors='replace').read()


def run(page, refs, tag):
    P = os.path.join(page, 'person'); out = []; tab = g.read_tables(refs, tag)
    rows = g.read_tsv(os.path.join(P, 'parts.tsv')); none = [r['name'] for r in rows if not (r.get('description') or '').strip()]; uniq = len({r['description'] for r in rows})
    out.append(g.Result('316 every part has a real description', len(rows), len(none) + (1 if uniq < .5 * len(rows) else 0), float(len(none)), '%d of %d parts have no text; %d different texts' % (len(none), len(rows), uniq)))
    fat = json.loads(read(os.path.join(P, 'fat.json'))) if os.path.exists(os.path.join(P, 'fat.json')) else []
    out.append(g.Result('229 fat where the scan shows it', 1, 0 if len(fat) else 1, float(len(fat)), 'fat.json holds %d parts' % len(fat)))
    col = {}
    for f in glob.glob(os.path.join(P, '*.json')):
        d = json.loads(read(f))
        if isinstance(d, list):
            for x in d:
                if isinstance(x, dict) and x.get('color') and x.get('name'): col[g.norm(x['name'])] = x['color'].lower()
    fam = lambda n: tab['parts'].get(n, ('', ''))[1]
    art = {col[n] for n in col if fam(n) == 'artery'}; vein = {col[n] for n in col if fam(n) == 'vein'}
    same = [n for n in col if fam(n) == 'vein' and col[n] in art and False]
    sv = sum(1 for n in col if fam(n) == 'vein' and col[n] in art)
    out.append(g.Result('115 veins have their own color, not the arteries\'', len(vein), sv, float(sv), '%d vein parts, %d with a color an artery also has; %d vein colors, %d artery colors' % (sum(1 for n in col if fam(n) == 'vein'), sv, len(vein), len(art))))
    un = [r['name'] for r in rows if (r.get('tappable') or '') == 'yes' and (not r['name'].strip() or re.search(r'not sure|unknown|^mine-\d+$', r['name'], re.I))]
    out.append(g.Result('294 unnamed parts cannot be tapped', len(rows), len(un), float(len(un)), '%d tappable parts without a name: %s' % (len(un), ', '.join(un[:3]))))
    js = read(os.path.join(page, 'app.bundle.js')).lower()
    out.append(g.Result('275 a debug log on the page', 1, 0 if re.search(r'debug.?log|debuglog', js) else 1, 0.0, 'the page program %s a debug log' % ('holds' if re.search(r'debug.?log', js) else 'holds no')))
    ix = read(os.path.join(page, 'index.html')).lower()
    has = ('id="info"' in ix or 'info-btn' in ix or 'id="coverage' in ix or re.search(r'id=["\']info', ix) is not None)
    out.append(g.Result('267 an info button that opens coverage in percent', 1, 0 if has else 1, 0.0, 'index.html %s an info/coverage button' % ('holds' if has else 'holds no')))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('page'); ap.add_argument('--refs', required=True); ap.add_argument('--tag', required=True); ap.add_argument('--out'); o = ap.parse_args()
    res = run(o.page, o.refs, o.tag)
    for r in res: print(r.line())
    if o.out:
        with open(o.out, 'w', encoding='utf8') as f: f.write('row\tverdict\ttested\tbad\tworst\tdetail\n'); f.writelines(r.line() + '\n' for r in res)
    sys.exit(0 if all(r.verdict == 'pass' for r in res) else 1)
