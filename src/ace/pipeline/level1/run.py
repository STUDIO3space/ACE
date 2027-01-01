# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""run.py - steps 2 and 3 for the persons of a points database: markers (person + reference), align, stick, checks, picture, tables.
usage: python -m ace.pipeline.level1.run DB[,DB2..] OUTDIR PERSON:REFPKL [PERSON:REFPKL ...]
Rerunnable at any time: it builds from what the database holds NOW and says how many scans each person's result is made from (no waiting for a gate)."""
import sys, os, time, json, pickle, sqlite3, collections
import numpy as np
from .markers import *
from .align import align_scans
from .stick import stick, global_fit, _apply
S = SETTINGS; TIMES = []
def tick(name, t0): TIMES.append((name, round(time.time() - t0, 1)))

def main(argv):
    TIMES.clear()
    db, outdir = argv[0], argv[1]; os.makedirs(outdir, exist_ok=True)
    people = [a.split(':', 1) for a in argv[2:]]
    refcache = {}; tables = collections.defaultdict(list); report = {}
    for person, pkl in people:
        t0 = time.time()
        if pkl not in refcache: refcache[pkl] = pickle.load(open(pkl, 'rb'))
        parts = refcache[pkl]; valid = {p['id'] for p in parts}; names = {p['id']: p['name'] for p in parts}
        by_scan, groups, unmatched = read_person(db, person, {p['name'].lower(): p['id'] for p in parts}); tick(person + ' read points', t0); t0 = time.time()
        units = ref_units(parts, groups); ref = ref_markers(units, S); tick(person + ' reference markers', t0); t0 = time.time()
        readings, kind, cut = person_markers(by_scan, ref, S); pm = combine(readings); tick(person + ' person markers', t0); t0 = time.time()
        ours = {m: x for m, (x, sc, sp) in pm.items() if m not in cut and m in ref['M']}
        # same ids on reference and person
        notref = [m for m in pm if m not in ref['M']]
        arows, _ = align_scans(person, readings); tick(person + ' align', t0); t0 = time.time()
        moves, fig = stick(ref, ours); tick(person + ' stick', t0); t0 = time.time()
        # --- check 1: leave one marker out, predict it from the rest (stick) and from a plain global fit (baseline)
        errs = {'stick': collections.defaultdict(list), 'global': collections.defaultdict(list)}; loo = []
        for m in sorted(ours):
            rest = {k: v for k, v in ours.items() if k != m}
            mv, fg = stick(ref, rest)
            e = float(np.linalg.norm(fg[m][0] - ours[m]))
            T0, _ = global_fit(ref['M'], rest); g = float(np.linalg.norm(_apply(T0, ref['M'][m]) - ours[m]))
            errs['stick'][kind[m]].append(e); errs['global'][kind[m]].append(g); loo.append((person, m, kind[m], e, g))
        tick(person + ' leave-one-out (%d)' % len(loo), t0); t0 = time.time()
        # --- check 2: left/right (names used only here, to read the pairs): own place nearer than the partner's place
        lr = []; nm = lambda k: '+'.join(names[i] for i in units[k][0])
        kname = {k: nm(k) for k in units}
        for k, n in kname.items():
            if n.endswith('_L') and ('C:' + k) in ours:
                k2 = [q for q, nn in kname.items() if nn == n[:-2] + '_R']
                if k2 and 'C:' + k2[0] in ours:
                    a, b = ours['C:' + k], ours['C:' + k2[0]]
                    fa, fb = fig['C:' + k][0], fig['C:' + k2[0]][0]
                    ok_x = (a[0] - b[0]) * (ref['M']['C:' + k][0] - ref['M']['C:' + k2[0]][0]) > 0
                    ok_fig = np.linalg.norm(fa - a) + np.linalg.norm(fb - b) < np.linalg.norm(fa - b) + np.linalg.norm(fb - a)
                    lr.append((n[:-2], bool(ok_x), bool(ok_fig)))
        # --- check 3: arms and hips on their own (by the reference part names, only in the check)
        grp = {'arms': ('humerus', 'radius', 'ulna', 'scapula', 'clavicle'), 'hips': ('hip_bone', 'femur', 'sacrum')}
        gres = {}
        for g, keys in grp.items():
            e = [x[3] for x in loo if any(kk in kname.get(x[1].split(':')[1].split('|')[0], '') for kk in keys)]
            e0 = [x[4] for x in loo if any(kk in kname.get(x[1].split(':')[1].split('|')[0], '') for kk in keys)]
            gres[g] = (len(e), float(np.median(e)) if e else None, float(np.median(e0)) if e0 else None)
        tick(person + ' checks', t0)
        # --- check 4: the reference set to the person by the ONE global fit: center distance per part (both sides sampled as they are)
        TG, _ = global_fit(ref['M'], ours); uP = {}
        for U in by_scan.values():
            for k, P in U.items(): uP.setdefault(k, []).append(P)
        cd = {kname[k]: float(np.linalg.norm(_apply(TG, units[k][1]).mean(0) - np.vstack(v).mean(0))) for k, v in uP.items() if k in units}
        five = {n: round(cd[n]) for n in [q for q in cd if q.lower() in ('sacrum', 'spleen', 'urinary_bladder', 'vertebra_t12', 'femur_l')]}
        print(person, 'scans', sorted(by_scan), 'units', len(uP), 'unmatched names', unmatched)
        print(person, 'five parts, center mm after global fit:', five, '| all parts median %.1f p95 %.1f' % (np.median(list(cd.values())), np.percentile(list(cd.values()), 95)))
        print(person, 'global scale %.3f turn %.1f deg' % (TG[0], np.degrees(np.arccos(np.clip((np.trace(TG[1]) - 1) / 2, -1, 1)))))
        nsc = len(by_scan)
        report[person] = dict(refpkl=pkl, unmatched=unmatched, centers=cd, scans=nsc, units_with_points=len({k for U in by_scan.values() for k in U}), ref_units=len(units), links=len(ref['links']),
                              long=len(ref['long']), person_markers=len(pm), cut=len(cut), not_in_ref=len(notref), ref_markers=len(ref['M']), loo=loo, lr=lr, groups=gres,
                              align=arows, moves=moves, fig=fig, ours=ours, ref=ref, kname=kname, by_scan=by_scan, errs=errs)
        for m, (x, sc, sp) in pm.items():
            tables['marker'].append((person, m, m.split(':')[1], kind[m] + (' cut' if m in cut else ''), *x.tolist(), ','.join(sc), sp))
            for s_, xx in readings[m].items(): tables['reading'].append((person, m, s_, *xx.tolist()))
        for m, (x, src) in fig.items(): tables['stick_marker'].append((person, m, src, *x.tolist()))
        for u, mv in moves.items():
            s, R, t = mv['T']; tables['move'].append((person, u, kname[u] if u in kname else '', mv['parent'], mv['source'], mv['n'], s, json.dumps(R.round(5).tolist()), json.dumps(t.round(3).tolist())))
        for r in arows: tables['align'].append(r)
        for k, (ids, P) in units.items():
            sc = [s_ for s_, U in by_scan.items() if k in U]; tables['step'].append((person, k, ','.join(sc), int(sum(len(U[k]) for U in by_scan.values() if k in U)),
                'markers+stick' if ('C:' + k) in pm else ('stick (from neighbours)')))
    for m, x in report[people[0][0]]['ref']['M'].items(): pass
    for person, pkl in people:
        r = report[person]
        for m, x in r['ref']['M'].items(): tables['marker'].append(('reference:' + os.path.basename(pkl), m, m.split(':')[1], r['ref']['kind'][m], *x.tolist(), '', 0.0))
    for person, _ in people:
        tables['check_loo'] += report[person]['loo']
    for k, v in S.items(): tables['setting'].append(('markers', k, v))
    write_db(os.path.join(outdir, 'markers.db'), {
        'marker': (['person', 'marker', 'aims', 'kind', 'x', 'y', 'z', 'scans', 'spread_mm'], tables['marker']),
        'reading': (['person', 'marker', 'scan', 'x', 'y', 'z'], tables['reading']),
        'stick_marker': (['person', 'marker', 'source', 'x', 'y', 'z'], tables['stick_marker']),
        'move': (['person', 'unit', 'name', 'parent', 'source', 'n_markers', 's', 'R', 't'], tables['move']),
        'align': (['person', 'scan_a', 'scan_b', 'n_shared', 'rms_before_mm', 'rms_after_mm', 'max_after_mm', 'note'], tables['align']),
        'step': (['person', 'unit', 'scans', 'points', 'step'], tables['step']),
        'check_loo': (['person', 'marker', 'kind', 'stick_err_mm', 'global_err_mm'], tables['check_loo']),
        'setting': (['step', 'name', 'value'], tables['setting'])})
    pickle.dump(report, open(os.path.join(outdir, 'report.pkl'), 'wb'))
    with open(os.path.join(outdir, 'TIMES.tsv'), 'w') as f:
        f.write('step\tseconds\n'); [f.write('%s\t%s\n' % t) for t in TIMES]
    for p, r_ in report.items():
        print(p, 'markers', r_['person_markers'], 'cut', r_['cut'], 'not in ref', r_['not_in_ref'], 'lr', len(r_['lr']), 'wrong(person, fig)', sum(not x[1] for x in r_['lr']), sum(not x[2] for x in r_['lr']), 'groups n/stick/global', r_['groups'])
        for k in ('stick', 'global'):
            print(p, k, {kd: (len(e), round(float(np.median(e)), 1), round(float(np.percentile(e, 95)), 1)) for kd, e in r_['errs'][k].items()})
        for a in r_['align']: print(a)


if __name__ == '__main__': main(sys.argv[1:])
