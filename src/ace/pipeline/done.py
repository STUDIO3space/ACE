# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
"""A stage that already ran on the same inputs is not run again (restart). The marker holds one fingerprint of everything the stage reads: the person's rows of the points database,
the input files, the stage's own code and data files, and its settings (environment). Any change there, or a missing output, runs the stage again."""
import hashlib, os, pathlib, sqlite3

HERE = pathlib.Path(__file__).resolve().parent
ENV = ('L2_', 'CN_', 'ACE_CLOSEST')


def key(files=(), code=(), db=None, person=None):
    h = hashlib.sha256()
    def add(x): b = x if isinstance(x, bytes) else str(x).encode('utf8'); h.update(b'%d:' % len(b)); h.update(b)
    for f in files:
        add(os.path.basename(f))
        with open(f, 'rb') as s:
            for block in iter(lambda: s.read(1 << 20), b''): add(block)
    for c in code:                      # a file or a folder of the pipeline
        p = HERE / c
        for f in sorted(p.rglob('*')) if p.is_dir() else [p]:
            if f.is_file() and f.suffix in ('.py', '.blk', '.tsv', '.json'): add(f.relative_to(HERE).as_posix()); add(f.read_bytes().replace(b'\r\n', b'\n'))
    add(sorted((k, v) for k, v in os.environ.items() if k.startswith(ENV)))
    if db:
        c = sqlite3.connect(db, timeout=120)
        try:
            for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
                cols = [r[1] for r in c.execute('PRAGMA table_info("%s")' % t)]
                if 'person' not in cols: continue
                add(t)
                for row in c.execute('SELECT * FROM "%s" WHERE person=? ORDER BY %s' % (t, ','.join(str(i + 1) for i in range(len(cols)))), (person,)): add(repr(row))
        finally: c.close()
    return h.hexdigest()


def done(marker, k, outputs):
    try: return open(marker).read() == k and all(os.path.exists(o) for o in outputs)
    except OSError: return False


def clear(marker):
    if os.path.exists(marker): os.remove(marker)


def mark(marker, k):
    with open(marker + '.tmp', 'w') as f: f.write(k)
    os.replace(marker + '.tmp', marker)
