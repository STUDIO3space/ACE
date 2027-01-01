#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""rings.py PERSON_DIR POINTS.db PERSON  : the data points of one run, as they are, into ONE small file for the page (person/rings.bin.gz).

Nothing is traced, fitted, outlined or drawn here (Jamie, Dec 31 2026, 2:28 PM: "You have data points. All you're doing is loading data points").
Table `point` is read as it is (read-only), per part (aim), scan and tool, in the order the rows were written. Only two changes: x, y, z are
rounded to 0.1 mm, and a point that comes twice at the same place of the same slice (same part, scan, tool) is kept once.

File: gzip( u32 header length | header JSON (padded to 4 bytes) | for each group in header order: slice u16[n], dx i16[n], dy i16[n], dz i16[n] ).
dx, dy, dz are steps from the point before in units of 0.1 mm (the first from 0), so they always fit 16 bits (a body is under 3 m).
Frame: the run's own (the body.pkl of the run: x to the left of the person, y to the back, z up). The page turns it to its own (x, z, -y) when it loads.
Header: {q, parts:[{aim, name, label, pid, layer, groups:[{scan, tool, n}]}], scans:{name:{pixel, spacing}}}; pid = the id of the same body part on the page
(through the run's part table `refs`, else the same name by the usual short names), or null when the page body has no such part (named by its own name)."""
import argparse, gzip, json, os, re, sqlite3, struct, sys
from array import array
import numpy as np

Q = 10.0   # units per mm (0.1 mm)

BONE = re.compile(r'(vertebra|vertebrae|sacrum|coccyx|clavicula|scapula|hip|ilium|ischium|pubis|femur|tibia|fibula|humerus|radius|ulna|rib|sternum|skull|patella|bone|pelvis)', re.I)
VESSEL = re.compile(r'(aorta|vena|vein|artery|iliac_(vena|artery)|vessel)', re.I)
NERVE = re.compile(r'(spinal_cord|spinal_canal|nerve|brain)', re.I)
ORGAN = re.compile(r'(lung|heart|liver|spleen|kidney|adrenal|gallbladder|pancreas|bowel|colon|esophagus|stomach|bladder|prostate|duodenum|trachea|thyroid)', re.I)
JOINT = re.compile(r'(disc|joint|ligament)', re.I)


def layer_of(name):
    """only for a part the page body has no twin of: the layer by its name (its colour on the page is that layer's)"""
    for rx, lay in ((JOINT, 'joint'), (VESSEL, 'vessel'), (NERVE, 'nerve'), (ORGAN, 'organ'), (BONE, 'bone')):
        if rx.search(name): return lay
    return 'muscle'


def short_keys(name):
    """the usual short names of the page body for a part named by the trace: femur_left -> femur_l, vertebrae_C7 -> vertebra_c7"""
    n = name.lower(); n = re.sub(r'_left$', '_l', n); n = re.sub(r'_right$', '_r', n)
    out = [n, n.replace('vertebrae_', 'vertebra_'), n.replace('disc_', 'intervertebral_disc_').replace('_', '-', 0)]
    m = re.match(r'disc_([a-z]\d+)_([a-z]\d*)$', n)
    if m: out.append('intervertebral_disc_%s-%s' % m.groups())
    return out


def label_of(name):
    m = re.match(r'(.*)_(left|right|[lr])$', name, re.I)
    base, side = (m.group(1), m.group(2).lower()[0]) if m else (name, '')
    base = base.replace('_', ' ').strip()
    return (('Left ' if side == 'l' else 'Right ') if side else '') + (base[:1].upper() + base[1:] if not side else base)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('person_dir'); ap.add_argument('db'); ap.add_argument('person')
    a = ap.parse_args()
    rows = []
    for l in ('muscles', 'parts', 'organs', 'vessels', 'nerves', 'joints'):
        f = os.path.join(a.person_dir, l + '.json')
        if os.path.exists(f): rows += json.load(open(f, encoding='utf8'))
    by_key = {r['merge_from']: r for r in rows if r.get('merge_from')}
    c = sqlite3.connect('file:%s?mode=ro' % a.db.replace('\\', '/'), uri=True)
    scans = {s: {'pixel': p, 'spacing': sp} for s, p, sp in c.execute('select scan,pixel_mm,spacing_mm from scan where person=?', (a.person,))}
    parts = c.execute('select aim,name,refs from part where person=? order by name', (a.person,)).fetchall()
    pts = {}      # the whole table in one pass, in the order it was written: {part: {(scan, tool): rows}}
    for aim, scan, tool, sl, x, y, z in c.execute('select aim,scan,tool,slice,x,y,z from point where person=? order by rowid', (a.person,)):
        pts.setdefault(aim, {}).setdefault((scan, tool), array('d')).extend((sl, x, y, z))
    head = {'q': Q, 'parts': [], 'scans': scans}; body = []; total = 0; matched = 0
    for aim, name, refs in parts:
        hit = None
        for k in [x for x in (refs or '').split(',') if x] + short_keys(name):
            if k in by_key: hit = by_key[k]; break
        groups = []
        for (scan, tool), d in sorted(pts.get(aim, {}).items()):
            d = np.frombuffer(d, dtype=np.float64).reshape(-1, 4)
            s = d[:, 0].astype(np.int64); q = np.round(d[:, 1:] * Q).astype(np.int64)
            key = np.concatenate([s[:, None], q], axis=1)
            _, first = np.unique(key, axis=0, return_index=True)
            keep = np.sort(first); s, q = s[keep], q[keep]
            dq = np.diff(q, axis=0, prepend=np.zeros((1, 3), dtype=np.int64))
            assert np.abs(dq).max() < 32767 and s.max() < 65535
            body += [s.astype('<u2').tobytes(), dq[:, 0].astype('<i2').tobytes(), dq[:, 1].astype('<i2').tobytes(), dq[:, 2].astype('<i2').tobytes()]
            groups.append({'scan': scan, 'tool': tool, 'n': int(len(s))}); total += len(s)
        if not groups: continue
        matched += hit is not None
        head['parts'].append({'aim': aim, 'name': name, 'label': hit['label'] if hit else label_of(name), 'pid': hit['id'] if hit else None,
                              'layer': hit['system'] if hit else layer_of(name), 'groups': groups})
    h = json.dumps(head, separators=(',', ':')).encode('utf8'); h += b' ' * (-len(h) % 4)
    out = os.path.join(a.person_dir, 'rings.bin.gz')
    with open(out + '.tmp', 'wb') as f:
        f.write(gzip.compress(struct.pack('<I', len(h)) + h + b''.join(body), 6, mtime=0))
    os.replace(out + '.tmp', out)
    print('rings: %d parts (%d with a twin on the page), %d points, %d bytes -> %s' % (len(head['parts']), matched, total, os.path.getsize(out), out))


if __name__ == '__main__': main()
