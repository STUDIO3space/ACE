#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""page_from_body.py BODY.pkl SEX OUT: one merged body in, one ACE page folder out.

Inputs besides the body are SHARED ONLY: the reference tables (--refs: parts-F/M.tsv, std_parts-F/M.pkl), the page
code folder (--code: only code files are copied, never its person/ folder), the colour and text tables beside this
script (shared/), and this person's own NIfTI series (--scans, a folder of one person's *.nii.gz).
Nothing is read from another person's page folder.

usage: run.py BODY.pkl male|female OUT --scans DIR --refs DIR --code DIR --person sub-002
       [--dataset TEXT --url U --license L --paper TEXT --paper-url U]
Needs: numpy, nibabel, Pillow, DracoPy, fast_simplification."""
import argparse, collections, csv, glob, gzip, json, os, pickle, re, shutil, subprocess, sys, time
from multiprocessing import Pool
import numpy as np

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H); sys.path.insert(0, os.path.join(H, 'shared'))
import glbio, colors_texts as CT
from name_rules import R as NAME_RULES

LAYERS = ['parts', 'muscles', 'organs', 'vessels', 'nerves', 'joints']
CAT2F = {'skeleton': 'parts', 'muscles': 'muscles', 'viscera': 'organs', 'lymphoid': 'organs',
         'cardiovascular': 'vessels', 'nervous': 'nerves', 'joints': 'joints'}
SYSTEM = {'parts': 'bone', 'muscles': 'muscle', 'organs': 'organ', 'vessels': 'vessel', 'nerves': 'nerve', 'joints': 'joint'}
DOES = {'bone': 'Hard framework that carries load and protects organs.', 'muscle': 'Contracts to move or hold the body.'}
SKIN = re.compile(r'^(skin|(areola|nipple|areolar_tubercles)_[lr])$')
SCAN_METHOD = 'merged with the scan (whole-body merge)'
ASSUMED = 'reference part, set in this body (the merge has no scan for it)'
# page code: these and nothing else come from the code folder
CODE = ['app.bundle.js', 'app.bundle.js.gz', 'bvhworker.min.js', 'features.js', 'features.json', 'icon-192.png', 'icon-512.png',
        'icons', 'index.html', 'lib', 'manifest.webmanifest', 'public.js', 'selfupdate.js', 'std', 'sw.js', 'tapwin.js', 'views1229.js', 'rings.js']


def helper(name):
    """A node of the source model that is no body part (group headers, unnamed objects)."""
    if name.endswith('.g') or name.endswith('.j'): return 'group or helper node of the source model, not a body part'
    if name.startswith('?'): return 'object with no name in the source model'
    return None


def norm(s): return re.sub(r'[^a-z0-9]', '', str(s).lower())


def label_of(name):
    m = re.match(r'(.*)_([lrLR])$', name)
    base, side = (m.group(1), m.group(2).lower()) if m else (name, '')
    base = base.replace('_', ' ').replace('*', '').strip()
    if side: return ('Left ' if side == 'l' else 'Right ') + base
    return base[:1].upper() + base[1:]


def wr(path, data):
    mode = 'wb' if isinstance(data, bytes) else 'w'
    with open(path + '.tmp', mode, **({} if mode == 'wb' else {'encoding': 'utf8'})) as h: h.write(data)
    os.replace(path + '.tmp', path)


def dumps(o): return json.dumps(o, separators=(',', ':'), ensure_ascii=False)


# ---------- parts ----------
def parts(body, sex, refs, person_dir):
    X = 'F' if sex == 'female' else 'M'
    table = {r['name'].strip(): r for r in csv.DictReader(open(os.path.join(refs, 'parts-%s.tsv' % X), encoding='utf8'), delimiter='\t')}
    std = pickle.load(open(os.path.join(refs, 'std_parts-%s.pkl' % X), 'rb'))
    by = {}
    for x in std: by.setdefault(norm(x['name']), x)
    for x in std:
        if x.get('orig'):
            o = str(x['orig']); m = re.match(r'(.*)\.([lr])$', o)
            by.setdefault(norm(o), x)
    rows = {f: [] for f in LAYERS}; meshes = {f: [] for f in LAYERS}; left = []; match = []
    used = set(); nxt = 20000
    for k, p in body.items():
        why = 'skin surface, not drawn (no-skin rule)' if SKIN.match(k.lower()) else helper(k)
        try:
            V = np.asarray(p['V'], dtype=np.float32); F = np.asarray(p['F'], dtype=np.int64).reshape(-1, 3)
            if not why and (len(V) < 3 or len(F) < 1): why = 'the body has no triangles for it'
            if not why and (not np.isfinite(V).all() or F.max() >= len(V) or F.min() < 0): why = 'placeholder: the part\'s points or triangles are broken (not drawn, not guessed)'
        except Exception as e:
            V = F = None; why = why or 'placeholder: the part could not be read (%s)' % str(e)[:80]
        if why: left.append((k, why)); continue
        s = by.get(norm(k))
        if s and s['id'] not in used:
            i, name = int(s['id']), s['name']
        else:
            i, name, s = nxt, re.sub(r'_([lr])$', lambda m: '_' + m.group(1).upper(), k), None; nxt += 1
        used.add(i)
        t = table.get(name) or {}
        f = CAT2F[t.get('category') or p['cat']]
        sysm = SYSTEM[f]; lab = label_of(name); scan = p['status'] == 'merged'
        state = 'scan' if scan else 'standard'
        src = SCAN_METHOD if scan else {'standard': '%s reference body (Z-Anatomy, BodyParts3D), as published' % sex.capitalize(), 'note': 'the merge left this part with the body'}
        meth = SCAN_METHOD if scan else ASSUMED
        lab = levels(lab)
        x = {'id': i, 'name': name, 'label': lab, 'state': state, 'method': meth, 'source': src, 'standard': not scan,
             'system': sysm, 'does': DOES.get(sysm, ''), 'merge_from': k, 'family': t.get('family', '')}
        x['meta'] = {kk: x[kk] for kk in ('id', 'name', 'label', 'state', 'method', 'system', 'source', 'standard', 'does', 'family')}
        x['meta']['use'] = 'measured' if scan else 'educational'
        x['comp'] = None
        col = color_of(f, sysm, state, lab, name, i)
        if col: x['color'] = col
        rows[f].append(x); meshes[f].append(('%s_%s' % (i, name), V, F))
        match.append((k, name, i, f, 'scanned' if scan else 'assumed', 'reference table' if s else 'not in the reference table: named from the body'))
    for f in LAYERS:
        glbio.write_glb(os.path.join(person_dir, f + '.glb'), meshes[f], gen='page-from-body')
        wr(os.path.join(person_dir, f + '.json'), dumps(rows[f]))
    import peel; peel.write(person_dir, rows, meshes)      # which muscles the peel slider takes off first
    wr(os.path.join(person_dir, 'parts.json.gz'), gzip.compress(open(os.path.join(person_dir, 'parts.json'), 'rb').read(), 9))
    for f in ('fat', 'fluid'):
        glbio.write_glb(os.path.join(person_dir, f + '.glb'), [], gen='page-from-body'); wr(os.path.join(person_dir, f + '.json'), '[]')
    wr(os.path.join(person_dir, 'layers.json'), '["muscles", "organs", "nerves", "joints", "vessels"]')
    return rows, left, match


def plain(k):
    k = re.sub(r'[^a-z0-9()-]+', '_', k.lower())
    return re.sub(r'_+', '_', k.replace('_)', ')').replace('(_', '(')).strip('_')


BYNAME = {t: {plain(k): v for k, v in d.items()} for t, d in
          json.load(open(os.path.join(H, 'shared', 'data', 'by-name.json'), encoding='utf8')).items()}


def levels(lab):
    """Levels of the spine are written the way people write them: L3, C5-C6"""
    return re.sub(r'\b([ctls])(\d{1,2})\b', lambda m: m.group(0).upper(), lab)


def forms(name):
    """The same part's name in the ways the tables write it, exact first. A running number is never used: it changes from body to body."""
    k = plain(name)
    out = [k]
    b = re.sub(r'_[lr]$', '', k); out.append(b)
    if k[-2:] in ('_l', '_r'): out.append(b + ('_left' if k.endswith('_l') else '_right'))
    b = re.sub(r'(^|_)(left|right)_', r'\1', b); out.append(b)
    out.append(re.sub(r'_muscle$', '', b)); out.append(b.replace('oesoph', 'esoph'))
    m = re.match(r'intervertebral_disc_(\w+)-(\w+)$', b)
    if m: out.append('disc_%s_%s' % m.groups())
    if b.startswith('vertebra_'): out.append(b.replace('vertebra_', 'vertebrae_'))
    for pat, to in SAME:
        if re.search(pat, b): out.append(to)
    seen = []
    for o in out:
        o = plain(o)
        if o not in seen: seen.append(o)
    return seen


# larger structure whose words fit when a part has none of its own: general rules on the name
SAME = [(r'^atlas_\(c', 'vertebrae_c1'), (r'^axis_\(c', 'vertebrae_c2'), (r'^posterior_femoral_cutaneous', 'posterior_root_of_posterior_femoral_cutaneous_nerve'), (r'^gluteus_maximus', 'gluteus_maximus_left'), (r'^gluteus_medius', 'gluteus_medius_left'), (r'^gluteus_minimus', 'gluteus_minimus_left'),
        (r'disc_l5-s1', 'disc_l5_s'), (r'^inferior_vein_of_left_ventricle', 'inferior_vein_of_ventricle'), (r'vein_of_left_lung|vein_of_lung', 'superior_pulmonary_vein'), (r'aorta', 'aorta'), (r'colon$', 'colon'), (r'^jejunum|^ileum', 'small_bowel'),
        (r'lobe_of_lung', 'lung_left'), (r'segment_of_liver', 'liver'), (r'lobe_of_thymus', 'lobe_of_thymus'), (r'atrium$|ventricle$', 'heart'),
        (r'suprarenal_gland', 'adrenal_gland_left'), (r'^hip_bone', 'hip_left'), (r'^clavicle', 'clavicula_left'), (r'^scapula', 'scapula_left'),
        (r'^femur', 'femur_left'), (r'^humerus', 'humerus_left'), (r'^kidney', 'kidney_left'), (r'^iliacus|^psoas', 'iliopsoas_left'),
        (r'iliac_artery', 'iliac_artery_left'), (r'iliac_vein', 'iliac_vena_left'), (r'inferior_vena_cava', 'inferior_vena_cava'),
        (r'iliocostalis', 'autochthon_left'), (r'portal_vein', 'portal_vein_and_splenic_vein')]


def by_name(table, name):
    for k in forms(name):
        if k in BYNAME[table]: return BYNAME[table][k]
    return None


def color_of(layer, sysm, state, lab, name, i):
    """Same rule as the live colour step: the table by name first, then the general name rules, then the system."""
    kind = by_name('kinds', name)
    if not kind:
        for kk, pat in NAME_RULES[layer]:
            if re.search(pat, name.lower()):
                kind = kk if kk in CT.PAL else None; break
    if not kind: kind = CT.kind_of(sysm, lab, '', '')
    return CT.color_for(sysm, state, lab, name, kind)


def texts(rows, sex, person_dir):
    who = 'woman' if sex == 'female' else 'man'
    byname = {}
    for l in open(os.path.join(H, 'shared', 'data', 'matches.tsv'), encoding='utf8').read().splitlines()[1:]:
        c = l.split('\t')
        if len(c) >= 4 and c[3]:
            byname[norm(c[0])] = {'kind': c[1], 'title': c[2], 'text': c[3], 'url': 'https://en.wikipedia.org/wiki/' + c[2].replace(' ', '_')}
    out = ['id\tname\tdescription\tdescription_title\tdescription_url\ttappable']; have = 0; n = 0
    for f in LAYERS:
        for x in rows[f]:
            i, nm = x['id'], x['name']; n += 1
            base = re.sub(r'_[lrLR]$', '', nm)
            t = None
            t = by_name('texts', nm) or byname.get(norm(base))
            tid = 'mine-%s' % i if f == 'parts' else 'mine-%s-%s' % (i, nm)
            tap = 'no' if re.search(r'not sure|unsure|unknown|unnamed', x['label'], re.I) else 'yes'
            if t:
                have += 1
                s = re.sub(r'\bstandard\b', 'usual', t['text'].replace('\t', ' ').replace('\n', ' '), flags=re.I)
                if t.get('kind') == 'general': s = 'Related structure, ' + t['title'] + ': ' + s
                out.append('\t'.join([tid, nm, s, t['title'], t['url'], tap]))
            else: out.append('\t'.join([tid, nm, '', '', '', tap]))
    wr(os.path.join(person_dir, 'parts.tsv'), '\n'.join(out) + '\n')
    return have, n


# ---------- scan pictures ----------
def save(job):
    a, path = job
    from PIL import Image
    im = Image.fromarray(a, 'L')
    if path.endswith('.webp'): im.convert('RGB').save(path, quality=80, method=4)
    else: im.save(path)


def load_lps(path):
    """volume and the LPS (mm) affine of voxel indices"""
    import nibabel as nib
    n = nib.load(path); A = np.diag([-1.0, -1.0, 1.0, 1.0]) @ n.affine
    v = np.asarray(n.dataobj, dtype=np.float32)
    if v.ndim > 3: v = v[..., 0]
    hi = np.percentile(v, 99.5) or 1.0
    return (np.clip(v / hi, 0, 1) * 255).astype(np.uint8), A


def native(v, A):
    """reorder to (column, row, slice): slice = the thickest (else last) axis; columns toward +x/+y, rows toward -z (or +y when axial)"""
    step = np.linalg.norm(A[:3, :3], axis=0)
    k = int(np.argmax(step)) if step.max() > 1.05 * np.median(step) else 2
    a, b = [i for i in range(3) if i != k]
    D = A[:3, :3] / step
    normal = int(np.argmax(abs(D[:, k])))
    want_col, want_row = {2: ((0, 1), (1, 1)), 0: ((1, 1), (2, -1)), 1: ((0, 1), (2, -1))}[normal]
    if abs(D[want_col[0], a]) < abs(D[want_col[0], b]): a, b = b, a
    v = v.transpose(a, b, k); M = np.eye(4); M[:, :] = A[:, [a, b, k, 3]]
    for ax, (world, sign) in ((0, want_col), (1, want_row), (2, (normal, 1))):
        if M[world, ax] * sign < 0:
            M[:3, 3] += M[:3, ax] * (v.shape[ax] - 1); M[:3, ax] *= -1; v = np.flip(v, ax)
    return v, M


def r(a, nd=4): return [round(float(x), nd) for x in a]


def series_entries(files, credit, out_dir, pool):
    """files: {key: path}. The first whole-body in-phase series is the main one."""
    NAMES = {'DIXONbodyIN': 'whole body', 'MPRAGE': 'brain detail', 'DIXONbodyOUT': 'whole body, opposed phase',
             'DIXONbodyW': 'whole body, water only', 'DIXONheadIN': 'head to neck, in phase, 2 mm slices',
             'DIXONheadOUT': 'head to neck, opposed phase, 2 mm slices', 'DIXONheadW': 'head to neck, water only, 2 mm slices',
             'FASTVIEW': 'whole body, overview'}
    order = [k for k in NAMES if k in files] + sorted(k for k in files if k not in NAMES)
    scans, jobs, main = [], [], None
    more = 0
    for key in order:
        v, A = load_lps(files[key])
        v, M = native(v, A)
        primary = key in ('DIXONbodyIN', 'MPRAGE')
        if primary: sid, ext = 's01-%03d' % (1 if key == 'DIXONbodyIN' else 2), 'png'
        else: more += 1; sid, ext = 'more%02d' % (more + 4), 'webp'
        slices = []
        for n in range(v.shape[2]):
            name = 'slices/%s-%05d.%s' % (sid, n + 1, ext) if primary else 'slices/%s-%04d.%s' % (sid, n + 1, ext)
            jobs.append((np.ascontiguousarray(v[:, :, n].T), os.path.join(out_dir, name)))
            slices.append({'origin': r(M[:3, 3] + M[:3, 2] * n), 'u': r(M[:3, 0]), 'v': r(M[:3, 1]), 'file': name,
                           'size': [int(v.shape[0]), int(v.shape[1])], 'n': n + 1})
        e = dict(label=NAMES.get(key, key), series=sid, date='', modality='MR', about='', reference=False, note='', **credit)
        if key == 'MPRAGE': e['region'] = 'detail1'
        if not primary: e.update(more=True, combine=False, region='detail%d' % (more + 1), note='')
        e['slices'] = slices
        scans.append(e)
        if key == 'DIXONbodyIN': main = (v, M)
    built = []
    if main:
        v, M = main; step = np.linalg.norm(M[:3, :3], axis=0)
        if abs(M[2, 2]) > 0.9 * step[2]:                       # axial main series: build front and side views from it
            px, dz = step[0], step[2]; rows = int(round((v.shape[2] - 1) * dz / px)) + 1
            zi = (v.shape[2] - 1) - np.arange(rows) * px / dz    # row 0 = highest slice
            lo = np.clip(np.floor(zi).astype(int), 0, v.shape[2] - 1); hi = np.clip(lo + 1, 0, v.shape[2] - 1)
            w = (zi - lo).astype(np.float32)
            top = M[:3, 3] + M[:3, 2] * (v.shape[2] - 1)
            down = [0.0, 0.0, -float(px)]
            for view, ax, idx, sid in (('front', 1, range(6, v.shape[1] - 6, 9), 's01-001-front'),
                                       ('side', 0, range(16, v.shape[0] - 16, 9), 's01-001-side')):
                slices = []
                for n, i in enumerate(idx):
                    p = (v[:, i, :] if ax == 1 else v[i, :, :]).astype(np.float32)   # (other, z)
                    img = (p[:, lo] * (1 - w) + p[:, hi] * w).T
                    if img.max() < 25: continue
                    name = 'slices/built-%s-%03d.png' % (view, len(slices) + 1)
                    jobs.append((np.ascontiguousarray(img.astype(np.uint8)), os.path.join(out_dir, name)))
                    u = M[:3, 0] if ax == 1 else M[:3, 1]
                    slices.append({'origin': r(top + M[:3, ax] * i), 'u': r(u), 'v': down, 'file': name,
                                   'size': [int(img.shape[1]), int(img.shape[0])], 'n': len(slices) + 1})
                e = dict(label='%s view built from the cross slices, whole body' % view, series=sid, date='', modality='MR',
                         about='built from the cross slices', reference=False, note='built from the cross slices', built=True, **credit)
                if view == 'side': e['open_n'] = len(slices) // 2 + 1
                e['slices'] = slices; built.append(e)
    pool.map(save, jobs, chunksize=8)
    k = 2 if len(scans) > 1 and scans[1]['series'] == 's01-002' else 1
    return scans[:k] + built + scans[k:], len(jobs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('body'); ap.add_argument('sex', choices=['male', 'female']); ap.add_argument('out')
    ap.add_argument('--scans', required=True); ap.add_argument('--refs', required=True); ap.add_argument('--code', required=True)
    ap.add_argument('--person', required=True, help='public id of this person, e.g. sub-002')
    ap.add_argument('--dataset', default='DEPICT-RH Multimodal-HC public dataset (Hinge et al., Scientific Data 13, 1817, 2026)')
    ap.add_argument('--url', default='https://huggingface.co/datasets/DEPICT-RH/Multimodal-HC')
    ap.add_argument('--license', default='CC BY 4.0')
    ap.add_argument('--paper', default='Hinge et al., Scientific Data 13, 1817 (2026)')
    ap.add_argument('--paper-url', default='https://doi.org/10.1038/s41597-026-08157-4')
    ap.add_argument('--points-db', default=None, help='points.db of the run: its data points go to person/rings.bin.gz for the scan button\'s second look (read when that button is first pressed)')
    ap.add_argument('--points-person', default=None, help='the person name inside points.db (default: --person)')
    ap.add_argument('--lod', default='0.15'); ap.add_argument('--any-name', action='store_true', help='the scan folder is this person\'s own by construction (ace start): file names need not hold the public id')
    a = ap.parse_args()
    T = []; t0 = [time.time(), time.time()]
    def lap(n):
        T.append((n, round(time.time() - t0[1], 1))); t0[1] = time.time(); print(n, T[-1][1], 's', flush=True)
    out = os.path.abspath(a.out); P = os.path.join(out, 'person')
    if os.path.exists(out): sys.exit('OUT exists already: %s (give a new folder)' % out)
    os.makedirs(os.path.join(P, 'slices'))
    for n in CODE:
        s = os.path.join(a.code, n)
        if os.path.isdir(s): shutil.copytree(s, os.path.join(out, n), ignore=shutil.ignore_patterns('*.PRIOR*'))
        elif os.path.exists(s): shutil.copy2(s, os.path.join(out, n))
    lap('page code')
    body = pickle.load(open(a.body, 'rb')); lap('read body')
    rows, left, match = parts(body, a.sex, a.refs, P); lap('parts to layers')
    have, n = texts(rows, a.sex, P); lap('texts')
    files = {}
    for f in ([] if a.scans == 'none' else sorted(glob.glob(os.path.join(a.scans, '*.nii.gz')))):   # --scans none: a body with no scan of its own (the untouched reference body)
        m = re.search(r'acq-([A-Za-z0-9]+)', os.path.basename(f))
        if '_chunk-' in os.path.basename(f): continue     # pieces of a series that is also given whole
        if not a.any_name and a.person not in os.path.basename(f): sys.exit('a scan of another person in --scans: ' + f)
        files[m.group(1) if m else os.path.basename(f)[:-7]] = f
    sx = 'F' if a.sex == 'female' else 'M'
    credit = dict(dataset='%s, %s, %s' % (a.dataset, a.person, sx), url=a.url, license=a.license, paper=a.paper, paper_url=a.paper_url)
    with Pool(max(2, (os.cpu_count() or 4) // 2)) as pool:
        scans, npic = series_entries(files, credit, P, pool)
    wr(os.path.join(P, 'scans.json'), dumps({'frame': 'scanner mm (DICOM patient LPS), not yet placed on a body', 'scans': scans, 'pictures': []}))
    lap('scan pictures')
    # facts: only what the files say
    wr(os.path.join(P, 'body.json'), dumps({'age': None, 'sex': a.sex, 'height_mm': None, 'weight_g': None, 'from': {'sex': 'dataset'}}))
    wr(os.path.join(P, 'given.json'), dumps([{'field': k, 'source': 'the dataset' if v else 'MISSING: not in the files held; nothing is guessed', 'value': v}
                                            for k, v in (('age', None), ('sex', a.sex), ('height', None), ('weight', None))]))
    subprocess.run([sys.executable, os.path.join(H, 'build_lod.py'), P, a.lod], check=True, stdout=subprocess.DEVNULL, creationflags=(0x08000000 if os.name == 'nt' else 0)); lap('light copies')
    if a.points_db:
        subprocess.run([sys.executable, os.path.join(H, 'rings.py'), P, a.points_db, a.points_person or a.person], check=True, creationflags=(0x08000000 if os.name == 'nt' else 0)); lap('data points')
    v = time.strftime('%Y%m%d%H%M%S'); os.makedirs(os.path.join(out, 'api')); wr(os.path.join(out, 'api', 'version'), v)
    sw = os.path.join(out, 'sw.js'); s = open(sw, encoding='utf8').read()
    wr(sw, re.sub(r'const V="[^"]*"', 'const V="ace-public-%s"' % v, s, count=1))
    par = os.path.dirname(out); tag = os.path.basename(out)
    wr(os.path.join(par, 'LEFT-OUT-%s.tsv' % tag), 'part\twhy\n' + ''.join('%s\t%s\n' % l for l in left))
    wr(os.path.join(par, 'MATCH-%s.tsv' % tag), 'body part\tdrawn entry\tid\tlayer\tscanned or assumed\thow\n' + ''.join('\t'.join(map(str, m)) + '\n' for m in match))
    count = {'in': len(body), 'drawn': len(match), 'left_out': len(left), 'left_out_why': collections.Counter(w for _, w in left),
             'scanned': sum(m[4] == 'scanned' for m in match), 'assumed': sum(m[4] == 'assumed' for m in match),
             'not_in_reference_table': sum(m[5] != 'reference table' for m in match), 'with_text': have, 'pictures': npic,
             'breast_entries': [m[1] for m in match if m[1].lower().startswith('breast')],
             'seconds': dict(T, total=round(time.time() - t0[0], 1))}
    wr(os.path.join(par, 'COUNT-%s.json' % tag), json.dumps(count, indent=1))
    print(json.dumps(count))
    assert count['in'] == count['drawn'] + count['left_out']


if __name__ == '__main__': main()
