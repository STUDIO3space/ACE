# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""The guard: a Python audit hook that REFUSES every file the run has no business with, and prints the refused path.

A stand-alone copy of ACE must run on what it holds itself. With the guard on, a file may be

  * READ  inside the copy, inside the system (Windows, Program Files, ProgramData, the folders of the running Python, the installed fonts of the user), or inside an
          INPUT folder named for this run (the scans, read only);
  * WRITTEN only inside the copy (its work folders and its own temp folder).

Everything else is refused: the path is printed (`GUARD REFUSED read|write PATH (event)`), added once to GUARD-REFUSED.log in the
copy, and a PermissionError is raised. A refused path is a missing piece of the package: it goes into the package (a setting that
puts the folder inside the copy, a file the copy should hold), never into an exception list here.

Switched on by the environment, so it follows every child Python process (the tracing tools too, any Python, any version):
  ACE_GUARD_ROOT    the folder of the copy (required: this is what turns the guard on)
  ACE_GUARD_INPUT   input folders (os.pathsep separated), read only
  ACE_GUARD_LOG     the log file (default ROOT/GUARD-REFUSED.log)
  ACE_GUARD_EXTRA   more folders, read only (os.pathsep separated), named on purpose; none by default
Children that are not Python (a compiled tool) cannot be watched by an audit hook: their executable and their working folder are checked
at the moment they are started, nothing more. The guard guards file names, it is not a sandbox against hostile code.

Standard library only (it runs inside the Python 3.11 of the MuscleMap environment too)."""
import os, sys

_ON = [False]
_CACHE = {}
_SEEN = set()


def _norm(p):
    if isinstance(p, (bytes, bytearray)): p = os.fsdecode(p)
    p = os.fspath(p)
    if p.startswith('\\\\?\\') and not p.startswith('\\\\?\\UNC'): p = p[4:]
    return os.path.normcase(os.path.abspath(p))


def _roots(names):
    out = []
    for v in names:
        if v: out.append(_norm(v))
    return out


def _under(p, roots):
    for r in roots:
        if p == r or p.startswith(r.rstrip('\\/') + os.sep): return True
    return False


def _system_roots():
    envs = ('SystemRoot', 'windir', 'ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432', 'ProgramData')
    r = [os.environ.get(k) for k in envs] if os.name == 'nt' else ['/usr', '/lib', '/lib64', '/bin', '/sbin', '/etc', '/opt', '/proc', '/sys', '/dev', '/System', '/Library', '/private/etc', '/Applications']
    r += [sys.prefix, sys.exec_prefix, sys.base_prefix, sys.base_exec_prefix]
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'): r.append(os.path.join(os.environ['LOCALAPPDATA'], 'Microsoft', 'Windows', 'Fonts'))      # installed fonts of the user: the drawing library lists them (24 refused reads in the first test run)
    return _roots(r)


def _is_device(p):
    b = os.path.basename(p).lower().split('.')[0]
    return p.startswith('\\\\.\\') or p.startswith('//./') or b in ('nul', 'con', 'prn', 'aux', 'conin$', 'conout$') or (os.name != 'nt' and p in ('/dev/null', '/dev/urandom', '/dev/random', '/dev/tty'))


def install(root=None, inputs=(), extra=(), log=None, say=None):
    """turn the guard on in this process (cannot be turned off again)"""
    if _ON[0]: return
    root = _norm(root or os.environ['ACE_GUARD_ROOT'])
    sysr = _system_roots()
    inp = _roots(list(inputs)); ext = _roots(list(extra))
    log = log or os.environ.get('ACE_GUARD_LOG') or os.path.join(root, 'GUARD-REFUSED.log')
    say = say or (lambda m: print(m, file=sys.stderr, flush=True))
    read_roots = [root] + sysr + inp + ext

    def refuse(kind, p, ev):
        key = (kind, p)
        if key not in _SEEN:
            _SEEN.add(key); say('GUARD REFUSED %s %s (%s)' % (kind, p, ev))
            try:
                with open(log, 'a', encoding='utf8') as f: f.write('%s\t%s\t%s\tpid %d\n' % (kind, p, ev, os.getpid()))
            except OSError: pass
        raise PermissionError(13, 'ACE guard refused %s of a path outside the copy, the system and the inputs' % kind, p)

    def check(kind, p, ev):
        if isinstance(p, int) or p is None: return
        try: n = _norm(p)
        except (TypeError, ValueError): return
        k = (kind, n); v = _CACHE.get(k)
        if v is None:
            if _is_device(n): v = True
            elif kind == 'write': v = _under(n, [root])
            else: v = _under(n, read_roots)
            _CACHE[k] = v
        if not v: refuse(kind, n, ev)

    WRITE_CHARS = set('wax+')

    def hook(ev, a):
        try:
            if ev == 'open':
                path, mode, flags = a
                if isinstance(path, int): return
                w = (bool(WRITE_CHARS & set(mode)) if isinstance(mode, str) and mode else bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC)) if isinstance(flags, int) else False)
                check('write' if w else 'read', path, ev)
            elif ev in ('os.listdir', 'os.scandir', 'os.chdir'): check('read', a[0], ev)
            elif ev in ('os.mkdir', 'os.remove', 'os.rmdir', 'os.chmod', 'os.truncate', 'os.utime', 'os.chown', 'shutil.rmtree', 'os.makedirs'): check('write', a[0], ev)
            elif ev in ('os.rename', 'shutil.move', 'os.symlink', 'os.link'): check('write', a[0], ev) if ev != 'os.symlink' else None; check('write', a[1], ev)
            elif ev in ('shutil.copyfile', 'shutil.copy', 'shutil.copy2', 'shutil.copytree', 'shutil.copymode', 'shutil.copystat'): check('read', a[0], ev); check('write', a[1], ev)
            elif ev == 'subprocess.Popen':
                exe, args, cwd = a[0], a[1], a[2]
                if exe: check('read', exe, ev)
                if cwd: check('read', cwd, ev)
            elif ev == 'os.startfile': check('read', a[0], ev)
        except PermissionError: raise
        except Exception: pass          # the guard never breaks a run by its own mistake, only by a refusal

    sys.addaudithook(hook)
    _ON[0] = True
    os.environ['ACE_GUARD_ROOT'] = root


def install_from_env():
    if os.environ.get('ACE_GUARD_ROOT') and not _ON[0]:
        sp = os.pathsep
        install(os.environ['ACE_GUARD_ROOT'], (os.environ.get('ACE_GUARD_INPUT') or '').split(sp), (os.environ.get('ACE_GUARD_EXTRA') or '').split(sp))
        return True
    return False


def child_env(env=None, boot=None):
    """the environment a child process must get so that its Python is guarded too (PYTHONPATH gets the folder with sitecustomize.py first)"""
    env = dict(os.environ if env is None else env)
    boot = boot or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'guardboot')
    pp = [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p and os.path.normcase(p) != os.path.normcase(boot)]
    env['PYTHONPATH'] = os.pathsep.join([boot] + pp)
    return env
