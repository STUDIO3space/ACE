#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""her_glb_in.py FRAME.glb FRAME_SOURCES.tsv [SOFT.glb SOFT_SOURCES.tsv] OUT_BODY.pkl --refs REFS --tag F
Takes the output format of mri-her-frame-1231 (frame/her-frame.glb, each bone and the skin by node name; SOURCES.tsv: part, source, scanned or added)
and mri-her-soft-1231 (soft/her-soft.glb, soft/SOURCES.tsv) UNCHANGED and writes the body.pkl the page builder (run.py) reads:
name -> {V, F, cat, status('merged' = scanned, 'with the body' = added)}. Node names may be 'name' or 'id_name'. Category from the reference table
(parts-F.tsv) by name; a name not in it is stopped, not guessed. Two sources for one part = stopped (one part, one source). Nothing is changed in the glb files."""
import numpy as np
import argparse, csv, os, pickle, re, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import glbio


def sources(path):
    rows = list(csv.reader(open(path, encoding='utf8'), delimiter='\t'))
    head = [h.strip().lower() for h in rows[0]]
    ip = next((i for i, h in enumerate(head) if h in ('part', 'name')), 0)
    isr = next((i for i, h in enumerate(head) if 'source' in h), 1)
    isc = next((i for i, h in enumerate(head) if 'scan' in h or 'added' in h or h in ('kind', 'how')), None)
    out = {}
    for r in rows[1:]:
        if len(r) <= max(ip, isr) or not r[ip].strip(): continue   # a row with no part name names nothing
        src = r[isr].strip()
        if isc is not None and len(r) > isc: how = r[isc].strip().lower()
        else: how = 'scanned' if re.search(r'own ct|traced from her|scan', src.lower()) else 'added'   # mri-her-soft format: part, system, source (no scanned/added column)
        out[r[ip].strip()] = (src, how)
    return out


def systems(path):
    rows = list(csv.reader(open(path, encoding='utf8'), delimiter='\t')); head = [h.strip().lower() for h in rows[0]]
    if 'system' not in head: return {}
    ip = next((i for i, h in enumerate(head) if h in ('part', 'name')), 0); i2 = head.index('system')
    return {r[ip].strip(): r[i2].strip() for r in rows[1:] if len(r) > max(ip, i2) and r[ip].strip()}


def strip_id(n): return re.sub(r'^\d+_', '', n)


ORD = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth']
SYSCAT = {'vessels': 'cardiovascular', 'muscles': 'muscles', 'nerves': 'nervous', 'joints': 'joints', 'lymph': 'lymphoid', 'organs': 'viscera', 'fascia': 'muscles', 'breast': 'viscera', 'fat': 'viscera', 'skeleton': 'skeleton'}


def table_name(n, cat):
    """Her files' own names -> the reference table's names by fixed spelling rules (left/right, rib number, vertebra). Never a guess: no rule fits = stays as it is."""
    if n in cat: return n
    m = re.sub(r'_left$', '_l', n); m = re.sub(r'_right$', '_r', m)
    r = re.match(r'rib_(left|right)_(\d+)$', n)
    if r and 1 <= int(r.group(2)) <= 12: m = '%s_rib_%s' % (ORD[int(r.group(2)) - 1], r.group(1)[0])
    m = m.replace('clavicula_', 'clavicle_').replace('hip_', 'hip_bone_') if m.startswith(('clavicula_', 'hip_')) else m
    v = re.match(r'vertebrae_([CTLS])(\d+)$', n)
    if v: m = {'C1': 'atlas_(c1)', 'C2': 'axis_(c2)'}.get(v.group(1) + v.group(2), 'vertebra_%s%s' % (v.group(1).lower(), v.group(2)))
    return m if m in cat else n


def run(pairs, refs, tag, out):
    cat = {}
    for r in csv.DictReader(open(os.path.join(refs, 'parts-%s.tsv' % tag), encoding='utf8'), delimiter='\t'): cat[r['name'].strip()] = r['category']
    body, problems, unmapped, same, skipped = {}, [], [], [], []
    for glb, src in pairs:
        S = sources(src); SY = systems(src); nodes = glbio.read_glb(glb)[1]
        for n, (V, F) in nodes.items():
            if not n.strip(): skipped.append('%s: a node with no name (%d faces), left out and listed; the run goes on' % (os.path.basename(glb), len(F))); continue
            k = n if n in S else strip_id(n)
            if k not in S: problems.append('%s: node %s has no row in %s' % (os.path.basename(glb), n, os.path.basename(src))); continue
            a_ = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); area = float(np.linalg.norm(a_, axis=1).sum()) / 2 if len(F) else 0.0
            if len(V) == 0 or len(F) == 0 or not np.isfinite(V).all() or int(F.max()) >= len(V) or area <= 1e-6 * max(1.0, float(np.ptp(V, axis=0).max()) ** 2):
                skipped.append('%s: all triangles collapsed (area 0), left out as a marked placeholder' % k); continue   # the page builder's Draco step stops on such a mesh
            tn = table_name(k, cat); c = cat.get(tn) or ('skin' if k.lower() == 'skin' else None)
            if c is None:   # her own part with no row in the reference table: kept under her name, category from its own system column (frame = bones), and LISTED
                c = SYSCAT.get(SY.get(k, 'skeleton' if 'frame' in os.path.basename(src).lower() or 'frame' in os.path.basename(os.path.dirname(src)).lower() else ''))
                if c is None: problems.append('%s: not in the reference table and no system to take a category from' % k); continue
                unmapped.append(k); tn = k
            if tn in body:
                o = body[tn]
                if o['V'].shape == V.shape and o['F'].shape == F.shape and (o['V'] == V).all() and (o['F'] == F).all(): same.append(tn); continue   # the same mesh twice (frame and soft both carry it): one part, one source, nothing lost
                problems.append('part %s has two different sources (one part, one source)' % tn); continue
            k0 = k; k = tn
            body[k] = {'V': V, 'F': F, 'cat': c, 'status': 'merged' if 'scan' in S[k0][1] else 'with the body', 'size': S[k0][0]}
        miss = set(S) - {strip_id(n) for n in nodes} - set(nodes)
        if miss: problems.append('%s lists %d parts not in the glb, e.g. %s' % (os.path.basename(src), len(miss), sorted(miss)[:3]))
    if skipped: print('SKIPPED (marked, %d): ' % len(skipped) + '; '.join(skipped)); open(out + '.skipped.tsv', 'w').write('what\n' + '\n'.join(skipped) + '\n')
    if same: print('same mesh in both files, taken once: %s' % same)
    if problems: sys.exit('STOPPED:\n  ' + '\n  '.join(problems[:20]))
    if unmapped: open(out + '.unmapped.tsv', 'w').write('part\n' + '\n'.join(unmapped) + '\n'); print('her own names with no row in the reference table (kept under her name, listed in %s.unmapped.tsv): %d' % (os.path.basename(out), len(unmapped)))
    pickle.dump(body, open(out, 'wb')); print('body.pkl: %d parts (%d scanned, %d added)' % (len(body), sum(p['status'] == 'merged' for p in body.values()), sum(p['status'] != 'merged' for p in body.values())))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('files', nargs='+'); ap.add_argument('--refs', required=True); ap.add_argument('--tag', default='F')
    a = ap.parse_args(); *f, out = a.files
    if len(f) % 2: sys.exit('give GLB SOURCES pairs, then OUT.pkl')
    run(list(zip(f[0::2], f[1::2])), a.refs, a.tag, out)
