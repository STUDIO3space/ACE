# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""one-run, steps 5 to 7: sizes, cuts, body level 1 / 2 / 3, files. Points in, body out. Reads only the points database (no image, no mask)."""
import sys, os, json, time, glob, pickle, sqlite3, shutil, subprocess, threading, queue, traceback, csv
import numpy as np
from scipy.spatial import cKDTree
from concurrent.futures import ProcessPoolExecutor
from . import s2p, grp, pbend, runp
from .. import done, hw, settings
from .grp import umeyama, mat, ap, even_pts
from .pbend import finish_part

LEVEL_NAME = {1: 'S', 2: 'W', 3: 'WP'}       # key names of placed.pkl (the sheet reads them)


def _fin(a):
    V, A, B, w, box = a
    nv, fo, _ = finish_part(V, A, B, w, box=box)
    return nv, fo


class Body:
    def __init__(self, R, cfg, person, ref_pkl, rundir, ev):
        self.R, self.cfg, self.pid, self.ev = R, cfg, person, ev
        self.sex = 'F' if os.path.basename(ref_pkl).upper().endswith('-F.PKL') else 'M'      # from the reference table the person was given (NAME=FOLDER:F), never from a name
        self.ref_pkl = ref_pkl; self.ref = grp.load_ref(ref_pkl); self.dir = os.path.join(rundir, 'body', person); os.makedirs(self.dir, exist_ok=True)
        self.samp = {}; self.M1 = None; self.M2 = {}; self.V3 = {}; self.level_whole = {}; self.rows = []; self.scanlevel = {}

    # ---------- reading points only
    def db(self): return s2p.connect(self.cfg)

    def read_parts(self, db, scans=None, min_pts=1):
        sharp = dict(db.execute('SELECT scan,sharpness FROM scan WHERE person=?', (self.pid,)))
        parts = {}
        for a, n, k, r, v, sc in db.execute('SELECT aim,name,kind,refs,volume_ml,scan FROM part WHERE person=?', (self.pid,)).fetchall():
            if scans is None: B = np.array(db.execute("SELECT x,y,z FROM point WHERE person=? AND aim=? AND IFNULL(kind,'')!='boundary'", (self.pid, a)).fetchall(), float)
            else:
                B = np.array(db.execute("SELECT x,y,z FROM point WHERE person=? AND aim=? AND IFNULL(kind,'')!='boundary' AND scan IN (%s)" % ','.join('?' * len(scans)), (self.pid, a) + tuple(scans)).fetchall(), float)
            if len(B) < min_pts: continue
            parts[a] = dict(name=n, kind=k or 'other', refs=[x.strip().lower() for x in (r or '').split(',') if x.strip()], vol=v or 0.0, B=B, scan=sc)
        return parts, sharp

    def best_scan_points(self, db, parts, sharp):
        """for every part the points of the sharpest scan that shows it (surface only); others if that has too few"""
        out = {}
        for a, p in parts.items():
            rows = db.execute("SELECT scan,count(*) FROM point WHERE person=? AND aim=? AND IFNULL(kind,'')!='boundary' GROUP BY scan", (self.pid, a)).fetchall()
            rows = [(s, c) for s, c in rows if c >= 40] or rows
            if not rows: continue
            s = max(rows, key=lambda r: (sharp.get(r[0], 0), r[1]))[0]
            B = np.array(db.execute("SELECT x,y,z FROM point WHERE person=? AND aim=? AND scan=? AND IFNULL(kind,'')!='boundary'", (self.pid, a, s)).fetchall(), float)
            out[a] = dict(p, B=B, scan=s, w=float(sharp.get(s, 1.0)))
        return out

    def ref_names(self, p): return [r for r in p['refs'] if r in self.ref]

    def samples(self, name, n=1500):
        if name not in self.samp: self.samp[name] = even_pts(self.ref[name]['V'], self.ref[name]['F'], n, seed=2)
        return self.samp[name]

    def placed_of(self, a, p, M):
        return [(ap(M, self.ref[r]['V']), self.ref[r]['F']) for r in self.ref_names(p)]

    # ---------- distances, size, cuts
    def score(self, parts, placed, box):
        rows = []
        for r_ in runp.score_points(parts, placed, self.ref, None, None, None, box=box):
            rows.append(r_)
        return rows

    def save(self, level, placed, extra=None):
        """body of this level: every reference part (moved by its own transform), plus the placed parts that have points"""
        names = {a: p['name'] for a, p in self.last_parts.items()}; kinds = {a: p['kind'] for a, p in self.last_parts.items()}
        body = {}
        for n, x in self.ref.items(): body[n] = (self.where_of(n, level), x['F'])
        pickle.dump(body, open(os.path.join(self.dir, 'body-L%d.pkl' % level), 'wb'))
        d = {}
        pp = os.path.join(self.dir, 'placed.pkl')
        if os.path.exists(pp): d = pickle.load(open(pp, 'rb'))
        d.update({'placed' + LEVEL_NAME[level]: placed, 'M': self.M1, 'names': names, 'kinds': kinds})
        pickle.dump(d, open(pp, 'wb'))

    def where_of(self, n, level):
        """vertices of reference part n at this level: level 3 own surface, level 2 own fit, else the group's"""
        for a, p in self.last_parts.items():
            if n in self.ref_names(p):
                if level >= 3 and a in self.V3 and n in self.V3[a]: return self.V3[a][n]
                if level >= 2 and a in self.M2: return ap(self.M2[a], self.ref[n]['V'])
        return ap(self.M1, self.ref[n]['V'])

    # ---------- LEVEL 1: the overview group, moving / turning / scaling / simple stretch
    def closest(self, scans0):
        """BEFORE level 1: start from the closest body of the database (ace.pipeline.closest); the plain reference when off, too far or too little measured"""
        cfgj = json.loads(os.environ.get('ACE_CLOSEST') or '{}')
        if cfgj.get('off') or getattr(self, 'closest_done', False): return
        self.closest_done = True
        try:
            from . import closest_hook
            new = closest_hook.run(self, scans0, cfgj)
        except Exception as e:
            self.ev.say('closest body', 'not used (%s: %s), plain reference' % (type(e).__name__, e), level=1); return
        if new and new != self.ref_pkl:
            self.ref_pkl = new; self.ref = grp.load_ref(new); self.samp = {}

    def level1(self):
        t0 = time.time(); db = self.db()
        scans0 = [s for s, l in self.scanlevel.items() if l == 0]
        self.closest(scans0)
        parts, sharp = self.read_parts(db, scans0 or None, 40)
        src = 'overview scans %s' % scans0 if scans0 and parts else 'ALL scans (no overview points)'
        if not parts: parts, sharp = self.read_parts(db, None, 40)
        full, sharp = self.read_parts(db, None, 1); self.last_parts = full
        use_ok = {a: p for a, p in parts.items() if any(r in self.ref for r in p['refs'])}
        M, use = runp.start_from_points(use_ok, self.ref); self.M0 = M
        P = {a: self.samples(r, 600) for a in use for r in self.ref_names(use_ok[a])}
        Bs = np.vstack([use_ok[a]['B'][::max(1, len(use_ok[a]['B']) // 800)] for a in use])

        def cost(Mx):
            A = np.vstack([ap(Mx, self.samples(r, 600)) for a in use for r in self.ref_names(use_ok[a])])
            return float(np.median(cKDTree(A).query(Bs)[0]))
        c0 = cost(M); best = (c0, M, 'moved, turned, scaled')
        # simple stretch along the three body directions (about the middle of the points), kept only if it fits better
        cen_ref = np.array([ap(M, np.vstack([self.samples(r, 600) for r in self.ref_names(use_ok[a])])).mean(0) for a in use])
        cen_pts = np.array([use_ok[a]['B'].mean(0) for a in use])
        s = np.array([np.clip(np.polyfit(cen_ref[:, k] - cen_ref[:, k].mean(), cen_pts[:, k] - cen_pts[:, k].mean(), 1)[0], 0.85, 1.2) if np.ptp(cen_ref[:, k]) > 50 else 1.0 for k in range(3)])
        piv = cen_pts.mean(0); St = np.eye(4); St[:3, :3] = np.diag(s); St[:3, 3] = piv - s * piv; Ms = St @ M
        c1 = cost(Ms)
        if c1 < 0.97 * c0: best = (c1, Ms, 'moved, turned, scaled, stretched %s' % np.round(s, 3).tolist())
        self.M1 = best[1]; self.M2 = {}; self.V3 = {}
        self.l1 = dict(cost0=c0, cost=best[0], how=best[2], parts_fit=len(use), source=src, scale=float(np.cbrt(abs(np.linalg.det(self.M1[:3, :3])))))
        placed = {a: self.placed_of(a, p, self.M1) for a, p in full.items() if self.ref_names(p)}
        self.save(1, placed)
        self.level_whole[1] = time.time()
        self.ev.say('level 1 whole', 'group placed (%s) from %d parts of %s, median distance %.1f mm (start %.1f)' % (best[2], len(use), src, best[0], c0), level=1)
        self.R.tsv_row(self.pid, 'body level 1', 'overview', 1, t0, 'WHOLE: %s from %d parts of %s; median point-to-surface %.1f mm (before the stretch %.1f); body-L1.pkl saved' % (best[2], len(use), src, best[0], c0))
        self.dist_level(db, 1, placed, t0)

    # ---------- LEVEL 2: each component, own size / direction / place, from the body scans
    def level2(self):
        if self.M1 is None: self.level1()
        t0 = time.time(); db = self.db()
        scans = [s for s, l in self.scanlevel.items() if l >= 1]
        parts, sharp = self.read_parts(db, scans, 60); full, _ = self.read_parts(db, None, 1); self.last_parts = full
        todo = {a: p for a, p in parts.items() if self.ref_names(p) and a not in self.M2 and a not in getattr(self, 'M2_seen', {})}
        ok = worse = flagged = 0
        for a, p in todo.items():
            names = self.ref_names(p); A0 = np.vstack([self.samples(r, 1500) for r in names]); B = p['B']
            if len(B) > 4000: B = B[np.random.default_rng(0).choice(len(B), 4000, replace=False)]
            cost = lambda M: float(np.median(cKDTree(ap(M, A0)).query(B)[0]))
            M = self.M1.copy(); c_start = cost(M)
            for _ in range(30):
                Q = ap(M, A0); d, i = cKDTree(Q).query(B); k = d <= np.quantile(d, 0.7)
                s_, R_, t_ = umeyama(Q[i[k]], B[k]); s_ = float(np.clip(s_, 0.9, 1.1)); t_ = B[k].mean(0) - s_ * R_ @ Q[i[k]].mean(0)
                Mn = mat(s_, R_, t_) @ M
                if np.abs(Mn - M).max() < 1e-4: M = Mn; break
                M = Mn
            rel = M @ np.linalg.inv(self.M1); sc = float(np.cbrt(abs(np.linalg.det(rel[:3, :3])))); ang = float(np.degrees(np.arccos(np.clip((np.trace(rel[:3, :3] / sc) - 1) / 2, -1, 1))))
            c_end = cost(M)
            if not (0.75 <= sc <= 1.33) or ang > 35: flagged += 1; self.M2_seen = getattr(self, 'M2_seen', {}); self.M2_seen[a] = 'flagged scale %.2f turn %.0f deg' % (sc, ang); continue
            if c_end > c_start: worse += 1; self.M2_seen = getattr(self, 'M2_seen', {}); self.M2_seen[a] = 'no better'; continue
            self.M2[a] = M; ok += 1
        placed = {}
        for a, p in full.items():
            if self.ref_names(p): placed[a] = self.placed_of(a, p, self.M2.get(a, self.M1))
        self.save(2, placed)
        self.sizes(db, full, sharp)
        self.cut_places(db)
        self.level_whole[2] = time.time()
        msg = 'components fitted on their own: %d new (%d own fit in all), %d kept at level 1 (flagged %d, not better %d)' % (ok, len(self.M2), flagged + worse, flagged, worse)
        self.ev.say('level 2 whole', msg, level=2)
        self.R.tsv_row(self.pid, 'body level 2', 'body scans', 2, t0, msg + '; body-L2.pkl saved')
        self.dist_level(db, 2, placed, t0)

    def sizes(self, db, parts, sharp):
        db.execute('CREATE TABLE IF NOT EXISTS size(person TEXT, aim INT, name TEXT, kind TEXT, cx REAL, cy REAL, cz REAL, axes TEXT, e1 REAL, e2 REAL, e3 REAL, volume_ml REAL, scan TEXT, n_points INT, PRIMARY KEY(person,aim))')
        best = self.best_scan_points(db, parts, sharp); n = 0
        for a, p in best.items():
            B = p['B']
            if len(B) < 30: continue
            c = B.mean(0); u, sv, vt = np.linalg.svd(B - c, full_matrices=False); pr = (B - c) @ vt.T; ext = (pr.max(0) - pr.min(0))
            with db: db.execute('INSERT OR REPLACE INTO size VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (self.pid, a, p['name'], p['kind'], *np.round(c, 1).tolist(), json.dumps(np.round(vt, 3).tolist()), *np.round(ext, 1).tolist(), p['vol'], p['scan'], len(B)))
            n += 1
        self.ev.say('sizes', '%d components: size, centre and axes from their points' % n, level=2)

    def cut_places(self, db):
        """each open cut gets its place ON the reference part: share along the part's long axis (0 = low end, 1 = high end of the reference part)"""
        try: rows = db.execute("SELECT rowid,aim,x,y,z FROM cut WHERE person=?", (self.pid,)).fetchall()
        except sqlite3.OperationalError: return
        n = 0
        for rid, a, x, y, z in rows:
            p = self.last_parts.get(a)
            if not p or not self.ref_names(p): continue
            A0 = np.vstack([self.samples(r, 1500) for r in self.ref_names(p)]); c = A0.mean(0); _, _, vt = np.linalg.svd(A0 - c, full_matrices=False); ax = vt[0]
            M = self.M2.get(a, self.M1); q = (np.linalg.inv(M) @ np.array([x, y, z, 1.0]))[:3]; t = (A0 - c) @ ax
            share = float(np.clip(((q - c) @ ax - t.min()) / max(1e-6, np.ptp(t)), 0, 1))
            with db: db.execute('UPDATE cut SET ref_place=? WHERE rowid=?', ('%.2f along the reference part (0 = end A, 1 = end B), axis %s' % (share, np.round(ax, 2).tolist()), rid)); n += 1
        self.ev.say('cuts on reference', '%d cuts given their place on the reference part' % n, level=2)

    # ---------- LEVEL 3: each part at its finest, the sharpest scan that shows it
    def level3(self):
        if self.M1 is None: self.level1()
        t0 = time.time(); db = self.db()
        full, sharp = self.read_parts(db, None, 1); self.last_parts = full
        best = self.best_scan_points(db, full, sharp)
        use = {a: p for a, p in best.items() if self.ref_names(p) and len(p['B']) >= 60}
        allB = np.vstack([p['B'] for p in best.values()]); box = (allB.min(0) - 6, allB.max(0) + 6)
        mx = max(sharp.values()) if sharp else 1.0; rng = np.random.default_rng(0); jobs = []; keys = []
        for a, p in use.items():
            M = self.M2.get(a, self.M1); names = self.ref_names(p)
            V = np.vstack([ap(M, self.ref[r]['V']) for r in names]); A = np.vstack([ap(M, self.samples(r, 1500)) for r in names])
            B = p['B']; B = B[rng.choice(len(B), min(len(B), 2500), replace=False)]
            jobs.append((V, A, B, np.full(len(B), float(max(0.2, p['w'] / mx))), box)); keys.append(a)
        res = []
        with ProcessPoolExecutor(hw.workers(2.0, cap=8)) as ex: res = list(ex.map(_fin, jobs))
        better = kept = folded = 0; placed2 = {}
        for a, p in full.items():
            if self.ref_names(p): placed2[a] = self.placed_of(a, p, self.M2.get(a, self.M1))
        placed3 = dict(placed2)
        for a, (nv, fo), job in zip(keys, res, jobs):
            p = use[a]; B = job[2]; V0 = job[0]
            d_old = float(np.percentile(cKDTree(B).query(V0)[0], 95)) if len(V0) else 0.0
            def p95(V): return float(np.percentile(np.concatenate([cKDTree(V).query(B)[0], cKDTree(B).query(V[(V > box[0]).all(1) & (V < box[1]).all(1)] if ((V > box[0]).all(1) & (V < box[1]).all(1)).any() else V)[0]]), 95))
            if fo > 0: folded += 1; kept += 1; continue           # folds: the part keeps its level 2 shape
            if p95(nv) > p95(V0): kept += 1; continue              # not better: keeps what level 2 locked
            pieces = []; c = 0
            for r in self.ref_names(p):
                nvr = len(self.ref[r]['V']); pieces.append((nv[c:c + nvr], self.ref[r]['F'])); self.V3.setdefault(a, {})[r] = nv[c:c + nvr]; c += nvr
            placed3[a] = pieces; better += 1
        self.save(3, placed3)
        self.level_whole[3] = time.time()
        msg = '%d parts finished on their sharpest scan, %d kept as level 2 (%d of them would fold)' % (better, kept, folded)
        self.ev.say('level 3 whole', msg, level=3)
        self.R.tsv_row(self.pid, 'body level 3', 'sharpest scans', 3, t0, msg + '; body-L3.pkl saved')
        self.dist_level(db, 3, placed3, t0, best)

    def cutmatch(self):
        """level 1 the second way: every unit placed by its own points matched to the same stretch of its reference part (the l1-stretch of level 1); move, turn, scale, no bending"""
        t0 = time.time(); od = os.path.join(self.dir, 'l1'); os.makedirs(od, exist_ok=True)
        mk = os.path.join(od, 'done.txt'); outs = [os.path.join(od, 'moves.pkl'), os.path.join(od, 'check.txt'), os.path.join(self.dir, 'placed-cut.pkl')]
        k = done.key([self.ref_pkl], ['level1', 'trace/after_cut.py'], self.cfg['db'], self.pid)
        if done.done(mk, k, outs):
            self.R.tsv_row(self.pid, 'body level 1 cut matching', 'all points', 1, t0, 'kept: same points, reference and code'); return
        done.clear(mk)
        r = subprocess.run([sys.executable, '-m', 'ace.pipeline.level1.l1', self.cfg['db'], self.pid, self.ref_pkl, od], capture_output=True, text=True, timeout=1800, env=s2p.tool_env(self.cfg))
        if r.returncode: raise RuntimeError('l1-stretch failed: ' + (r.stderr or r.stdout)[-300:])
        r2 = subprocess.run([sys.executable, '-m', 'ace.pipeline.trace.after_cut', os.path.dirname(self.dir), self.pid, self.ref_pkl, os.path.join(od, 'moves.pkl')], capture_output=True, text=True, timeout=600, env=s2p.tool_env(self.cfg))
        txt = (r.stdout.strip().splitlines() or [''])[-1]
        self.R.tsv_row(self.pid, 'body level 1 cut matching', 'all points', 1, t0, txt + ' | ' + (r2.stdout.strip().splitlines() or [r2.stderr[-150:]])[-1])
        self.ev.say('level 1 cut matching', txt, level=1)
        if not r2.returncode: done.mark(mk, k)

    def dist_level(self, db, level, placed, t0, best=None):
        full, sharp = self.read_parts(db, None, 1)
        best = best or self.best_scan_points(db, full, sharp)
        if not best: return
        allB = np.vstack([p['B'] for p in best.values()]); box = (allB.min(0) - 6, allB.max(0) + 6)
        rows = self.score(best, {a: v for a, v in placed.items() if a in best}, box)
        for r in rows: r['level'] = level; r['person'] = self.pid
        self.rows = [r for r in self.rows if r['level'] != level] + rows
        json.dump(self.rows, open(os.path.join(self.dir, 'distances.json'), 'w'), default=float)
        by = {}
        for r in rows: by.setdefault(r['kind'], []).append(r['p95'])
        self.R.tsv_row(self.pid, 'distance', 'level %d' % level, level, t0, '; '.join('%s: median p95 %.1f mm over %d parts' % (k, np.median(v), len(v)) for k, v in sorted(by.items())))


# ---------------- the processor beside the card: a queue of body jobs, one at a time
class Beside(threading.Thread):
    def __init__(self, R, bodies):
        super().__init__(daemon=True); self.R, self.B, self.q = R, bodies, queue.Queue(); self.errors = []

    def put(self, what, pid): self.q.put((what, pid))

    def run(self):
        while True:
            what, pid = self.q.get()
            if what is None: self.q.task_done(); return
            t0 = time.time()
            try:
                b = self.B[pid]
                if what == 'cuts': cuts_run(self.R, b)
                else: getattr(b, what)()
            except Exception as ex:
                tb = traceback.format_exc(); self.errors.append((pid, what, repr(ex)[:300]))
                self.R.tsv_row(pid, what, '-', '-', t0, 'FAILED ' + repr(ex)[:300]); print(tb, flush=True)
            self.q.task_done()


def cuts_run(R, b):
    t0 = time.time(); r = subprocess.run([sys.executable, '-m', 'ace.pipeline.trace.cuts', b.cfg['_cfgfile']], capture_output=True, text=True, timeout=1200, env=s2p.tool_env(b.cfg))
    R.tsv_row(b.pid, 'cuts', 'all scans', '-', t0, (r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1])
    b.ev.say('cuts', (r.stdout.strip().splitlines() or ['no output'])[-1], level=2)


# ---------------- main
def main(R, argv):
    t_all = time.time(); out = argv[0]; specs = argv[1:]
    levels = 3 if '--levels3' in specs else 1          # levels 2 and 3 stay switched off until level 1 is right and looked at
    resume = '--resume' in specs
    specs = [s for s in specs if not s.startswith('--')]
    stamp = time.strftime('%Y%m%d-%H%M%S'); rundir = out
    if os.path.exists(os.path.join(rundir, 'points.db')) and not resume: raise SystemExit('points.db already in %s: this run starts from zero, give a new folder' % rundir)
    os.makedirs(rundir, exist_ok=True)
    R.RUNTSV = os.path.join(rundir, 'RUN.tsv')
    if not (resume and os.path.exists(R.RUNTSV)):
      with open(R.RUNTSV, 'w', encoding='utf-8') as f: f.write('person\tstep\tseries\tlevel\tstart\tseconds\twhat came out\n')
    people = []; refs = {}
    for sp in specs:
        pid, folder, ref, odb, ptsv = sp.split('=')
        people.append(dict(person=pid, folder=folder, outlines_db=odb, parts_tsv=ptsv)); refs[pid] = ref
    cfg = dict(work=os.path.join(rundir, 'work'), db=os.path.join(rundir, 'points.db'), progress=os.path.join(rundir, 'PROGRESS.md'), ref_scan='body-IN',
               python={'tss': R.PY_TSS, 'mm': R.PY_MM, 'ts': R.PY_TS}, env={'PYTHONDONTWRITEBYTECODE': '1'}, mm_scripts=settings.musclemap_src(), timeout=R.HANG,
               leave_out=[['^ct-|^topogram', 'CT and X-ray stay out'], ['^body-.*-c[0-3]$', 'station piece of a joined body series']], people=people)
    cfg['_cfgfile'] = os.path.join(rundir, 'config.json'); json.dump(cfg, open(cfg['_cfgfile'], 'w'), indent=1)
    os.makedirs(cfg['work'], exist_ok=True); open(cfg['progress'], 'a').write('# PROGRESS one-run %s%s\n' % (stamp, ' (resumed: tools already in the database are not run again)' if resume else ''))
    db = s2p.connect(cfg); P = {p['person']: p for p in people}
    ev = {p['person']: R.Events(rundir, cfg['db'], p['person']) for p in people}
    bodies = {p['person']: Body(R, cfg, p['person'], refs[p['person']], rundir, ev[p['person']]) for p in people}
    todo, left = R.take_in(cfg, db, ev)
    for b in bodies.values(): b.scanlevel = {S['scan']: S['level'] for S in todo if S['person'] == b.pid}
    beside = Beside(R, bodies); beside.start()
    tr = R.Tracer(cfg, db, ev, P)
    def after(S, tool):
        pid = S['person']
        if S['level'] == 0 and tool == 'ts': beside.put('level1', pid)
        mine = [x for x in todo if x['person'] == pid and x['level'] <= 1]      # the overview and the body scans of this person
        if tool == 'ts' and pid not in handed and all((pid, x['scan'], 'ts') in tr.done for x in mine):
            handed.add(pid)
            with R.LOCK:
                try: db.execute('PRAGMA wal_checkpoint(FULL)')
                except Exception: pass
            msg = '%s: FASTVIEW and body scans traced, points are in %s (table point/scan/part/component, kind surface/boundary)' % (pid, cfg['db'])
            open(cfg['progress'], 'a').write('- %s %s\n' % (time.strftime('%H:%M'), msg)); R.tsv_row(pid, 'points for the stick figure', '-', 1, time.time(), msg)
            ev[pid].say('points ready', msg, level=1)
    handed = set(); tr.after = after
    for pid in bodies:      # step 4 plug
        ev[pid].say('markers', 'NOT IN YET (the markers / stick figure step): the one overall fit goes on', level=1)
        R.tsv_row(pid, 'markers / stick figure', '-', 1, time.time(), 'not in yet: plug; the overall fit of level 1 stands in')
    # 2 trace, one tool on the card at a time, overview first
    only_ts = '--only=ts' in argv
    tr.run_tool('ts', todo)                       # on resume: nothing left to do for it, its points are in
    if not resume:                                # the cut matching waits for every point of every tool (below), once
        for pid in bodies: beside.put('cuts', pid); beside.put('level1', pid)
    if not only_ts:
        # the spine tool and the muscle tool at the same time, each on every series that shows its area, each drops points as it finishes; level 1 follows the points
        spine = [S for S in todo if S['scan'].startswith(('body-', 'head-')) and R.has_vertebrae(db, S['person'], S['scan'])]
        if '--tss-only' in argv: spine = [S for S in spine if S['scan'].startswith('body-')]      # body series, head series for the neck; not the brain, not the overview
        mm = [] if '--tss-only' in argv else [S for S in todo if S['scan'].startswith('body-')]
        feeders = ([] if '--no-tss' in argv else [threading.Thread(target=tr.run_enough, args=('tss', spine))]) + [threading.Thread(target=tr.run_enough, args=('mm', mm))]      # --no-tss: the spine tool runs somewhere else
        tr.after_more = lambda S, tool: beside.put('level1', S['person'])
        for f in feeders: f.start()
        for f in feeders: f.join()
    for pid in bodies:
        beside.put('cuts', pid); beside.put('level1', pid); beside.put('cutmatch', pid)         # again with every point of every tool
        if levels >= 3: beside.put('level2', pid); beside.put('level3', pid)
    beside.q.join(); beside.put(None, None); beside.join(timeout=60)
    finish(R, cfg, rundir, db, todo, left, tr, beside, bodies, t_all, stamp)


def finish(R, cfg, rundir, db, todo, left, tr, beside, bodies, t_all, stamp):
    t0 = time.time(); db = s2p.connect(cfg)
    try: s2p.report(cfg, rundir)
    except Exception as ex: print('report failed', repr(ex), flush=True)
    # in = out
    rows = []
    for S in todo:
        pts = db.execute("SELECT count(*) FROM point WHERE person=? AND scan=?", (S['person'], S['scan'])).fetchone()[0]
        tools = [t for (t,) in db.execute("SELECT DISTINCT tool FROM point WHERE person=? AND scan=?", (S['person'], S['scan']))]
        why = '; '.join('%s: %s' % (n[2], n[3]) for n in tr.notes if n[0] == S['person'] and n[1] == S['scan'])
        rows.append((S['person'], S['scan'], S['level'], pts, ','.join(tools), why))
    nin = len(todo); nout = sum(1 for r in rows if r[3] > 0); named = sum(1 for r in rows if r[3] == 0 and r[5])
    with open(os.path.join(rundir, 'IN-OUT.tsv'), 'w') as f:
        f.write('person\tseries\tlevel\tpoints\ttools\tnotes\n'); [f.write('\t'.join(map(str, r)) + '\n') for r in rows]
        for S, why in left: f.write('%s\t%s\t-\t0\t\tleft out: %s\n' % (S['person'], S['scan'], why))
    # marks on six sides + cuts test
    side = db.execute("SELECT scan,side,count(*) FROM point WHERE kind='boundary' GROUP BY scan,side ORDER BY scan,side").fetchall()
    with open(os.path.join(rundir, 'MARKS-CHECK.tsv'), 'w') as f:
        f.write('scan\tside\tboundary_points\n'); [f.write('%s\t%s\t%d\n' % r) for r in side]
        f.write('\n# cut table, thigh bones and a middle vertebra (open cuts; direction nz < 0 = opening downward in body mm)\n')
        for pid in bodies:
            for nm in ('femur_left', 'femur_right', 'vertebrae_T8', 'vertebrae_L3'):
                for a, name in db.execute("SELECT aim,name FROM component WHERE person=? AND lower(name) LIKE ?", (pid, nm.lower() + '%')):
                    cs = db.execute("SELECT scan,cut_no,side,round(nz,2),state,ref_place FROM cut WHERE person=? AND aim=?", (pid, a)).fetchall()
                    f.write('%s\t%s\t%s\tcuts=%d\t%s\n' % (pid, name, a, len(cs), json.dumps(cs)[:600]))
    # distances per kind
    dist = []
    for pid, b in bodies.items():
        for lv in (1, 2, 3):
            by = {}
            for r in [r for r in b.rows if r['level'] == lv]: by.setdefault(r['kind'], []).append(r)
            for k, rs in sorted(by.items()):
                dist.append((pid, lv, k, len(rs), round(float(np.median([r['p95'] for r in rs])), 2), round(float(np.median([r['med'] for r in rs])), 2), round(float(max(r['p95'] for r in rs)), 2)))
    with open(os.path.join(rundir, 'DISTANCES.tsv'), 'w') as f:
        f.write('person\tlevel\tkind\tparts\tmedian_p95_mm\tmedian_of_median_mm\tworst_p95_mm\n'); [f.write('\t'.join(map(str, r)) + '\n') for r in dist]
    # sheet of both people from four sides
    sheet = os.path.join(rundir, 'SHEET.png')
    ba = all(os.path.exists(os.path.join(rundir, 'body', pid, 'placed-cut.pkl')) for pid in bodies)
    r = None                                      # the before/after picture is a look for the builder, never part of the way to the body: ACE_SHEET=1 draws it
    if os.environ.get('ACE_SHEET') == '1':
        try: r = subprocess.run([sys.executable, '-m', 'ace.pipeline.trace.sheet', 'ba' if ba else 'l1', os.path.join(rundir, 'body'), cfg['db'], sheet], capture_output=True, text=True, timeout=900, env=s2p.tool_env(cfg))
        except Exception as ex: r = None; R.tsv_row('both', 'sheet', '-', 3, t0, 'sheet skipped: ' + repr(ex)[:150])
    if r is not None: R.tsv_row('both', 'sheet', '-', 3, t0, ('' if r.returncode == 0 else 'sheet skipped (the run goes on): ') + ((r.stdout.strip() or r.stderr.strip()[-200:]).splitlines()[-1] if (r.stdout or r.stderr) else 'no output'))      # the sheet needs matplotlib; without it the body is still all there
    mins = (time.time() - t_all) / 60
    for pid, b in bodies.items():
        b.ev.run.finished('one run finished: levels whole %s' % sorted(b.level_whole))
    lv = {pid: {k: time.strftime('%H:%M:%S', time.localtime(v)) for k, v in b.level_whole.items()} for pid, b in bodies.items()}
    R.tsv_row('both', 'levels whole', '-', '-', t_all, json.dumps(lv))
    tsv = open(R.RUNTSV, encoding='utf-8').read().count('\n') - 1
    open(os.path.join(rundir, 'LOOK-READY.txt'), 'w').write(
        'LOOK-READY one-run %s\nrun folder: %s\nsheet (both people, front and side, reference parts at level 1 over the traced points): %s\nbody files: body/PERSON/body-L1.pkl, body-L2.pkl, body-L3.pkl, placed.pkl\nevents (first load screen): events/PERSON/log.jsonl\n'
        'tables: RUN.tsv (%d rows), SERIES.tsv, IN-OUT.tsv, DISTANCES.tsv, MARKS-CHECK.tsv, TIMES.tsv, OFFSETS.tsv\n' % (stamp, rundir, sheet, tsv))
    L = []
    L.append('# RESULT one-run %s: %.1f minutes in all, one command, from zero (no old masks, no points-two.db)' % (stamp, mins))
    L.append('- in = out: %d MRI series in, %d with points, %d named with a reason, %d CT/localizer left out by rule (IN-OUT.tsv)' % (nin, nout, named, len(left)))
    L.append('- tools ended or failed: ' + ('; '.join('%s %s %s: %s' % n for n in tr.notes)[:600] if tr.notes else 'none'))
    L.append('- levels whole (clock): ' + json.dumps(lv))
    for pid, b in bodies.items():
        L.append('- %s: level 1 %s' % (pid, json.dumps({k: (round(v, 2) if isinstance(v, float) else v) for k, v in getattr(b, 'l1', {}).items()})))
    L.append('- distances per kind and level: DISTANCES.tsv; ' + '; '.join('%s L%d %s p95 %.1f mm' % (r[0][:5], r[1], r[2], r[4]) for r in dist if r[2] in ('bone', 'muscle'))[:700])
    L.append('- markers / stick figure: not in yet (plug), the overall fit of level 1 stood in')
    L.append('- cuts and six-side marks tested: MARKS-CHECK.tsv')
    L.append('- body-processor errors: %s' % (beside.errors or 'none'))
    L.append('- sheet: SHEET.png; LOOK-READY.txt; RUN.tsv has every step with seconds')
    L.append('- the card: one tool at a time (ts, then tss, then mm), the processor ingested and built beside it')
    open(os.path.join(rundir, 'RESULT.md'), 'w', encoding='utf-8').write('\n'.join(L[:12]) + '\n')
    print('\n'.join(L), flush=True)
    print('RUNDIR', rundir, flush=True)
