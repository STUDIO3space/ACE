# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""THE LOCK: FIXES-IN.tsv has one row per row of data/OLD-FAULTS.tsv: fault, check_id, commit, status. `ace start` refuses while any fault is out.
A fault is IN only when its named check (by id, from checks.py) exists AND runs and passes now on the reference body.
The commit column is a note only (who fixed it, in our own history): a fresh clone does not have those commits, so nothing depends on them.
A missing or failing check still stops the start. Status written in the file is never trusted; it is recomputed here."""
import os, csv
HERE = os.path.dirname(os.path.abspath(__file__))
FAULTS = os.path.join(HERE, 'data', 'OLD-FAULTS.tsv')
FIXES = os.path.join(HERE, 'data', 'FIXES-IN.tsv')


def _faults():
    with open(FAULTS, encoding='utf8', newline='') as f:
        return [r[0] for r in csv.reader(f, delimiter='\t')][1:]


def verify(parts, sex=None, fixes=None, say=print):
    """returns the list of faults still out (empty = lock open) and rewrites the status column."""
    from . import checks
    fixes = fixes or FIXES; rows = {}
    if os.path.exists(fixes):
        with open(fixes, encoding='utf8', newline='') as f:
            for r in csv.DictReader(f, delimiter='\t'): rows[r['fault']] = r
    out, table = [], []
    for fault in _faults():
        r = rows.get(fault, {}); cid, com = r.get('check_id', '-'), r.get('commit', 'none'); why = None
        if cid not in checks.REGISTRY: why = 'no check built'
        else:
            try: ok, txt = checks.REGISTRY[cid](parts, sex); why = None if ok else 'check %s FAILED: %s' % (cid, txt)
            except Exception as e: why = 'check %s broke: %s' % (cid, e)
        if why: out.append((fault, why))
        table.append((fault, r.get('check', ''), com, cid, 'IN' if not why else 'NOT IN: ' + why))
    try:
        with open(fixes, 'w', encoding='utf8', newline='') as f:
            w = csv.writer(f, delimiter='\t', lineterminator='\n'); w.writerow(['fault', 'check', 'commit', 'check_id', 'status']); w.writerows(table)
    except OSError: pass
    for fault, why in out: say('LOCK: %s -> %s' % (fault[:70], why))
    return out
