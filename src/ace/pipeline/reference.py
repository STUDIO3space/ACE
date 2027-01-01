# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""ace reference: the reference body tables the merge needs, made on your computer, for M and F.

    ace reference [--sex M|F] [--out DIR] [--from-std M=FILE F=FILE] [--no-build]

In:  the anatomical body reference per sex, std_parts (made from the downloads in MATERIALS.md by `ace materials build reference`;
     this command runs that build itself when it is not there yet and the downloads are).
Out: DIR (default settings.refs_dir()) gets, for each sex SEX:
     std_parts-SEX.pkl  the body reference (copied in)
     contacts-SEX.pkl   {(a, b): dict(n, Pa, Pb, gap)}  pairs of parts that touch, with contact places on each
     encl-SEX.pkl       {inner: [(outer, share)]}       which part lies inside which (share of its surface inside, at least ENCL)
     mirror-SEX.pkl     {part: partner}                 left-right partner found by geometry only
     parts-SEX.tsv      aim, name, category, system, family of EVERY part, from merge/data/families.tsv (patterns, no part list in code)
The methods and numbers are those of the tables the original merge was run with.
Same input, same tables for contacts, mirror and parts: the random surface points are seeded by the part's number.
encl is the exception: its inside test shoots rays (trimesh, with embree when installed), and for a part lying on the surface of another the
ray tracer answers differently from run to run (a few of 100 enclosed parts; KNOWN-ISSUES 26)."""
import os, pickle, re, shutil, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FAMILIES = os.path.join(HERE, 'merge', 'data', 'families.tsv')
TOUCH, ENCL, NMIN = 3.0, 0.85, 8         # mm that count as touching, share inside that counts as enclosed, fewest distinct points of a contact


def _rows(std):
    return [q for q in std if q['V'] is not None and len(q['V']) and len(q['F'])]


def _surface(V, F, n, seed):
    t = V[F]; a = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    if a.sum() <= 0: return V
    r = np.random.default_rng(seed); t = t[r.choice(len(F), n, p=a / a.sum())]; u, v = r.random((2, n, 1)); o = u + v > 1; u, v = np.where(o, 1 - u, u), np.where(o, 1 - v, v)
    return t[:, 0] + u * (t[:, 1] - t[:, 0]) + v * (t[:, 2] - t[:, 0])


def contacts_encl(std, say=print):
    """-> (contacts, encl) from the std_parts list"""
    from scipy.spatial import cKDTree
    rows = _rows(std); names = [q['name'].strip().lower() for q in rows]; t0 = time.time(); P = []; L = []; S = {}
    for k, q in enumerate(rows):
        V = np.asarray(q['V'], float); F = np.asarray(q['F'], int); t = V[F]
        area = .5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum()
        s = _surface(V, F, int(np.clip(area / 1.5, 150, 15000)), k); S[k] = s; P.append(s); L += [k] * len(s)
    P = np.vstack(P); L = np.array(L); tree = cKDTree(P); pr = tree.query_pairs(TOUCH, output_type='ndarray'); pr = pr[L[pr[:, 0]] != L[pr[:, 1]]]
    say('points %d, close pairs %d, %.0f s' % (len(P), len(pr), time.time() - t0))
    la, lb = L[pr[:, 0]], L[pr[:, 1]]; sw = la > lb; pa = np.where(sw, pr[:, 1], pr[:, 0]); pb = np.where(sw, pr[:, 0], pr[:, 1]); la, lb = np.minimum(la, lb), np.maximum(la, lb)
    key = la.astype(np.int64) * 100000 + lb; o = np.argsort(key); key, pa, pb = key[o], pa[o], pb[o]; u, st = np.unique(key, return_index=True); st = list(st) + [len(key)]
    con = {}
    for j, kk in enumerate(u):
        a, b = divmod(int(kk), 100000); i, jj = pa[st[j]:st[j + 1]], pb[st[j]:st[j + 1]]
        if len(np.unique(i)) < NMIN or len(np.unique(jj)) < NMIN: continue
        d = np.linalg.norm(P[i] - P[jj], axis=1); sel = np.argsort(d)[:max(NMIN, len(d) // 2)]; i, jj = i[sel], jj[sel]
        m = (P[i] + P[jj]) / 2; ch = [0]; dd = np.linalg.norm(m - m[0], axis=1)
        for _ in range(min(11, len(m) - 1)): c = int(dd.argmax()); ch.append(c); dd = np.minimum(dd, np.linalg.norm(m - m[c], axis=1))
        con[(names[a], names[b])] = dict(n=int(len(np.unique(i))), Pa=P[i][ch], Pb=P[jj][ch], gap=float(np.median(d)))
    say('touching pairs %d, %.0f s' % (len(con), time.time() - t0))
    import trimesh
    lo = np.array([np.asarray(q['V']).min(0) for q in rows]); hi = np.array([np.asarray(q['V']).max(0) for q in rows]); vol = np.prod(hi - lo, axis=1); enc = {}
    for a in np.argsort(-vol):
        cand = np.where(((lo >= lo[a] - 2) & (hi <= hi[a] + 2)).all(1) & (vol < .8 * vol[a]))[0]
        if not len(cand) or len(rows[a]['F']) < 20: continue
        m = trimesh.Trimesh(np.asarray(rows[a]['V'], float), np.asarray(rows[a]['F'], int), process=False)
        for c in cand:
            try: sh = float(m.ray.contains_points(S[c][:60]).mean())
            except Exception: continue
            if sh >= ENCL: enc.setdefault(names[c], []).append((names[a], sh))
    say('enclosed parts %d, %.0f s' % (len(enc), time.time() - t0))
    return con, enc


def mirror(std):
    """{part: partner}: reflect the part centres across the body's middle plane (the axis with most matches); a pair needs both ways."""
    from scipy.spatial import cKDTree
    rows = _rows(std); nm = [q['name'].strip().lower() for q in rows]; V = [np.asarray(q['V'], float) for q in rows]
    c = np.array([v.mean(0) for v in V]); e = np.array([np.ptp(v, 0) for v in V]); x0 = np.median(c, 0); tree = cKDTree(c); best = None
    for ax in range(3):
        r = c.copy(); r[:, ax] = 2 * x0[ax] - r[:, ax]; ok = []
        for a in range(len(c)):
            for dd, j in zip(*tree.query(r[a], k=3)):
                if j != a and dd < 6 and abs(c[a, ax] - x0[ax]) > 3 and np.all(np.abs(e[a] - e[j]) <= .2 * e[a] + 4): ok.append((a, j)); break
        if best is None or len(ok) > len(best[1]): best = (ax, ok)
    both = set(best[1])
    return {nm[a]: nm[j] for a, j in best[1] if (j, a) in both}


def parts_table(std, families=FAMILIES):
    """the text of parts-SEX.tsv: every part, its system and family, read from the pattern table (first match inside its category wins)"""
    pat = [l.rstrip('\n').split('\t') for l in open(families, encoding='utf8') if l.strip() and not l.startswith('#')]
    pat = [(c, re.compile(r), s, f) for c, r, s, f in pat]; out = ['aim\tname\tcategory\tsystem\tfamily']
    for q in sorted(std, key=lambda q: -q['id']):          # the newest number first, as the tables the merge was run with
        nm = q['name'].strip().lower(); hit = next(((s, f) for c, r, s, f in pat if c == q['cat'] and r.search(nm)), None)
        if hit is None: raise SystemExit('no family for reference part %s (category %s): add a row to %s' % (nm, q['cat'], families))
        out.append('%s\t%s\t%s\t%s\t%s' % (q['id'], nm, q['cat'], *hit))
    return '\n'.join(out) + '\n'


def follow(con, old, new):
    """the contact places of every touching pair, carried with the parts when the reference takes the person's proportions (old and new: the same parts, same points in the same order)"""
    from scipy.spatial import cKDTree
    a = {q['name'].strip().lower(): np.asarray(q['V'], float) for q in _rows(old)}; b = {q['name'].strip().lower(): np.asarray(q['V'], float) for q in _rows(new)}; T = {}
    def go(n, P):
        P = np.asarray(P, float)
        if n not in b or len(a[n]) != len(b[n]): raise ValueError('reference part %s is not the same mesh in both' % n)
        if n not in T: T[n] = cKDTree(a[n])
        d, j = T[n].query(P, k=min(4, len(a[n]))); d, j = d.reshape(len(P), -1), j.reshape(len(P), -1); w = 1 / (d + .1); w /= w.sum(1)[:, None]
        return P + ((b[n] - a[n])[j] * w[:, :, None]).sum(1)
    return {(x, y): dict(d, Pa=go(x, d['Pa']), Pb=go(y, d['Pb'])) for (x, y), d in con.items()}


def make(sex, std, out, say=print):
    """write the four tables of one sex next to its std_parts (std is the loaded list)"""
    os.makedirs(out, exist_ok=True)
    con, enc = contacts_encl(std, say); mir = mirror(std)
    for k, v in (('contacts-%s.pkl', con), ('encl-%s.pkl', enc), ('mirror-%s.pkl', mir)):
        with open(os.path.join(out, (k % sex) + '.tmp'), 'wb') as f: pickle.dump(v, f, protocol=4)
        os.replace(os.path.join(out, (k % sex) + '.tmp'), os.path.join(out, k % sex))
    with open(os.path.join(out, 'parts-%s.tsv' % sex), 'w', encoding='utf8', newline='\n') as f: f.write(parts_table(std))
    say('%s: %d contacts, %d enclosed, %d mirror partners, %d parts' % (sex, len(con), len(enc), len(mir), len(std)))


def std_file(sex, out, given):
    """where std_parts of this sex is: given on the command line, already in OUT, or built from the downloads (male: reference/std_parts.pkl, female: reference/female/std_parts.pkl)"""
    if given.get(sex): return given[sex]
    mine = os.path.join(out, 'std_parts-%s.pkl' % sex)
    if os.path.isfile(mine): return mine
    from . import settings
    built = os.path.join(settings.materials(), 'built', 'reference', *(('female',) if sex == 'F' else ()), 'std_parts.pkl')
    return built if os.path.isfile(built) else None


def main(argv=None, say=print):
    argv = list(sys.argv[1:] if argv is None else argv); from . import settings
    opt = {'--sex': 'MF', '--out': settings.refs_dir()}; given = {}; build = True
    while argv:
        a = argv.pop(0)
        if a == '--no-build': build = False
        elif a == '--from-std':
            while argv and '=' in argv[0] and not argv[0].startswith('--'):
                s, f = argv.pop(0).split('=', 1); given[s.upper()] = os.path.abspath(f)
        elif a in opt and argv: opt[a] = argv.pop(0)
        else: raise SystemExit('usage: ace reference [--sex M|F] [--out DIR] [--from-std M=FILE F=FILE] [--no-build]')
    sexes = [s for s in 'MF' if s in opt['--sex'].upper()]; out = os.path.abspath(opt['--out']); bad = 0
    if build and not all(std_file(s, out, given) for s in sexes):
        from .. import refbuild
        say('std_parts not found for every sex: building from the downloads (ace materials build reference)')
        refbuild.build(None, say)
    for s in sexes:
        f = std_file(s, out, given)
        if not f:
            say('%s: no std_parts. Get the downloads in MATERIALS.md (ace materials get z-anatomy --yes; for F also hra-female), then run again.' % s); bad += 1; continue
        with open(f, 'rb') as fh: std = pickle.load(fh)          # our own file, made by ace materials build reference
        dst = os.path.join(out, 'std_parts-%s.pkl' % s); os.makedirs(out, exist_ok=True)
        if os.path.abspath(f) != os.path.abspath(dst): shutil.copyfile(f, dst + '.tmp'); os.replace(dst + '.tmp', dst)
        from . import norms
        if norms.apply(std, s, say):
            with open(dst + '.tmp', 'wb') as fh: pickle.dump(std, fh, protocol=4)
            os.replace(dst + '.tmp', dst)
        make(s, std, out, say)
    return 2 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
