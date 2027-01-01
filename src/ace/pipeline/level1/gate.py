# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""gate.py OUTDIR NEWDIR POINTS.db : repeat test for markers. A marker read in two or more of the same-visit scans (body-IN, body-OUT, body-W) that moves more than
MAX_MM between them is not a survey marker: dropped. Stick figure again from the rest. Writes NEWDIR/report.pkl + markers.db (copy) with table marker_gate.
usage: python -m ace.pipeline.level1.gate OUTDIR NEWDIR POINTS.db"""
import sys, os, pickle, sqlite3, shutil, collections, numpy as np
from .stick import stick
MAX_MM = 5.0; EDGE_MM = 8.0
from .markers import parse_refs, ukey


def cut_units(db, person, refpkl):
    """units the scan cuts: they have boundary points, or reach the top/bottom of a scan. Their center and ends are not the part's."""
    byname = {p['name'].lower(): p['id'] for p in pickle.load(open(refpkl, 'rb'))}; c = sqlite3.connect(db)
    unit = {a: ukey(parse_refs(r, byname)) for a, r in c.execute('select aim,refs from component where person=?', (person,))}
    out = {unit[a] for a, in c.execute("select distinct aim from point where person=? and kind='boundary'", (person,)) if a in unit}
    ext = {s: (lo, hi) for s, lo, hi in c.execute('select scan,min(z),max(z) from point where person=? group by scan', (person,))}
    for a, s, lo, hi in c.execute('select aim,scan,min(z),max(z) from point where person=? group by aim,scan', (person,)):
        if a in unit and (lo - ext[s][0] < EDGE_MM or ext[s][1] - hi < EDGE_MM): out.add(unit[a])
    return out


REPEAT = ('body-IN', 'body-OUT', 'body-W')


def main(argv):
    src, dst, points = argv[0:3]; os.makedirs(dst, exist_ok=True); shutil.copy(os.path.join(src, 'markers.db'), dst)
    rep = pickle.load(open(os.path.join(src, 'report.pkl'), 'rb')); c = sqlite3.connect(os.path.join(dst, 'markers.db')); rows = []
    for person, r in rep.items():
        R = collections.defaultdict(dict)
        for m, s, x, y, z in c.execute('select marker,scan,x,y,z from reading where person=?', (person,)):
            if s in REPEAT: R[m][s] = np.array((x, y, z))
        cut = cut_units(points, person, r['refpkl']); print(person, 'units the scan cuts:', len(cut))
        good = {}; count = collections.defaultdict(lambda: [0, 0, 0])
        for m, x in r['ours'].items():
            d = list(R.get(m, {}).values()); k = r['ref']['kind'][m]
            sp = max((float(np.linalg.norm(a - b)) for a in d for b in d), default=None) if len(d) >= 2 else None
            state = 'not testable' if sp is None else 'kept' if sp <= MAX_MM else 'dropped'
            if k in ('center', 'end') and m.split(':')[1] in cut: state = 'dropped'
            count[k][['kept', 'dropped', 'not testable'].index(state)] += 1; rows.append((person, m, k, sp, state))
            if state != 'dropped': good[m] = x
        print(person, 'kind: kept/dropped/not testable', dict(count))
        nm = lambda u: r['kname'].get(u, u)
        for a, b in (('femur', 'hip_bone'), ('humerus', 'scapula'), ('sacrum', 'vertebra_l5'), ('atlas', 'skull'), ('atlas', 'occipital')):
            for p, m, k, sp, st in rows:
                if p == person and k == 'joint':
                    n = [nm(u) for u in m[2:].split('|')]
                    if any(a in n[0] and b in q or a in q and b in n[0] for q in n[1:]): print('   joint', n, 'spread', None if sp is None else round(sp, 1), st)
        r['ours'] = good; r['moves'], r['fig'] = stick(r['ref'], good)
    c.execute('drop table if exists marker_gate'); c.execute('create table marker_gate(person,marker,kind,spread_mm,state)'); c.executemany('insert into marker_gate values(?,?,?,?,?)', rows); c.commit()
    pickle.dump(rep, open(os.path.join(dst, 'report.pkl'), 'wb'))


if __name__ == '__main__': main(sys.argv[1:])
