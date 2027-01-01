"""step.py: the fit step of the one run.  python -m ace.pipeline.fit.step PERSON SEX OUT --points points.db --refs REFERENCE_FOLDER
1 bones move whole from the clean reference onto their traced points (joint gaps held); 2 everything soft moves by one smooth motion pinned on those bones;
3 small and thin parts keep their shape; 4 every part is checked: one that fails stays where it is, marked as a placeholder. See sources.tsv."""
import os, sys, pickle, time
import numpy as np
from . import bonefit, carry, checks, covers, body as bd

ROUGH_MAX = 1.3      # a part rougher than this against its reference does not pass
ALONE_MM = 3.0       # how far one part may be moved without its neighbours
TURNED_MAX = 0.05    # nor one with this share of its triangles turned over


def gate(B, D, bones):
    """result check: a rough soft part is evened out where it lies, never moved away from its neighbours; returns {part: status}"""
    lies, turned, rough = B.check(D); status = {n: 'fitted' for n in D}
    for n in D:
        if n not in bones and (rough[n] > ROUGH_MAX or turned[n] > TURNED_MAX):
            def ok(V, n=n):
                _, t, r = bd.geom.check({n: B.ref[n]}, {}, {n: V}); return r[n] <= ROUGH_MAX and t[n] <= TURNED_MAX
            V = carry.smoothed(B, n, D, ok)
            # everything is connected: a part is never corrected away from what it touches. Evening out may move it no further than ALONE_MM; otherwise it stays where the one motion of the whole body put it
            if V is not None and np.linalg.norm(V - D[n], axis=1).max() <= ALONE_MM: D[n] = V
            # a part that still fails after this stays where it is, marked: a placeholder (module header, rule 4)
            _, t, r = bd.geom.check({n: B.ref[n]}, {}, {n: D[n]})
            if r[n] > ROUGH_MAX or t[n] > TURNED_MAX: status[n] = 'placeholder'
    return status


def run(person, sex, out, points, refs, say=print):
    t = time.time(); B = bd.Body(person, sex, refs, points)
    bones, info = bonefit.fit_bones(B, say=say); say('bones %.0f s' % (time.time() - t))
    D, move = carry.carry(B, bones, say=say)
    say('small parts as one piece: %d' % carry.small_parts(B, D, bones)); say('thin parts along their middle line: %d' % carry.thin_parts(B, D, bones, move))
    before = B.check(D)[1:]; kept = {n: D[n].copy() for n in D if covers.is_cover(B, n)}; covers.lay_over(B, D, say=say)      # a covering layer lies outside what it covers
    after = B.check({n: D[n] for n in kept})[1:]
    for n in kept:      # a layer that would fold or go rough stays where the motion of the whole body put it
        if after[0][n] > before[0][n] + 0.05 or after[1][n] > max(ROUGH_MAX, before[1][n] + 0.2): D[n] = kept[n]; say('  layer left as it was: ' + n)
    status = gate(B, D, bones)
    for k, (med, p90) in bonefit.on_scan(B, info, bones).items():
        if med > 8.0:      # a bone that does not lie on its own points is not called fitted
            for n in info['units'][k]: status[n] = 'placeholder'
    lies, turned, rough = B.check(D); say(bd.geom.summary((lies, turned, rough)))
    gaps = bonefit.gaps(B, info, D); say('joint gaps within 2 mm of the reference: %d of %d' % (sum(abs(a - b) <= 2 for _, _, a, b in gaps), len(gaps)))
    os.makedirs(out, exist_ok=True)
    res = checks.all_checks(B, D, gaps)
    for k, (x, y, w) in res.items(): say('check %s: %d of %d (%s)' % (k, x, y, w))
    open(os.path.join(out, 'checks.tsv'), 'w', encoding='utf8').write(checks.table(res))
    with open(os.path.join(out, 'fit-check.tsv'), 'w', encoding='utf8') as f:
        f.write('part\tstatus\trough\tturned\toff_mm\n' + ''.join('%s\t%s\t%.3f\t%.4f\t%s\n' % (n, status[n], rough[n], turned[n], '%.1f' % lies[n] if n in lies else '-') for n in sorted(D)))
    keep = {}
    for R, P in B.outlines: keep.setdefault(R[0], []).append((R, P.astype(np.float32)))      # the scan points stay in the result: the checks judge a measured part on them
    pickle.dump({n: dict(V=D[n], F=B.ref[n][1], status=status[n], fitted=True, scan=keep.get(n)) for n in D}, open(os.path.join(out, 'body-fit.pkl'), 'wb'))
    # THE body of the run: what the page is built from
    scanned = {r for R, P in B.outlines for r in R}
    pickle.dump({n: dict(V=D[n], F=B.ref[n][1], cat=B.cat[n], status='merged' if n in scanned else 'with the body', size='own scan' if n in scanned else 'carried by what it touches') for n in D}, open(os.path.join(out, 'body.pkl'), 'wb'))
    say('%d parts, %d placeholders, %.0f s' % (len(D), sum(v == 'placeholder' for v in status.values()), time.time() - t))
    return status


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv); opt = {}
    for k in ('--points', '--refs'):
        if k in a: i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
    if len(a) != 3 or len(opt) != 2: print(__doc__); return 2
    try:
        run(a[0], a[1].upper(), a[2], opt['--points'], opt['--refs'], say=lambda s: print(s, flush=True))
    except bd.Refused as e:
        print('STOP: %s' % e); return 3
    return 0


if __name__ == '__main__': sys.exit(main())
