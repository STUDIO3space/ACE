# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. Programs and data by others keep their own names and licenses.
"""scans-to-points: trace every NIfTI series of each person and keep every outline point in one SQLite database, saved after each series.
use: python -m ace.pipeline.trace.s2p work CONFIG.json ts|tss|mm      trace all series with one tool (resumes; run the tools side by side)
     python -m ace.pipeline.trace.s2p report CONFIG.json OUTDIR       SERIES.tsv, TIMES.tsv, OFFSETS.tsv, GATE-1.txt
     python -m ace.pipeline.trace.s2p ingest CONFIG.json ts|tss|mm    put masks already on disk into the database again
CONFIG: {"work": dir, "db": file, "ref_scan": "body-IN", "python": {"tss": PY, "mm": PY}, "env": {...},
 "mm_scripts": folder holding MuscleMap's scripts package, "people": [{"person","folder" (NIfTI + json + .place.json/.place.npy),"outlines_db","parts_tsv"}]}
Run it with the TotalSegmentator python (nibabel, numpy, scipy, skimage); the tools use the graphics card the computer has (cuda, mps) or the processor.
AIM = the component number of the person's own page (outline-db component table, then parts.tsv); refs = standard part numbers.
A part with no number gets a negative stand-in made from its name (same for every person), never a guessed number.
Points are scanner millimeters, DICOM LPS (x left, y back, z up); every scan of the visit is in that space (CT through its .place file)."""
import sys, os, re, json, glob, time, csv, zlib, sqlite3, subprocess, shutil

SCHEMA = """
CREATE TABLE IF NOT EXISTS point(person TEXT, aim INT, scan TEXT, slice INT, x REAL, y REAL, z REAL, tool TEXT, kind TEXT, side TEXT);
CREATE TABLE IF NOT EXISTS scan(person TEXT, scan TEXT, type TEXT, pixel_mm REAL, spacing_mm REAL, sharpness REAL, box TEXT, PRIMARY KEY(person,scan));
CREATE TABLE IF NOT EXISTS part(person TEXT, aim INT, name TEXT, kind TEXT, refs TEXT, volume_ml REAL, n_points INT, scan TEXT, PRIMARY KEY(person,aim));
CREATE TABLE IF NOT EXISTS volume(person TEXT, aim INT, scan TEXT, tool TEXT, ml REAL, points INT, PRIMARY KEY(person,aim,scan,tool));
CREATE TABLE IF NOT EXISTS component(person TEXT, aim INT, name TEXT, refs TEXT, links TEXT, PRIMARY KEY(person,aim));
CREATE TABLE IF NOT EXISTS outline(person TEXT, scan TEXT, slice INT, aim INT, tool TEXT, ring INT, hole INT, n_points INT);
CREATE TABLE IF NOT EXISTS component_state(person TEXT, aim INT, scans_in INT, points INT, step TEXT, PRIMARY KEY(person,aim));
CREATE TABLE IF NOT EXISTS trace(person TEXT, scan TEXT, tool TEXT, parts INT, points INT, seconds REAL, error TEXT, made TEXT, PRIMARY KEY(person,scan,tool));
CREATE TABLE IF NOT EXISTS event(n INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, person TEXT, step TEXT, ref TEXT, what TEXT);
CREATE TRIGGER IF NOT EXISTS event_outlines AFTER INSERT ON trace WHEN NEW.error='' AND NEW.points>0 BEGIN
 INSERT INTO event(time,person,step,ref,what) VALUES(NEW.made,NEW.person,'outline set',NEW.scan,NEW.tool||': '||NEW.parts||' parts, '||NEW.points||' points'); END;
CREATE TRIGGER IF NOT EXISTS event_scan AFTER INSERT ON scan WHEN NOT EXISTS(SELECT 1 FROM event WHERE person=NEW.person AND step='scan' AND ref=NEW.scan) BEGIN
 INSERT INTO event(time,person,step,ref,what) VALUES(datetime('now','localtime'),NEW.person,'scan',NEW.scan,NEW.type); END;
CREATE INDEX IF NOT EXISTS point_part ON point(person,aim,scan);
CREATE INDEX IF NOT EXISTS point_scan ON point(person,scan,tool);
"""
TSS = {1: 'spinal_cord', 2: 'spinal_canal', 50: 'sacrum', 100: 'disc_L5_S', 63: 'disc_C2_C3', 64: 'disc_C3_C4', 65: 'disc_C4_C5', 66: 'disc_C5_C6', 67: 'disc_C6_C7',
       71: 'disc_C7_T1', 91: 'disc_T12_L1', 92: 'disc_L1_L2', 93: 'disc_L2_L3', 94: 'disc_L3_L4', 95: 'disc_L4_L5'}
TSS.update({10 + i: 'vertebrae_C%d' % i for i in range(1, 8)}); TSS.update({20 + i: 'vertebrae_T%d' % i for i in range(1, 13)}); TSS.update({40 + i: 'vertebrae_L%d' % i for i in range(1, 7)})
TSS.update({71 + i: 'disc_T%d_T%d' % (i, i + 1) for i in range(1, 12)})


def connect(cfg):
    os.makedirs(os.path.dirname(cfg['db']), exist_ok=True)
    db = sqlite3.connect(cfg['db'], timeout=1800, check_same_thread=False)
    db.execute('PRAGMA journal_mode=WAL'); db.executescript(SCHEMA)
    for t, c in (('point', 'kind TEXT'), ('point', 'side TEXT'), ('scan', 'box TEXT')):      # files made before these columns
        try: db.execute('ALTER TABLE %s ADD COLUMN %s' % (t, c))
        except sqlite3.OperationalError: pass
    return db


def series(P, cfg):
    """every NIfTI file of the person's folder is one series"""
    out = []
    for f in sorted(glob.glob(os.path.join(P['folder'], '*.nii.gz'))):
        stem = f[:-7]; b = os.path.basename(stem)
        h = json.load(open(stem + '.json')) if os.path.exists(stem + '.json') else {}
        mod = h.get('Modality') or 'MR'
        c = re.search(r'_chunk-(\d+)', b); c = '-c' + c.group(1) if c else ''
        m = re.search(r'DIXON(body|head)(W|IN|OUT|F)(_|$)', b)
        if m:
            kind = {'W': 'water', 'IN': 'in phase', 'OUT': 'opposed phase', 'F': 'fat'}[m.group(2)]
            sid = m.group(1) + '-' + m.group(2) + c; area = ('head' if m.group(1) == 'head' else 'whole body' if not c else 'station ' + c[2:])
        elif 'MPRAGE' in b: sid, area, kind = 'mprage', 'brain', 'T1 MPRAGE'
        elif 'FASTVIEW' in b: sid, area, kind = 'fastview', 'whole body', 'overview 5 mm'
        elif 'TOPOGRAM' in b: sid, area, kind = 'topogram', 'whole body', 'X-ray localizer'
        elif b.endswith('_ct'):
            r = re.search(r'rec-([a-z0-9]+)_ct', b).group(1); sid, area, kind = 'ct-' + r, 'head to thighs', 'CT ' + r
        else: sid, area, kind = b, '?', mod
        t = [str(x).upper() for x in h.get('ImageType', [])]
        skip = 'localizer' if 'LOCALIZER' in t or 'TOPOGRAM' in b else ''
        for rule, why in cfg.get('leave_out', []) + P.get('leave_out', []):
            if re.search(rule, sid): skip = why; break
        out.append(dict(person=P['person'], scan=sid, area=area, kind=kind, mod=mod, file=f, skip=skip))
    return out


def stack_axis(z, affine):
    return max(range(3), key=lambda i: z[i]) if max(z) > 1.15 * sorted(z)[1] else max(range(3), key=lambda i: abs(affine[2, i]))


def geometry(f):
    import nibabel as nib
    im = nib.load(f); z = [float(v) for v in im.header.get_zooms()[:3]]
    return im, z, stack_axis(z, im.affine)


def placements(P, S):
    """CT -> this scanner: list of (4x4 on RAS mm, low, high) by CT height. MR is in place already."""
    import numpy as np
    if S['mod'] == 'MR': return [(np.eye(4), -1e9, 1e9)]
    stem = S['file'][:-7]
    # two reconstructions of one CT acquisition share its grid, so they share its placement
    for s in [stem] + sorted(x.split('.place')[0] for x in glob.glob(os.path.join(P['folder'], '*LOWDOSE*_ct.place.*'))):
        if os.path.exists(s + '.place.json'): return [(np.array(q['place']), q['low'], q['high']) for q in json.load(open(s + '.place.json'))]
        if os.path.exists(s + '.place.npy'): return [(np.load(s + '.place.npy'), -1e9, 1e9)]
    raise RuntimeError('no placement file for this CT')


def reg_scans(cfg, db):
    for P in cfg['people']:
        for S in series(P, cfg):
            if S['skip']: continue
            _, z, k = geometry(S['file'])
            inplane = [z[i] for i in range(3) if i != k]
            old = db.execute('SELECT box FROM scan WHERE person=? AND scan=?', (S['person'], S['scan'])).fetchone()
            db.execute('INSERT OR REPLACE INTO scan VALUES(?,?,?,?,?,?,?)', (S['person'], S['scan'], S['mod'] + ' ' + S['area'] + ' ' + S['kind'], round(max(inplane), 4), round(z[k], 4), 1 / (z[0] * z[1] * z[2]) ** (1 / 3), old[0] if old else None))
    db.commit()


# ---------- numbers
def numbers(P):
    byname, ref = {}, {}
    if os.path.exists(P.get('outlines_db', '')):
        o = sqlite3.connect('file:%s?mode=ro' % P['outlines_db'], uri=True)
        for aim, name, r, k in o.execute('SELECT aim,name,reference_name,system FROM component WHERE aim>0'): byname[name.lower()] = (aim, r or '', k or '')
    if P.get('names_db') and os.path.exists(P['names_db']):      # the numbers the first two runs already gave (same AIM numbers)
        o = sqlite3.connect('file:%s?mode=ro' % P['names_db'], uri=True)
        for aim, name in o.execute('SELECT aim,name FROM part WHERE person=? AND aim>0', (P['person'],)): byname.setdefault(name.lower(), (aim, '', ''))
    if os.path.exists(P.get('parts_tsv', '')):
        for r in csv.DictReader(open(P['parts_tsv']), delimiter='\t'):
            i = r.get('aim') or r.get('id') or ''     # parts-SEX.tsv (ace reference) has aim; every part in it is a reference part
            if i.isdigit() and not r['name'].endswith('__rest'): ref[r['name'].lower()] = (int(i), r.get('source') or 'reference')
    return byname, ref


def aim_of(name, byname, ref):
    n = name.lower()
    if n in byname: return byname[n]
    m = re.match(r'(.*)_(left|right)$', n)
    tries = [n] + ([m.group(1) + '_muscle_' + m.group(2)[0], m.group(1) + '_' + m.group(2)[0]] if m else [n + '_muscle'])
    for t in tries:
        if t in ref:
            i, src = ref[t]
            return i, t if src == 'reference' else '', ''
    return -(zlib.crc32(n.encode()) % 100000000 + 1), '', ''


def mm_names(cfg):
    out = {}
    for f in glob.glob(os.path.join(cfg['mm_scripts'], 'scripts', 'models', '**', '*wholebody*.json'), recursive=True):
        for e in json.load(open(f))['labels']:
            a = str(e.get('anatomy') or e.get('name') or e['value']).strip().lower().replace(' ', '_').replace('-', '_')
            side = str(e.get('side', '')).lower()
            out[int(e['value'])] = a + ('_' + side if side in ('left', 'right') else '')
    return out


def data_edges(f, e, k):
    """where real picture data is, per slice, in the file's own directions: lo/hi along both picture axes per slice, first and last slice"""
    import numpy as np, nibabel as nib
    src = nib.load(f); D = np.asarray(src.dataobj)
    if D.ndim == 4: D = D[..., 0]
    D = np.transpose(np.abs(D.astype(np.float32)), (e[0], e[1], k))
    hi = float(np.percentile(D[D > 0], 99.5)) if (D > 0).any() else 0.0
    p99 = np.array([np.percentile(D[:, :, i], 99) for i in range(D.shape[2])])
    has = p99 >= 0.5 * float(np.median(p99))                   # a slice with real picture data (the end of a stack fades out at the coil's edge)
    D = D != 0                                                  # real picture data = not the exact-zero padding of the file
    D &= has[None, None, :]
    any0, any1 = D.any(axis=1), D.any(axis=0)                  # (n0,nk) and (n1,nk)
    ks = np.nonzero(has & D.any(axis=(0, 1)))[0]
    lo0 = np.where(any0.any(0), any0.argmax(0), 0); hi0 = np.where(any0.any(0), D.shape[0] - 1 - any0[::-1].argmax(0), -1)
    lo1 = np.where(any1.any(0), any1.argmax(0), 0); hi1 = np.where(any1.any(0), D.shape[1] - 1 - any1[::-1].argmax(0), -1)
    kfirst, klast = (int(ks[0]), int(ks[-1])) if len(ks) else (0, -1)
    return lo0, hi0, lo1, hi1, kfirst, klast, ks


def ingest(cfg, db, P, S, tool, mask, seconds, label_names):
    import numpy as np, nibabel as nib
    from scipy import ndimage as ndi
    from skimage.measure import find_contours
    im = nib.load(mask); L = np.asarray(im.dataobj).astype(np.int32)
    if L.ndim == 4: L = L[..., 0]
    A = im.affine; _, _, k = geometry(mask); e = [i for i in range(3) if i != k]
    L = np.transpose(L, (e[0], e[1], k)); B = A[:3, [e[0], e[1], k]]; O = A[:3, 3]
    move = placements(P, S); byname, ref = numbers(P)
    # the scan's own box: where real picture data is (not the frame; padding of zeros is outside), per slice, in the file's own directions
    lo0, hi0, lo1, hi1, kfirst, klast, ks = data_edges(S['file'], e, k)
    mid = [0.0, 0.0, 0.0]; mid[e[0]] = L.shape[0] / 2; mid[e[1]] = L.shape[1] / 2
    PT, OL, comps = [], [], {}
    def lps(v):
        w = v @ B.T + O; w = w @ M0[:3, :3].T + M0[:3, 3]; w[:, :2] *= -1; return w
    M0 = move[0][0]
    if len(ks):      # the box: 8 corners in body space (a tilted scan has a tilted box)
        c0, c1 = [(lo0[ks].min() - .5), (hi0[ks].max() + .5)], [(lo1[ks].min() - .5), (hi1[ks].max() + .5)]
        cs = np.array([[a, b, d] for a in c0 for b in c1 for d in (kfirst - .5, klast + .5)])
        box = json.dumps(np.round(lps(cs), 1).tolist())
        with db: db.execute('UPDATE scan SET box=? WHERE person=? AND scan=?', (box, S['person'], S['scan']))
    for lab, box in enumerate(ndi.find_objects(L), 1):
        if box is None: continue
        name = label_names.get(lab, '%s_label_%d' % (tool, lab)); aim, refs, kind = aim_of(name, byname, ref)
        sub = L[box] == lab; cut = {}
        comps[aim] = (name, refs, kind, float(sub.sum() * abs(np.linalg.det(A[:3, :3])) / 1000))
        for q in range(sub.shape[2]):
            sl = sub[:, :, q]
            if not sl.any(): continue
            n = box[2].start + q
            if klast >= kfirst and n in (kfirst, klast):         # the part is cut here: its opening is boundary, its rim stays surface
                ii, jj = np.nonzero(sl[::3, ::3]); cv = np.column_stack([ii * 3 + box[0].start, jj * 3 + box[1].start, np.full(len(ii), n)]).astype(float)
                if len(cv):
                    mid[k] = n; zc = float((A @ np.array(mid + [1.0]))[2]); Mc = next((m for m, lo, hi in move if lo <= zc < hi), move[-1][0])
                    wc = cv @ B.T + O; wc = wc @ Mc[:3, :3].T + Mc[:3, 3]; wc[:, :2] *= -1
                    sd = 'slice-' if n == kfirst else 'slice+'
                    PT.extend((S['person'], aim, S['scan'], n + 1, a, b, d, tool, 'boundary', sd) for a, b, d in np.round(wc, 2).tolist())
            mid[k] = n; z = float((A @ np.array(mid + [1.0]))[2])
            M = next((m for m, lo, hi in move if lo <= z < hi), move[-1][0])
            for r, c in enumerate(find_contours(np.pad(sl, 1).astype(np.float32), 0.5)):
                c = c[:-1] if len(c) > 1 and np.allclose(c[0], c[-1]) else c
                v = np.column_stack([c[:, 0] - 1 + box[0].start, c[:, 1] - 1 + box[1].start, np.full(len(c), n)])
                w = v @ B.T + O
                w = w @ M[:3, :3].T + M[:3, 3]
                w[:, :2] *= -1
                kind = np.array(['surface'] * len(c), dtype=object); side = np.array([''] * len(c), dtype=object)
                if klast >= kfirst and kfirst <= n <= klast:    # within one pixel of where picture data stops, on this slice
                    for nm, hit in (('x-', v[:, 0] <= lo0[n] + 1), ('x+', v[:, 0] >= hi0[n] - 1), ('y-', v[:, 1] <= lo1[n] + 1), ('y+', v[:, 1] >= hi1[n] - 1)):
                        kind[hit] = 'boundary'; side[hit & (side == '')] = nm
                    if n == kfirst: kind[:] = 'boundary'; side[side == ''] = 'slice-'
                    if n == klast: kind[:] = 'boundary'; side[side == ''] = 'slice+'
                area = float((c[:, 0] * np.roll(c[:, 1], -1) - np.roll(c[:, 0], -1) * c[:, 1]).sum())
                OL.append((S['person'], S['scan'], n + 1, aim, tool, r, int(area < 0), len(c)))
                PT.extend((S['person'], aim, S['scan'], n + 1, a, b, d, tool, kd, sd) for (a, b, d), kd, sd in zip(np.round(w, 2).tolist(), kind.tolist(), side.tolist()))
    key = (S['person'], S['scan'], tool)
    with db:
        db.execute('DELETE FROM point WHERE person=? AND scan=? AND tool=?', key)
        db.execute('DELETE FROM outline WHERE person=? AND scan=? AND tool=?', key)
        db.executemany('INSERT INTO point VALUES(?,?,?,?,?,?,?,?,?,?)', PT)
        db.executemany('INSERT INTO outline VALUES(?,?,?,?,?,?,?,?)', OL)
        db.execute('DELETE FROM volume WHERE person=? AND scan=? AND tool=?', key)
        count = {}
        for r in PT:
            if r[8] == 'surface': count[r[1]] = count.get(r[1], 0) + 1
        for aim, (name, refs, kind, ml) in comps.items():
            db.execute('INSERT OR IGNORE INTO component(person,aim,name,refs,links) VALUES(?,?,?,?,NULL)', (S['person'], aim, name, refs))
            db.execute('INSERT OR IGNORE INTO part VALUES(?,?,?,?,?,0,0,NULL)', (S['person'], aim, name, kind, refs))
            db.execute('INSERT OR REPLACE INTO volume VALUES(?,?,?,?,?,?)', (S['person'], aim, S['scan'], tool, ml, count.get(aim, 0)))
        db.execute('INSERT OR REPLACE INTO trace VALUES(?,?,?,?,?,?,?,?)', key + (len(comps), len(PT), seconds, '', time.strftime('%Y-%m-%d %H:%M:%S')))
        for aim in comps:
            n, s = db.execute('SELECT count(*), count(DISTINCT scan) FROM point WHERE person=? AND aim=? AND kind IS NOT "boundary"', (S['person'], aim)).fetchone()
            db.execute('INSERT OR REPLACE INTO component_state VALUES(?,?,?,?,?)', (S['person'], aim, s, n, 'outlines'))
            # volume of a part: from the sharpest scan that shows it, then the one with most points
            best = db.execute('SELECT v.scan,v.ml FROM volume v JOIN scan s ON s.person=v.person AND s.scan=v.scan WHERE v.person=? AND v.aim=? ORDER BY s.sharpness DESC, v.points DESC LIMIT 1', (S['person'], aim)).fetchone()
            db.execute('UPDATE part SET volume_ml=?, n_points=?, scan=? WHERE person=? AND aim=?', (best[1], n, best[0], S['person'], aim))
    return len(comps), len(PT)


def note(db, S, tool, seconds, error):
    with db: db.execute('INSERT OR REPLACE INTO trace VALUES(?,?,?,0,0,?,?,?)', (S['person'], S['scan'], tool, round(seconds, 1), error, time.strftime('%Y-%m-%d %H:%M:%S')))


# ---------- tracing
def mask_path(cfg, S, tool):
    return os.path.join(cfg['work'], 'masks', S['person'], S['scan'], tool + '.nii.gz')


def tool_env(cfg):
    """environment of a tool process: the package folder on its path (the tool python may be another one), the config's extras"""
    src = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return dict(os.environ, **cfg.get('env', {}), PYTHONPATH=src + os.pathsep + os.environ.get('PYTHONPATH', ''))


def trace_ts(cfg, S, out):
    """TotalSegmentator in the python that has it (cfg python.ts): its own process, ONE job in tsf_worker, wired as the one run's _cmd_ts (run.py):
    the same job list (id, task, in, out), the same result file; the worker lists a job in the result file only when its mask is complete.
    --gpu only when a card was measured (the one run always has one; without it the worker takes the package's own processor route)."""
    from .. import hw
    jf, rf = out + '.job.json', out + '.res.json'
    for f in (out, rf):
        if os.path.exists(f): os.remove(f)
    json.dump([{'id': S['person'] + '/' + S['scan'], 'task': 'total_mr' if S['mod'] == 'MR' else 'total', 'in': S['file'], 'out': out}], open(jf, 'w'))
    cmd = [cfg['python']['ts'], '-m', 'ace.pipeline.trace.tsf_worker', jf, rf] + (['--gpu'] if hw.measured()['gpu_kind'] != 'none' else [])
    r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=cfg.get('timeout', 420), env=tool_env(cfg))
    why = ''
    try: why = '; '.join(x['error'] for x in json.load(open(rf)) if x.get('error'))      # the worker's own reason, as the one run reads it (_error_of)
    except Exception: pass
    if not os.path.exists(out): raise RuntimeError('totalsegmentator rc %d: %s' % (r.returncode, (why or r.stderr or r.stdout)[-400:].replace('\n', ' ')))


def trace_tss(cfg, S, out):
    from .. import hw
    d = out + '.d'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d + '/in')
    shutil.copy(S['file'], d + '/in/scan_0000.nii.gz')
    # wired as the one run's _cmd_tss (run.py): folder in, folder out, --gpu when a card was measured, --keep-models, the step timings file
    r = subprocess.run([cfg['python']['tss'], '-m', 'ace.pipeline.trace.tss_worker', d + '/in', d + '/out'] + (['--gpu'] if hw.measured()['gpu_kind'] != 'none' else []) + ['--keep-models', '--steps', d + '/steps.tsv'],
                       capture_output=True, text=True, env=tool_env(cfg))
    got = glob.glob(d + '/out/step2_output/*.nii.gz')
    if not got:
        if r.returncode == 0 and 'EMPTY ANSWER' in r.stdout: shutil.rmtree(d); return False      # no vertebra on the series: an answer, not a failure (the one run: "empty answer")
        raise RuntimeError('totalspineseg rc %d: %s' % (r.returncode, (r.stderr or r.stdout)[-400:].replace('\n', ' ')))
    os.replace(got[0], out); shutil.rmtree(d)


def trace_mm(cfg, S, out):
    d = out + '.d'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    r = subprocess.run([cfg['python']['mm'], '-m', 'scripts.mm_segment', '-i', S['file'], '-o', d, '-r', 'wholebody', '-s', '50'], capture_output=True, text=True,
                       env=dict(tool_env(cfg), PYTHONPATH=cfg['mm_scripts']))
    got = glob.glob(d + '/*dseg.nii*')
    if not got: raise RuntimeError('musclemap rc %d: %s' % (r.returncode, (r.stderr or r.stdout)[-400:].replace('\n', ' ')))
    os.replace(got[0], out); shutil.rmtree(d)


def wanted(db, S, tool):
    """which tool fits which series. None = not known yet (waits for TotalSegmentator)"""
    if S['skip']: return False
    if tool == 'ts': return True
    if S['mod'] != 'MR': return False
    if tool == 'mm': return S['scan'].startswith(('body-', 'fastview'))
    # the spine tool only where TotalSegmentator saw vertebrae
    if not db.execute("SELECT 1 FROM trace WHERE person=? AND scan=? AND tool='ts'", (S['person'], S['scan'])).fetchone(): return None
    return bool(db.execute("SELECT 1 FROM point p JOIN component c ON c.person=p.person AND c.aim=p.aim WHERE p.person=? AND p.scan=? AND p.tool='ts' AND (c.name LIKE 'vertebrae%' OR c.name='sacrum') LIMIT 1", (S['person'], S['scan'])).fetchone())


def names_for(cfg, S, tool):
    if tool == 'tss': return TSS
    if tool == 'mm': return mm_names(cfg)
    cm = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'class_map_ts.json')))      # label names, written once with the TotalSegmentator python
    return {int(k): v for k, v in cm['total_mr' if S['mod'] == 'MR' else 'total'].items()}


def work(cfg, tool, again=False):
    os.environ.update(cfg['env'])
    db = connect(cfg); reg_scans(cfg, db)
    todo = [(P, S) for P in cfg['people'] for S in series(P, cfg)]
    order = {'body': 0, 'head': 1, 'mpra': 2, 'ct-b': 3, 'fast': 4, 'ct-a': 5}
    who = [P['person'] for P in cfg['people']]
    todo.sort(key=lambda t: (who.index(t[1]['person']), '-c' in t[1]['scan'], order.get(t[1]['scan'][:4], 9)))
    bad = 0; waited = time.time()
    queue = list(enumerate(todo, 1))
    while queue:
        i, (P, S) = queue.pop(0)
        w = wanted(db, S, tool)
        if w is None:
            if time.time() - waited > 1800: print('STOPPED waiting for TotalSegmentator:', 1 + len(queue), 'series not looked at', flush=True); bad += 1; break
            queue.append((i, (P, S))); time.sleep(3); continue
        waited = time.time()
        if not w: continue
        out = mask_path(cfg, S, tool); os.makedirs(os.path.dirname(out), exist_ok=True)
        row = db.execute('SELECT error FROM trace WHERE person=? AND scan=? AND tool=?', (S['person'], S['scan'], tool)).fetchone()
        if row and not row[0] and not again: continue
        t = time.time()
        try:
            if not os.path.exists(out):
                if again: continue
                got = {'ts': trace_ts, 'tss': trace_tss, 'mm': trace_mm}[tool](cfg, S, out)
                if got is False: note(db, S, tool, time.time() - t, ''); continue
            secs = round(time.time() - t, 1)
            n, p = ingest(cfg, db, P, S, tool, out, secs, names_for(cfg, S, tool))
            with open(cfg['progress'], 'a') as f: f.write('- %s %s %s %s: %d parts, %d points, %.0f s\n' % (time.strftime('%H:%M'), S['person'], S['scan'], tool, n, p, secs))
            print('%s %d/%d %s %s %s: %d parts, %d points, %.0f s' % (time.strftime('%H:%M:%S'), i, len(todo), tool, S['person'], S['scan'], n, p, secs), flush=True)
        except Exception as ex:
            import traceback; traceback.print_exc()
            bad += 1; msg = '%s: %s' % (type(ex).__name__, str(ex)[:500])
            print('FAILED', tool, S['person'], S['scan'], msg, flush=True)
            note(db, S, tool, time.time() - t, msg)
            with open(cfg['progress'], 'a') as f: f.write('- %s %s %s %s: FAILED %s\n' % (time.strftime('%H:%M'), S['person'], S['scan'], tool, msg[:200]))
    print('DONE', tool, 'failed', bad, flush=True)


# ---------- report
def offsets(cfg, db, out):
    import numpy as np
    from scipy.spatial import cKDTree
    rows = []; rng = np.random.default_rng(0)
    for P in cfg['people']:
        p = P['person']; ref = P.get('ref_scan', cfg.get('ref_scan', 'body-IN'))
        get = lambda s, a, t: np.array(db.execute('SELECT x,y,z FROM point WHERE person=? AND aim=? AND scan=? AND tool=? AND kind IS NOT "boundary"', (p, a, s, t)).fetchall(), float)
        base = set(db.execute('SELECT DISTINCT aim,tool FROM outline WHERE person=? AND scan=?', (p, ref)).fetchall())
        for (s,) in db.execute('SELECT scan FROM scan WHERE person=? AND scan!=? ORDER BY scan', (p, ref)).fetchall():
            meds = []
            for a, t in sorted(base & set(db.execute('SELECT DISTINCT aim,tool FROM outline WHERE person=? AND scan=?', (p, s)).fetchall())):
                X, Y = get(ref, a, t), get(s, a, t)
                if X.ndim < 2 or Y.ndim < 2 or not len(X) or not len(Y): continue      # a part with no points in one of the two series: nothing to compare (was IndexError)
                lo = max(X[:, 2].min(), Y[:, 2].min()) + 6; hi = min(X[:, 2].max(), Y[:, 2].max()) - 6
                if hi <= lo: continue
                d = []
                for U, V in ((X, Y), (Y, X)):
                    q = U[(U[:, 2] >= lo) & (U[:, 2] <= hi)]
                    if len(q) < 30: break
                    if len(q) > 3000: q = q[rng.choice(len(q), 3000, replace=False)]
                    d.append(cKDTree(V).query(q)[0])
                if len(d) == 2: meds.append(float(np.median(np.concatenate(d))))
            if meds: rows.append((p, s, ref, len(meds), round(float(np.median(meds)), 2), round(float(np.percentile(meds, 90)), 2), round(max(meds), 2)))
    tsv(out, ['person', 'scan', 'against', 'parts_seen_by_both', 'offset_median_mm', 'part_p90_mm', 'worst_part_mm'], rows)


def tsv(path, head, rows):
    with open(path, 'w') as f:
        for r in [head] + rows: f.write('\t'.join(str(v) for v in r) + '\n')


def report(cfg, out):
    db = connect(cfg); reg_scans(cfg, db); rows = []; open_ = 0
    for P in cfg['people']:
        for S in series(P, cfg):
            r_ = db.execute('SELECT pixel_mm,spacing_mm FROM scan WHERE person=? AND scan=?', (S['person'], S['scan'])).fetchone(); px, sp = r_ if r_ else ('', '')
            T = {t: (n, pts, e) for t, n, pts, e in db.execute('SELECT tool,parts,points,error FROM trace WHERE person=? AND scan=?', (S['person'], S['scan']))}
            secs = db.execute('SELECT round(sum(seconds),1) FROM trace WHERE person=? AND scan=?', (S['person'], S['scan'])).fetchone()[0]
            pts = sum(v[1] for v in T.values()); used = ','.join('%s:%d' % (t, v[0]) for t, v in sorted(T.items()) if not v[2])
            errs = '; '.join('%s failed: %s' % (t, v[2][:120]) for t, v in T.items() if v[2])
            missing = [t for t in cfg.get('tools', ('ts', 'tss', 'mm')) if wanted(db, S, t) is not False and t not in T]
            if S['skip']: yes, why = 'no', S['skip']
            elif pts: yes, why = 'yes', errs
            elif not errs and not missing: yes, why = 'no', 'tool found nothing (%s)' % used
            else: yes, why = 'no', errs
            if not S['skip'] and (errs or missing):
                open_ += 1; why = 'OPEN: ' + '; '.join(x for x in (errs, 'not run: ' + ','.join(missing) if missing else '') if x)
            rows.append((S['person'], S['scan'], S['area'], S['kind'], px, sp, yes, why, pts, used, secs, os.path.basename(S['file'])))
    os.makedirs(out, exist_ok=True)
    tsv(out + '/SERIES.tsv', ['person', 'series', 'area', 'kind', 'pixel_mm', 'spacing_mm', 'traced', 'why_not', 'points', 'tools:parts', 'seconds', 'file'], rows)
    tsv(out + '/TIMES.tsv', ['person', 'series', 'tool', 'parts', 'points', 'tracing_seconds', 'finished'], db.execute('SELECT person,scan,tool,parts,points,seconds,made FROM trace ORDER BY made').fetchall())
    open(out + '/GATE-1.txt', 'w').write(('PASS' if not open_ else 'NOT PASSED') + ': %d series, %d open. %s\n' % (len(rows), open_, time.strftime('%Y-%m-%d %H:%M')))
    offsets(cfg, db, out + '/OFFSETS.tsv')
    print(len(rows), 'series,', open_, 'open')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 3 or a[0] not in ('work', 'report', 'ingest'): print(__doc__); sys.exit(2)
    cfg = json.load(open(a[1]))
    if a[0] == 'report': report(cfg, a[2])
    else:
        for t in a[2].split(','): work(cfg, t, a[0] == 'ingest')      # ts,tss = one after the other, each series saved
