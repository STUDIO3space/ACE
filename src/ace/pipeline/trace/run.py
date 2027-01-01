# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. Programs and data by others keep their own names and licenses.
"""one-run: all MRI scans of a person in, the body out, ONE command.
use:  python -m ace.pipeline.trace.run OUTDIR PERSON=SCANFOLDER=REFERENCE_PKL=OUTLINES_DB=PARTS_TSV [PERSON=...]
(OUTLINES_DB and PARTS_TSV only give the person's page numbers, the AIM numbers: no points and no masks are taken from them.)
Steps (each writes RUN.tsv and the event table):
 1 take in   file data first: every MRI series, area, place (box), level L0/L1/L2 from its own file (coverage, voxel)
 2 trace     one tool on the card at a time, model loaded once per tool for all series, overview first; the processor beside it
             takes each finished mask into points while the next series is on the card
 3 points    person database: AIM number, scan, slice, kind (surface/boundary), side
 4 markers   PLUG: not in yet (the markers / stick figure step); the one overall fit goes on
 5 size/cuts component size and place from the points, cuts and their place on the reference part
 6 body      build level 1 (overview: move/turn/scale/stretch), 2 (per component), 3 (finest, sharpest scan); each saved, never worse than the one before
 7 files     body-L1/L2/L3.pkl, placed.pkl, sheet, distances
Where the tools are (their pythons, the MuscleMap source) comes from settings.py; the card and the number of workers are measured by hw.py.
A tool that does not answer for 3 minutes (ACE_TOOL_TIMEOUT) is ended, noted, the run goes on."""
import sys, os, re, json, time, glob, subprocess, threading, sqlite3, pickle, shutil, csv, signal
import numpy as np
from . import s2p
from .. import hw, settings

PY_TS = settings.tool_python('ts')
PY_TSS = settings.tool_python('tss')
PY_MM = settings.tool_python('mm')
HANG = settings.tool_timeout()          # seconds a tool may stay silent
T_RUN = time.time()
LOCK = threading.Lock()
RUNTSV = None
GPU_TURN = threading.Lock()      # ACE_GPU_TURNS (default on; 0 = off): the two card tools (MuscleMap, TotalSpineSeg) take turns; off by default until measured (Dec 31: two at once = card 100 percent busy, 15.7 of 16.4 GB full, 75 W)


class gpu_turn:
    def __enter__(self):
        self.on = os.environ.get('ACE_GPU_TURNS', '1') != '0'
        if self.on: GPU_TURN.acquire()
    def __exit__(self, *a):
        if self.on: GPU_TURN.release()


INGEST = threading.Lock()      # one ingest at a time into the database; the two feeders trace at the same time


def now(): return time.strftime('%Y-%m-%d %H:%M:%S')


def tsv_row(person, step, series, level, t0, what):
    with LOCK, open(RUNTSV, 'a', encoding='utf-8') as f:
        f.write('\t'.join(str(x) for x in (person, step, series, level, time.strftime('%H:%M:%S', time.localtime(t0)), round(time.time() - t0, 1), what)) + '\n')
    print('%s %s %s %s L%s %.0fs %s' % (time.strftime('%H:%M:%S'), person, step, series, level, time.time() - t0, what), flush=True)


class Events:
    """event table of the run: the points database's table event + events.py (the first load screen)"""
    def __init__(self, out, dbpath, person):
        from . import events
        self.db, self.person = sqlite3.connect(dbpath, timeout=600, check_same_thread=False), person      # its own connection: steps run in other threads
        self.run = events.Run(os.path.join(out, 'events', person), person=person, run='one-run')

    def say(self, step, what, ref='', level=0):
        with LOCK:
            try:
                with self.db: self.db.execute('INSERT INTO event(time,person,step,ref,what) VALUES(?,?,?,?,?)', (now(), self.person, step, ref, what))
                self.run.say(step, what, level=level); self.run.commit()
            except Exception as ex: print('event not written:', ex, flush=True)


# ---------------- 1 take in
def classify(S_list):
    """S_list: dicts with cover (mm, longest) and vox (mm, coarsest). returns {scan: level}. From the file only."""
    big = max(s['cover'] for s in S_list)
    out = {}
    for s in S_list:
        if s['vox'] >= 4.0: out[s['scan']] = 0                     # coarse registration picture
        elif s['cover'] >= 0.5 * big: out[s['scan']] = 1           # covers the body at body-scan fineness
        else: out[s['scan']] = 2                                   # fine, looks at a small area
    return out


def take_in(cfg, db, ev):
    """file data first. returns the MRI series (overview first) and the ones left out with their reasons"""
    todo, left = [], []
    for P in cfg['people']:
        t0 = time.time(); keep = []
        for S in s2p.series(P, cfg):
            if S['skip'] or S['mod'] != 'MR': left.append((S, S['skip'] or 'not MRI (CT is left out)')); continue
            im, z, k = s2p.geometry(S['file']); sh = im.shape[:3]
            S['cover'] = max(float(sh[i] * z[i]) for i in range(3)); S['vox'] = max(float(z[i]) for i in range(3))
            S['voxel_mm'] = [round(float(v), 2) for v in z]; S['shape'] = list(sh)
            keep.append(S)
        lv = classify(keep)
        for S in keep:
            S['level'] = lv[S['scan']]
            tsv_row(P['person'], 'take in', S['scan'], S['level'], t0, '%s | %s | voxel %s mm | covers %.0f mm | %s' % (S['area'], S['kind'], S['voxel_mm'], S['cover'], os.path.basename(S['file'])))
        keep.sort(key=lambda s: (s['level'], -s['cover']))
        todo += keep
        ev[P['person']].say('take in', '%d MRI series, levels %s' % (len(keep), {s['scan']: s['level'] for s in keep}), level=0)
    s2p.reg_scans(cfg, db)
    return todo, left


# ---------------- 2 trace: supervised tool processes
def kill_tree(p):
    """end the tool and everything it started: psutil when present, else the process group (POSIX) or the process itself"""
    try:
        import psutil
        for c in psutil.Process(p.pid).children(recursive=True):
            try: c.kill()
            except Exception: pass
        p.kill(); return
    except Exception: pass
    try:
        if os.name == 'posix': os.killpg(os.getpgid(p.pid), signal.SIGKILL)
        else: p.kill()
    except Exception: pass


def supervise(cmd, progress, on_new, hang=HANG, env=None, log=None):
    """run cmd; progress() returns a value that changes when the tool made something; on_new() is called each poll (the processor ingests meanwhile).
    No change for `hang` seconds = the tool is ended. returns (ok, why)"""
    p = subprocess.Popen(cmd, stdout=open(log, 'w') if log else subprocess.DEVNULL, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, start_new_session=(os.name == 'posix'))
    last, mark = progress(), time.time()
    while p.poll() is None:
        time.sleep(2)
        try: on_new()
        except Exception as ex: print('ingest error', repr(ex)[:300], flush=True)
        cur = progress()
        if cur != last: last, mark = cur, time.time()
        elif time.time() - mark > hang:
            kill_tree(p); return False, 'silent for %d s, ended' % hang
    try: on_new()
    except Exception as ex: print('ingest error', repr(ex)[:300], flush=True)
    return p.returncode == 0, 'rc %s' % p.returncode


OWN_SCAN_MM = 20.0


def own_scan_check(db, person, scan, tool='tss'):
    """the spine tool against the main tool in the SAME scan: a spine drawn somewhere else in the picture (its edge, folded-in noise) is not a spine. Middle distance over OWN_SCAN_MM = the result is refused, its points leave the database; the reason is kept"""
    import numpy as np
    from scipy.spatial import cKDTree
    q = "SELECT p.x,p.y,p.z FROM point p JOIN part c ON c.person=p.person AND c.aim=p.aim WHERE p.person=? AND p.scan=? AND p.tool=? AND (c.name LIKE 'vertebra%' OR c.name LIKE '%disc%' OR c.name='sacrum' OR c.name='spinal_cord')"
    a, b = np.array(db.execute(q, (person, scan, tool)).fetchall()), np.array(db.execute(q, (person, scan, 'ts')).fetchall())
    if not len(a) or not len(b): return None
    d = float(np.median(cKDTree(b).query(a[:: max(1, len(a) // 4000)])[0]))
    if d <= OWN_SCAN_MM: return d, False
    drop_result(db, person, scan, tool)
    return d, True


def drop_result(db, person, scan, tool):
    with db:
        aims = [r[0] for r in db.execute('SELECT DISTINCT aim FROM point WHERE person=? AND scan=? AND tool=?', (person, scan, tool))]
        for tb in ('point', 'outline', 'volume'): db.execute('DELETE FROM %s WHERE person=? AND scan=? AND tool=?' % tb, (person, scan, tool))
        db.execute('DELETE FROM cut WHERE person=? AND scan=? AND tool=?', (person, scan, tool))
        for i in aims:
            n, s = db.execute('SELECT count(*), count(DISTINCT scan) FROM point WHERE person=? AND aim=? AND kind IS NOT "boundary"', (person, i)).fetchone()
            db.execute('UPDATE part SET n_points=? WHERE person=? AND aim=?', (n, person, i)); db.execute('UPDATE component_state SET scans_in=?, points=? WHERE person=? AND aim=?', (s, n, person, i))
            if not n:
                for tb in ('part', 'component', 'component_state'): db.execute('DELETE FROM %s WHERE person=? AND aim=?' % tb, (person, i))


LEVEL_MM = 10.0      # half a level


def level_vote(db, person, tool='tss'):
    """the scans of one person name the same part at the same place. The largest set of scans that agree (three quarters of their shared named parts within LEVEL_MM) stands; a scan outside it is off (a vertebra skipped or counted twice). Reads only. Returns [(scan, mm, off)]"""
    import numpy as np
    m = {}; like = 'vertebrae_%' if tool == 'tss' else '%'
    for s, n, x, y, z in db.execute("SELECT p.scan,c.name,avg(p.x),avg(p.y),avg(p.z) FROM point p JOIN part c ON c.person=p.person AND c.aim=p.aim WHERE p.person=? AND p.tool=? AND c.name LIKE ? GROUP BY p.scan,c.name", (person, tool, like)): m.setdefault(s, {})[n] = np.array([x, y, z])
    def off(a, b):
        k = [n for n in m[a] if n in m[b]]
        return float(np.percentile([np.linalg.norm(m[a][n] - m[b][n]) for n in k], 75)) if k else 0.0
    ss = sorted(m, key=lambda s: -len(m[s]))
    group = max(([s] + [r for r in ss if r != s and off(s, r) <= LEVEL_MM] for s in ss), key=lambda g: (len(g), len(m[g[0]])), default=[])
    return [(s, round(off(s, group[0]), 1), s not in group) for s in ss]


ENOUGH = 2; BIN = 20.0; GAIN = 4      # each 20 mm of the body in two scans; a scan that adds less than 80 mm is not needed


def pick_enough(db, person, series, tool):
    """which scans the slow tools need, the same rule for anyone: every stretch of the body (of the spine, for the spine tool) that the main tool saw is wanted in ENOUGH scans; the scan that adds most goes first, until nothing is missing. Returns (chosen, spare), best first"""
    like = "AND (c.name LIKE 'vertebra%' OR c.name='sacrum')" if tool == 'tss' else ''
    see = {S['scan']: {r[0] for r in db.execute("SELECT CAST(p.z/%f AS INT) b FROM point p JOIN component c ON c.person=p.person AND c.aim=p.aim WHERE p.person=? AND p.scan=? AND p.tool='ts' %s GROUP BY b" % (BIN, like), (person, S['scan']))} for S in series}
    left = sorted(series, key=lambda S: (-len(see[S['scan']]), S['level'], -S['cover'])); have = {}; chosen = []
    while left:
        g = [sum(1 for b in see[S['scan']] if have.get(b, 0) < ENOUGH) for S in left]; k = max(range(len(left)), key=lambda i: g[i])
        if g[k] < GAIN: break
        S = left.pop(k); chosen.append(S)
        for b in see[S['scan']]: have[b] = have.get(b, 0) + 1
    return chosen, left


class Tracer:
    def __init__(self, cfg, db, ev, person_of):
        self.cfg, self.db, self.ev, self.P = cfg, db, ev, person_of
        self.done = set(); self.notes = []; self.fresh = []; self.after = None

    def run_enough(self, tool, series):
        """the two best scans of each stretch; when they do not name the same parts at the same places, or gave nothing, the next best one, until enough agree. The odd one out is dropped"""
        import sqlite3
        look = lambda: sqlite3.connect('file:%s?mode=ro' % self.cfg['db'].replace(chr(92), '/'), uri=True, timeout=60)
        go = []; spare = {}; people = sorted({S['person'] for S in series})
        for p in people:
            c = look(); t0 = time.time(); ch, spare[p] = pick_enough(c, p, [S for S in series if S['person'] == p], tool); c.close(); go += ch
            tsv_row(p, 'enough scans', '-', '-', t0, '%s traces %s; spare %s' % (tool, [S['scan'] for S in ch], [S['scan'] for S in spare[p]]))
        while go:
            self.run_tool(tool, go); go = []
            for p in people:
                c = look(); vt = level_vote(c, p, tool); c.close()
                if spare[p] and (len(vt) < ENOUGH or sum(1 for v in vt if not v[2]) < ENOUGH):
                    S = spare[p].pop(0); go.append(S); tsv_row(p, 'enough scans', S['scan'], S['level'], time.time(), '%s: the first ones do not agree or gave nothing (%s), this one decides' % (tool, vt))
        for p in people:
            c = look(); vt = level_vote(c, p, tool); c.close()
            for s, d, bad in vt:
                if bad:
                    with INGEST: drop_result(self.db, p, s, tool)
                    self.notes.append((p, s, tool, 'refused: it names the parts %.0f mm from where the other scans agree (a bone skipped or counted twice)' % d))
            tsv_row(p, 'vote', '-', '-', time.time(), '%s: %s' % (tool, vt))

    def ingest_one(self, S, tool, mask, secs):
        t0 = time.time(); P = self.P[S['person']]
        with INGEST: n, p = s2p.ingest(self.cfg, self.db, P, S, tool, mask, secs, s2p.names_for(self.cfg, S, tool))
        if tool == 'tss':
            with INGEST: ck = own_scan_check(self.db, S['person'], S['scan'])
            if ck and ck[1]: self.notes.append((S['person'], S['scan'], tool, 'refused: its spine lies %.0f mm (middle) from the spine the main tool sees in the same scan' % ck[0])); n = p = 0
        self.done.add((S['person'], S['scan'], tool))
        tsv_row(S['person'], 'points', S['scan'], S['level'], t0, '%s: %d parts, %d points into the database' % (tool, n, p))
        self.ev[S['person']].say('outline set', '%s: %d parts, %d points' % (tool, n, p), ref=S['scan'], level=S['level'])
        self.fresh.append((S, tool))
        if self.after: self.after(S, tool)
        if tool != 'ts' and getattr(self, 'after_more', None): self.after_more(S, tool)

    def run_tool(self, tool, series):
        """one tool, all its series, on the card alone. masks go into points as they are finished"""
        cfg = self.cfg; wk = os.path.join(cfg['work'], 'jobs-' + tool); os.makedirs(wk, exist_ok=True)
        t_tool = time.time()
        with INGEST: pending = {(S['person'], S['scan']): S for S in series
                   if not self.db.execute("SELECT 1 FROM trace WHERE person=? AND scan=? AND tool=? AND error=''", (S['person'], S['scan'], tool)).fetchone()}      # resume: what is already in stays in
        for S in series:
            if (S['person'], S['scan']) not in pending: self.done.add((S['person'], S['scan'], tool))
        if tool == 'mm': self._run_mm(sorted(pending.values(), key=lambda s: (s['level'], s['person'])), pending)
        attempt = 0
        while pending and attempt < 6 and tool != 'mm':
            attempt += 1; order = sorted(pending.values(), key=lambda s: (s['level'], s['person'], -s['cover'])); t_start = time.time()
            cmd, outs, prog = self._cmd_ts(order, wk) if tool == 'ts' else self._cmd_tss(order, wk)

            def poll():
                for k, S in list(pending.items()):
                    o = outs[k]
                    if os.path.exists(o) and self._finished(tool, S, o):
                        mk = s2p.mask_path(cfg, S, tool); os.makedirs(os.path.dirname(mk), exist_ok=True)
                        shutil.move(o, mk); pending.pop(k)
                        try: self.ingest_one(S, tool, mk, time.time() - t_start)
                        except Exception as ex:
                            s2p.note(self.db, S, tool, 0, 'ingest: ' + repr(ex)[:300]); self.notes.append((S['person'], S['scan'], tool, 'ingest failed ' + repr(ex)[:200]))
            self.over = False
            with gpu_turn(): ok, why = supervise(cmd, prog, poll, hang=600 if tool == 'tss' else HANG, env=s2p.tool_env(cfg), log=os.path.join(wk, 'worker-%d.log' % attempt))
            self.over = ok       # the spine tool writes its result in steps into the same file: it is taken only when the tool has ended well
            poll()
            if not pending: break
            if tool == 'tss' and ok:       # an empty answer (no vertebra on a series) is an answer, not an open series
                for k, S in list(pending.items()):
                    s2p.note(self.db, S, tool, 0, ''); pending.pop(k); self.notes.append((S['person'], S['scan'], tool, 'no vertebra found (empty answer)'))
                break
            if not ok:      # hung or died: the series it was on is named, the rest go on in a new process
                k = next(k for k in [(s['person'], s['scan']) for s in order] if k in pending); S = pending.pop(k)
                msg = '%s: %s while on %s %s' % (tool, why, S['person'], S['scan'])
                self.notes.append((S['person'], S['scan'], tool, msg)); s2p.note(self.db, S, tool, HANG, msg); self.ev[S['person']].say('missing', msg, ref=S['scan'])
            else:           # ended well, made nothing for these: its own result file says why
                for k, S in list(pending.items()):
                    err = self._error_of(S) or 'tool ended without a result'
                    s2p.note(self.db, S, tool, 0, err[:300]); self.notes.append((S['person'], S['scan'], tool, err[:200])); pending.pop(k)
        tsv_row('both', 'trace tool', tool, '-', t_tool, '%s: %d series into points, %d named with a reason' % (tool, sum(1 for d in self.done if d[2] == tool), len([n for n in self.notes if n[2] == tool])))

    # --- TotalSegmentator: one process, model kept, a job list
    def _cmd_ts(self, order, wk):
        jobs = []; outs = {}
        for S in order:
            o = os.path.join(wk, '%s__%s.nii.gz' % (S['person'], S['scan'])); outs[(S['person'], S['scan'])] = o
            if os.path.exists(o): os.remove(o)
            jobs.append({'id': S['person'] + '/' + S['scan'], 'task': 'total_mr', 'in': S['file'], 'out': o})
        jf, rf = os.path.join(wk, 'jobs.json'), os.path.join(wk, 'res.json')
        json.dump(jobs, open(jf, 'w'))
        if os.path.exists(rf): os.remove(rf)
        self.ts_res = rf
        return [PY_TS, '-m', 'ace.pipeline.trace.tsf_worker', jf, rf] + (['--gpu'] if hw.measured()['gpu_kind'] != 'none' else []), outs, lambda: (os.path.getmtime(rf) if os.path.exists(rf) else 0)

    def _finished(self, tool, S, o):
        if tool == 'tss': return self.over
        if tool != 'ts': return True
        try: return any(r['id'] == S['person'] + '/' + S['scan'] and not r.get('error') for r in json.load(open(self.ts_res)))      # listed only when its mask is complete
        except Exception: return False

    def _error_of(self, S):
        try:
            for r in json.load(open(self.ts_res)):
                if r['id'] == S['person'] + '/' + S['scan'] and r.get('error'): return 'ts: ' + r['error']
        except Exception: pass
        return ''

    # --- TotalSpineSeg: one process (tss_worker), a folder of the series where TS saw vertebrae
    def _cmd_tss(self, order, wk):
        ind, outd = os.path.join(wk, 'in'), os.path.join(wk, 'out'); shutil.rmtree(ind, ignore_errors=True); shutil.rmtree(outd, ignore_errors=True); os.makedirs(ind)
        outs = {}
        for S in order:
            nm = '%s__%s' % (S['person'], S['scan']); shutil.copy(S['file'], os.path.join(ind, nm + '_0000.nii.gz'))
            outs[(S['person'], S['scan'])] = os.path.join(outd, 'step2_output', nm + '_0000.nii.gz')
        so = os.path.join(outd, 'step2_output')
        boxes = {}                                   # speed patch 1231: the box of the vertebrae TotalSegmentator already found (+40 mm); a series without a ts mask runs uncut
        try:
            from . import tss_fast
            for S in order:
                tm = s2p.mask_path(self.cfg, S, 'ts'); b = tss_fast.world_box(S['file'], tm) if os.path.exists(tm) else None
                if b: boxes['%s__%s' % (S['person'], S['scan'])] = b
        except Exception: boxes = {}
        bf = os.path.join(wk, 'boxes.json'); json.dump(boxes, open(bf, 'w'))
        return ([PY_TSS, '-m', 'ace.pipeline.trace.tss_worker', ind, outd] + (['--gpu'] if hw.measured()['gpu_kind'] != 'none' else []) + ['--keep-models', '--boxes', bf, '--steps', os.path.join(wk, 'steps.tsv')], outs,
                lambda: tree_state(outd))

    # --- MuscleMap: one series per call, 3 minutes at most
    def _run_mm(self, order, pending):
        cfg = self.cfg
        for S in order:
            if (S['person'], S['scan']) not in pending: continue
            mk = s2p.mask_path(cfg, S, 'mm'); os.makedirs(os.path.dirname(mk), exist_ok=True); d = mk + '.d'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
            t0 = time.time()
            cmd = [PY_MM, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mm_fast.py'), '-i', S['file'], '-o', d, '-r', 'wholebody', '-s', '50']      # speed patch 1231: same tool, largest-piece clean-up in each label's box
            env = dict(os.environ, PYTHONPATH=cfg['mm_scripts'], PYTHONDONTWRITEBYTECODE='1')
            with gpu_turn(): ok, why = supervise(cmd, hang=1500, progress=lambda: sum(os.path.getsize(f) for f in glob.glob(d + '/*')) + (os.path.getsize(mk + '.log') if os.path.exists(mk + '.log') else 0), on_new=lambda: None, env=env, log=mk + '.log')
            got = glob.glob(d + '/*dseg.nii*')
            if not got:
                msg = 'mm: %s' % (why if not ok else 'no result file')
                s2p.note(self.db, S, 'mm', time.time() - t0, msg); self.notes.append((S['person'], S['scan'], 'mm', msg)); pending.pop((S['person'], S['scan']))
                tsv_row(S['person'], 'trace', S['scan'], S['level'], t0, 'mm NOT DONE: ' + msg); self.ev[S['person']].say('missing', msg, ref=S['scan']); continue
            os.replace(got[0], mk); shutil.rmtree(d, ignore_errors=True); pending.pop((S['person'], S['scan']))
            try: self.ingest_one(S, 'mm', mk, time.time() - t0)
            except Exception as ex:
                s2p.note(self.db, S, 'mm', 0, 'ingest: ' + repr(ex)[:300]); self.notes.append((S['person'], S['scan'], 'mm', 'ingest failed ' + repr(ex)[:200]))


def tree_state(d):
    """how much the tool has written under d (files and bytes): any change = it is alive"""
    n = b = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            n += 1
            try: b += os.path.getsize(os.path.join(r, f))
            except OSError: pass
    return (n, b)


def has_vertebrae(db, person, scan):
    return bool(db.execute("SELECT 1 FROM point p JOIN component c ON c.person=p.person AND c.aim=p.aim WHERE p.person=? AND p.scan=? AND p.tool='ts' AND (c.name LIKE 'vertebrae%' OR c.name='sacrum') LIMIT 1", (person, scan)).fetchone())


def main(argv):
    from . import body
    body.main(sys.modules[__name__], argv)


if __name__ == '__main__':
    main(sys.argv[1:])
