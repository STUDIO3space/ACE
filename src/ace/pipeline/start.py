# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""ace start: ONE command, from the scans to the merged body.

    ace start --work WORKDIR PERSON=SCANFOLDER:SEX [PERSON=SCANFOLDER:SEX ...] [--refs DIR] [--resume] [--dry]
              [--age Y] [--height CM] [--weight KG]   (each also as NAME=VALUE for one person; all optional)  [--closest]  [--closest-db FILE]

CLOSEST BODY (ace.pipeline.closest), OFF BY DEFAULT: with --closest every person starts, before level 1, from the closest body of the database (sex, age, height, weight if given,
and the rough sizes of the overview scan). Off because the first proof did not show it better than the plain reference (see RESULT-closest-match.md); the people in the examples are
examples only. Too far from every body, or too little measured: the plain reference, said in MATCH.tsv. Change DEFAULT_ON below only after a proof that passes.

Stages, in this order:  1 scans in, traced, points database, level 1 (trace)   2 level 1's own limits (a FAIL stops that person)
3 the fit: whole bones on the scan, then everything soft with them (fit.step), once per changed input   4 the page, if a page program is set (ACE_PAGE_CODE).
Persons after stage 1 go on at the same time. Times go to TIMES.tsv, lines to START.log and PROGRESS.md in WORKDIR.
The computer is measured (cores, memory, card). Without a card the tools run on the processor: slower, same result.
Inputs from outside: the scans (NIfTI with .json sidecars), and the reference body tables in --refs (default settings.refs_dir()):
std_parts-SEX.pkl, contacts-SEX.pkl, encl-SEX.pkl, mirror-SEX.pkl, parts-SEX.tsv (see MATERIALS.md)."""
import pickle, os, sys, time, glob, json, shutil, threading, subprocess
from . import done, hw, settings

DEFAULT_ON = True       # the closest-body start is ON for every person (FIXES-IN: reference not the closest person); --no-closest turns it off for one run
LOCK = threading.RLock()
T0 = time.time()
REF_TABLES = ('std_parts-%s.pkl', 'contacts-%s.pkl', 'encl-%s.pkl', 'mirror-%s.pkl', 'parts-%s.tsv')


def _env():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # the folder that holds the package `ace`
    return dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (root, os.environ.get('PYTHONPATH', '')) if p), PYTHONDONTWRITEBYTECODE='1')


class Run:
    def __init__(self, work, refs):
        self.work, self.refs = os.path.abspath(work), refs
        os.makedirs(self.work, exist_ok=True)

    def say(self, msg):
        line = '%s %s' % (time.strftime('%H:%M:%S'), msg); print(line, flush=True)
        with LOCK, open(os.path.join(self.work, 'START.log'), 'a', encoding='utf-8') as f: f.write(line + '\n')

    def stage(self, person, name, t0, note=''):
        with LOCK:
            tp = os.path.join(self.work, 'TIMES.tsv')
            if not os.path.exists(tp): open(tp, 'w').write('person\tstage\tstart\tseconds\tnote\n')
            open(tp, 'a', encoding='utf-8').write('%s\t%s\t%s\t%.1f\t%s\n' % (person, name, time.strftime('%H:%M:%S', time.localtime(t0)), time.time() - t0, note))
            open(os.path.join(self.work, 'PROGRESS.md'), 'a', encoding='utf-8').write('- %s %s: %s (%.0f s) %s\n' % (time.strftime('%H:%M'), person, name, time.time() - t0, note))
        self.say('%s %s done in %.0f s %s' % (person, name, time.time() - t0, note))


def parse(items):
    people = {}
    for it in items:
        try: person, rest = it.split('=', 1); folder, sex = rest.rsplit(':', 1)
        except ValueError: raise SystemExit('give each person as NAME=SCANFOLDER:M or NAME=SCANFOLDER:F, not %r' % it)
        if sex.upper() not in ('M', 'F'): raise SystemExit('sex must be M or F for %s' % person)
        people[person] = dict(folder=os.path.abspath(folder), sex=sex.upper())
    return people


def dry(run, people, lock=()):
    bad = ['lock: %s' % (x,) for x in lock]      # the lock is named here too: a dry run starts nothing and says what is missing
    hwm = hw.measured()
    run.say('computer: %d cores, %s GB memory, card %s (%s); device %s; %d workers' % (hwm['cores'], hwm['ram_gb'], hwm['gpu_kind'], hwm['gpu_name'], hw.device(hwm), hw.workers(2.0)))
    for p, c in people.items():
        n = len(glob.glob(c['folder'] + '/**/*.nii*', recursive=True)); run.say('%s: %d scan files in %s' % (p, n, c['folder'])); n or bad.append(p + ': no scans')
        for k in REF_TABLES:
            f = os.path.join(run.refs, k % c['sex'])
            if not os.path.exists(f): bad.append('missing reference table: ' + f)
    for t in ('ts', 'tss', 'mm'):
        r = subprocess.run([settings.tool_python(t), '-c', 'import sys'], capture_output=True)
        r.returncode and bad.append('tool python %s does not start: %s' % (t, settings.tool_python(t)))
    if not os.path.isdir(settings.musclemap_src()): bad.append('MuscleMap source folder missing: ' + settings.musclemap_src())
    for m in ('trace.run', 'level1.l1', 'level1.hang', 'merge.l2', 'fit.step'):
        r = subprocess.run([sys.executable, '-c', 'import ace.pipeline.' + m], capture_output=True, text=True, env=_env()); r.returncode and bad.append('import ace.pipeline.%s: %s' % (m, r.stderr.strip()[-200:]))
    try:
        from . import closest; cdb = closest.load_db(os.environ.get('ACE_CLOSEST') and json.loads(os.environ['ACE_CLOSEST']).get('db') or None)
        run.say('closest body: database holds %d bodies, %d can be matched against' % (len(cdb['bodies']), sum(1 for b in cdb['bodies'] if closest.usable(b))))
    except Exception as e: bad.append('closest body database not readable: %s' % e)
    if os.path.exists(os.path.join(run.work, 'points.db')): bad.append('points.db exists in the work folder: a run starts from zero (or use --resume)')
    for b in bad: run.say('DRY FAIL: ' + b)
    run.say('DRY PASS: every input and import checked, nothing traced' if not bad else 'DRY: %d problem(s)' % len(bad))
    return 1 if bad else 0


def refs_for(run, p, c):
    """the reference tables this person goes on with: the plain ones, or a folder with the person's starting reference in place of std_parts (the other tables are the same parts, same ids)"""
    cl = os.path.join(run.work, 'body', p, 'closest', 'ref-closest-%s.pkl' % c['sex'])
    if not os.path.exists(cl): return run.refs
    d = os.path.join(run.work, 'refs-closest', p); os.makedirs(d, exist_ok=True)
    for k in REF_TABLES:
        src, dst = os.path.join(run.refs, k % c['sex']), os.path.join(d, k % c['sex'])
        if os.path.exists(dst) and not (k.startswith('contacts') and os.path.samefile(src, dst)): continue      # contact places that never followed the proportions are made again
        if k.startswith('std_parts'):      # the person's proportions may stretch a shape past the published average
            from . import norms
            with open(cl, 'rb') as f: std = pickle.load(f)
            norms.apply(std, c['sex'], run.say)
            with open(dst + '.tmp', 'wb') as f: pickle.dump(std, f, protocol=4)
            os.replace(dst + '.tmp', dst)
        elif k.startswith('contacts'):      # where parts touch moves with the parts
            from . import reference
            rd = lambda f: pickle.load(open(f, 'rb'))
            with open(dst + '.tmp', 'wb') as f: pickle.dump(reference.follow(rd(src), rd(os.path.join(run.refs, REF_TABLES[0] % c['sex'])), rd(os.path.join(d, REF_TABLES[0] % c['sex']))), f, protocol=4)
            os.replace(dst + '.tmp', dst)
        else:
            try: os.link(src, dst)
            except OSError: shutil.copyfile(src, dst)
    return d


def merge_after(run, p, c):
    refs = refs_for(run, p, c)
    od = os.path.join(run.work, 'body', p, 'l1'); ref = os.path.join(refs, 'std_parts-%s.pkl' % c['sex'])
    t0 = time.time(); ck = os.path.join(od, 'check.txt')
    if not os.path.exists(ck): run.stage(p, 'level 1 gate', t0, 'STOP: level 1 left no check.txt'); return 'STOP: level 1 left no check.txt'
    txt = open(ck, encoding='utf8').read().strip()
    if txt.startswith('FAIL'):
        why = 'level 1 FAILED its own limits for %s, so this person stops here, no merge: %s' % (p, txt); run.stage(p, 'level 1 gate', t0, why); return 'STOP: ' + why
    run.stage(p, 'level 1 gate', t0, 'PASS: ' + txt)
    return 'merged' if fit_step(run, p, c, os.path.join(run.work, 'points.db'), refs) else 'STOP: fit failed'


def ready_file(): return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'page', 'ready.py')


def page_after(run, p, c):
    """step `page` (sources.tsv row: takes fit-PERSON/body.pkl from the fit, the person's own scan folder, the untouched reference; gives page/PERSON).
    Checks its input before and its result after (ace.page.ready); a part that cannot be drawn is a marked placeholder; the run goes on if the page cannot be built."""
    t0 = time.time(); refs = refs_for(run, p, c); body = os.path.join(run.work, 'fit-' + p, 'body.pkl'); pg = os.path.join(run.work, 'page', p); mk = pg + '.done'
    code = os.environ.get('ACE_PAGE_CODE') or ''
    if not os.path.isdir(code): run.stage(p, 'page', t0, 'SKIPPED: no page program folder (set ACE_PAGE_CODE); the body is finished'); return
    prog = [os.path.join(a, f) for top in (os.path.dirname(os.path.abspath(ready_file())), code) for a, d, fs in sorted(os.walk(top)) for f in sorted(fs) if not a.endswith('__pycache__')]
    k = done.key([body] + [os.path.join(refs, t % c['sex']) for t in REF_TABLES] + prog)
    if done.done(mk, k, [os.path.join(pg, 'index.html')]): run.stage(p, 'page', t0, 'kept: same body, reference, page program and code'); return
    done.clear(mk)
    if os.path.exists(pg): shutil.rmtree(pg)          # our own half-built folder of an earlier try, inside the work folder
    has = any(f.endswith('.nii.gz') for f in os.listdir(c['folder'])) if os.path.isdir(c['folder']) else False
    cmd = [sys.executable, ready_file(), body, 'female' if c['sex'] == 'F' else 'male', pg, '--person', p, '--scans', c['folder'] if has else 'none', '--refs', refs, '--other-refs', run.refs, '--code', code, '--any-name']
    if not os.environ.get('ACE_PAGE_LOOKS'): cmd.append('--no-look')
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf8', errors='replace', env=_env(), creationflags=(0x08000000 if os.name == 'nt' else 0))
    with open(pg + '.log', 'w', encoding='utf8') as f: f.write(r.stdout + '\n' + r.stderr)
    last = (r.stdout.strip().splitlines() or [''])[-1]
    if os.path.exists(os.path.join(pg, 'index.html')): done.mark(mk, k)
    run.stage(p, 'page', t0, 'rc %d | %s' % (r.returncode, last[:200]))


def fit_step(run, p, c, db, refs):
    """whole bones on the scan, then everything soft in one smooth motion with them: WORK/fit-PERSON/body.pkl. Always from the untouched reference in the person's proportions, never from an earlier result."""
    t0 = time.time(); out = os.path.join(run.work, 'fit-' + p); os.makedirs(out, exist_ok=True); mk = out + '.done'
    k = done.key([os.path.join(refs, t % c['sex']) for t in REF_TABLES], ['fit', 'merge/data'], db, p)
    if done.done(mk, k, [os.path.join(out, 'body.pkl')]): run.stage(p, 'fit', t0, 'kept: same points, reference and code'); return True
    done.clear(mk)
    with open(out + '.log', 'w') as lg:
        r = subprocess.run([sys.executable, '-m', 'ace.pipeline.fit.step', p, c['sex'], out, '--points', db, '--refs', refs], stdout=lg, stderr=subprocess.STDOUT, env=_env())
    tail = (open(out + '.log', encoding='utf8', errors='ignore').read().strip().splitlines() or [''])[-1]
    if r.returncode == 0: done.mark(mk, k)
    run.stage(p, 'fit', t0, 'rc %d | %s' % (r.returncode, tail[:200]))
    return r.returncode == 0


def person_after(run, p, c):
    res = merge_after(run, p, c)
    if res == 'merged':
        try: page_after(run, p, c)
        except Exception as e: run.stage(p, 'page', time.time(), 'NOT BUILT (the body is finished): %s' % str(e)[:200])
    return res


def take_run(work):
    """one start per work folder: a live start holds RUNNING.pid; a second one is refused (a dead one's file is taken over)."""
    os.makedirs(work, exist_ok=True); f = os.path.join(work, 'RUNNING.pid')
    if os.path.exists(f):
        try: pid = int(open(f).read().strip())
        except ValueError: pid = 0
        if pid and pid != os.getpid() and _alive(pid): raise SystemExit('REFUSED: a start is already running in %s (pid %d)' % (work, pid))
    open(f, 'w').write(str(os.getpid())); return True


def drop_run(work):
    try: os.remove(os.path.join(work, 'RUNNING.pid'))
    except OSError: pass


def _alive(pid):
    try:
        if os.name == 'nt':
            r = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/NH'], capture_output=True, text=True); return str(pid) in r.stdout
        os.kill(pid, 0); return True
    except OSError: return False


def use_model(run, people, folder):
    """--model FOLDER: model.glb + CATALOG.tsv matched by aim become the reference body of this run (counted: in = out); the other reference tables stay."""
    from . import model_slot, whole
    d = os.path.join(run.work, 'refs-model'); os.makedirs(d, exist_ok=True)
    for sex in sorted({c['sex'] for c in people.values()}):
        parts = model_slot.load(folder, sex); n = whole.save(parts, os.path.join(d, 'std_parts-%s.pkl' % sex), parts); run.say('model slot %s: %d parts, by aim, in = out' % (sex, n))
        for k in REF_TABLES[1:]:
            src, dst = os.path.join(run.refs, k % sex), os.path.join(d, k % sex)
            if os.path.exists(src) and not os.path.exists(dst): shutil.copyfile(src, dst)
    run.refs = d


def lock_gate(run, people):
    """the lock: every fault of OLD-FAULTS.tsv must be IN (commit + check passing) or nothing starts."""
    import pickle
    from . import lock
    out = []
    for sex in sorted({c['sex'] for c in people.values()}):
        f = os.path.join(run.refs, 'std_parts-%s.pkl' % sex)
        if not os.path.exists(f): out.append(('reference body %s missing' % sex, f)); continue
        out += lock.verify(pickle.load(open(f, 'rb')), sex, say=run.say)
    return out


def turn_guard_on(opt, people):
    """--guard: the run stands on its own (see ace/guard.py). Writes only inside the copy; reads the copy, the system and the scan folders named here.
    The profile, temp and tool-weight folders are put inside the copy so that nothing asks for the person's own."""
    from .. import guard
    root = settings.repo_root() or os.path.abspath(os.path.join(opt['--work'], '..'))
    os.environ['ACE_GUARD_ROOT'] = root
    os.environ['ACE_GUARD_INPUT'] = os.pathsep.join([c['folder'] for c in people.values()] + [x for x in (opt.get('--model'),) if x] + [x for x in (os.environ.get('ACE_GUARD_INPUT') or '').split(os.pathsep) if x])
    os.environ.update(settings.stand_alone_env(root))
    if not os.path.abspath(opt['--work']).lower().startswith(root.lower()): raise SystemExit('--guard: the work folder %s must lie inside the copy %s' % (opt['--work'], root))
    import tempfile; tempfile.tempdir = os.environ['TEMP']
    os.environ.update(guard.child_env()); guard.install_from_env()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv); opt = {}
    for k in ('--work', '--model', '--refs', '--age', '--height', '--weight', '--closest-db'):
        if k in argv: i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    flags = [a for a in argv if a.startswith('--')]; items = [a for a in argv if not a.startswith('--')]
    if not items or '--work' not in opt: print(__doc__); return 2
    people = parse(items)
    if '--guard' in argv or os.environ.get('ACE_GUARD_ROOT'): turn_guard_on(opt, people)
    vit = {}
    for k in ('age', 'height', 'weight'):
        if '--' + k in opt:
            for part in opt['--' + k].split(','):
                who, _, val = part.rpartition('=')
                if who and who not in people: raise SystemExit('--%s: no person called %s' % (k, who))
                vit.setdefault(who or '*', {})[k] = float(val)
    os.environ['ACE_CLOSEST'] = json.dumps(dict(off=not (DEFAULT_ON or '--closest' in argv) or '--no-closest' in argv, vitals=vit, db=opt.get('--closest-db')))
    run = Run(opt['--work'], opt.get('--refs') or settings.refs_dir())
    if '--model' in opt: use_model(run, people, opt['--model'])
    if '--dry' in flags: return dry(run, people, lock_gate(run, people))
    out = lock_gate(run, people)
    if out: run.say('REFUSED: %d fault(s) of OLD-FAULTS.tsv are still out; nothing starts' % len(out)); return 3
    take_run(run.work)
    run.say('ACE start for %s; work folder %s' % (list(people), run.work))
    if '--merge' not in flags:
        from .trace import run as R
        t0 = time.time()
        R.main([run.work] + ['%s=%s=%s==%s' % (p, c['folder'], os.path.join(run.refs, 'std_parts-%s.pkl' % c['sex']), os.path.join(run.refs, 'parts-%s.tsv' % c['sex'])) for p, c in people.items()] + (['--resume'] if '--resume' in flags else []))
        run.stage('all', 'trace + level 1', t0, 'points.db, body/PERSON/placed.pkl, l1/moves.pkl')
    if '--level1' in flags:        # stop after level 1: the traced points and level 1's own check are what a first test needs
        drop_run(run.work); run.say('ACE start stopped after level 1 (--level1)'); return 0
    res = {}
    ths = [threading.Thread(target=lambda p=p, c=c: res.__setitem__(p, person_after(run, p, c))) for p, c in people.items()]
    [t.start() for t in ths]; [t.join() for t in ths]
    with open(os.path.join(run.work, 'status.tsv'), 'w') as f:
        f.write('person\tresult\n'); [f.write('%s\t%s\n' % (p, res.get(p))) for p in people]
    drop_run(run.work)
    run.say('ACE start finished in %.1f minutes: %s' % ((time.time() - T0) / 60, res))
    return 0 if all(v == 'merged' for v in res.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
