# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""connect_ceres.py : the bones of the connection step solved by Ceres (pyceres, open license: pyceres Apache-2.0, Ceres BSD-3-Clause), after a test:
on the same saved spines and shoulders it held better than solve_connect (fewer pairs off >3 mm, a lower worst gap, bones closer to their own points). Needs pyceres in the python that runs ace.pipeline.merge.l2 (optional import: HAVE tells).
A hard part is 6 unknowns (move, turn about its centre, exact turn, no small-angle), a GROUP is one set of 6 for all its hard members. Terms: every pair of places keeps its reference distance (along the line
between them; below 0.5 mm: together), the part's own points hold it (point to plane, from `hold`), and weak springs hold move and turn. Soft parts are NOT solved here: solve_ceres_connect solves the bones,
then lets connect.solve_connect (soft parts stretch between their neighbors) solve the soft parts around them. The scan limit acts inside, through connect.solve_limited (solver=solve_ceres_connect)."""
import time
import numpy as np
from . import connect as cn

LOG = print      # a line per stage with its seconds (l2 sets it to its say)

try:
    import pyceres
    HAVE = True
except Exception:                                              # not in this python: l2 stops with a clear line, never falls back silently
    pyceres = None; HAVE = False


def _R(th): return cn.rot(th)


def hold_points(Bs, ws, m_, k=10, keep=60, seed=1):
    """what holds a part on its own points, for Ceres: (P, N, w, tspring). P points of the scan on its surface, N their local surface directions, w per point so that sum w^2 = m_ (the strength of its hold, as in K6),
    tspring the weak spring on its move (the .02 of K6)."""
    Bs = np.asarray(Bs, float); ws = np.asarray(ws, float); sel = np.random.default_rng(seed).choice(len(Bs), min(keep, len(Bs)), False); P = Bs[sel]; w = ws[sel]
    kk = min(k, len(Bs)); nb = cn.cKDTree(Bs).query(P, k=kk)[1]; Pn = Bs[nb] - Bs[nb].mean(1, keepdims=True); N = np.linalg.eigh(np.einsum('nki,nkj->nij', Pn, Pn))[1][:, :, 0]
    return P, N, np.sqrt(m_ * w / max(w.sum(), 1e-9)), float(np.sqrt(m_ * .02))


def _jr(th):
    """right Jacobian of the turn vector th: d R(th) w = -R [w]x Jr(th) dth"""
    a = float(np.linalg.norm(th)); K = cn.skew(th)
    if a < 1e-8: return np.eye(3) - .5 * K
    return np.eye(3) - (1 - np.cos(a)) / a ** 2 * K + (a - np.sin(a)) / a ** 3 * K @ K


def _move(X, c, p):
    """points X turned by p[3:] about c and moved by p[:3]: the moved points (k, 3) and the derivative of each by (move, turn): (k, 3, 6), analytic"""
    Rm = _R(p[3:]); W = X - c; Q = W @ Rm.T + c + p[:3]; J = np.zeros((len(X), 3, 6)); J[:, :, :3] = np.eye(3)
    Sk = np.zeros((len(X), 3, 3)); Sk[:, 0, 1] = -W[:, 2]; Sk[:, 0, 2] = W[:, 1]; Sk[:, 1, 0] = W[:, 2]; Sk[:, 1, 2] = -W[:, 0]; Sk[:, 2, 0] = -W[:, 1]; Sk[:, 2, 1] = W[:, 0]
    J[:, :, 3:] = -np.einsum('ij,njk,kl->nil', Rm, Sk, _jr(p[3:])); return Q, J


if HAVE:
    class PairCost(pyceres.CostFunction):
        """the places of ONE pair of parts in one residual block; derivatives analytic (numpy per block)"""
        def __init__(s, ends, rd, wq):
            super().__init__(); s.ends = ends; s.rd = rd; s.wq = wq; s.free = [e for e in ends if e['free']]
            d = ends[1]['X'] - ends[0]['X']; s.cur = np.linalg.norm(d, axis=1); s.u = d / np.maximum(s.cur, 1e-9)[:, None]; s.line = (rd >= .5) & (s.cur >= .5)
            s.nr = int(s.line.sum() + 3 * (~s.line).sum()); s.set_num_residuals(s.nr); s.set_parameter_block_sizes([6] * len(s.free))
        def Evaluate(s, params, residuals, jacobians):
            ps = [np.array(p) for p in params]; pts = []; Js = []; j = 0
            for e in s.ends:
                if e['free']: Q, J = _move(e['X'], e['c'], ps[j]); j += 1; pts.append(Q); Js.append(J)
                else: pts.append(e['X']); Js.append(None)
            v = pts[1] - pts[0]; n = np.maximum(np.linalg.norm(v, axis=1), 1e-12); L = s.line; w = s.wq
            residuals[:] = np.concatenate([w * (n[L] - s.rd[L]), (w * (v[~L] - s.rd[~L][:, None] * s.u[~L])).ravel()])
            if jacobians is not None:
                uc = v / n[:, None]; b = 0
                for e, J, sg in ((s.ends[0], Js[0], -1.), (s.ends[1], Js[1], 1.)):
                    if not e['free']: continue
                    if jacobians[b] is not None:
                        Jl = w * sg * np.einsum('ni,nij->nj', uc[L], J[L]); Jp = (w * sg * J[~L]).reshape(-1, 6); jacobians[b][:] = np.concatenate([Jl, Jp]).ravel()
                    b += 1
            return True

    class HoldCost(pyceres.CostFunction):
        def __init__(s, c, P, N, w, tspring):
            super().__init__(); s.c, s.P, s.N, s.w, s.ts = c, P, N, w, tspring; s.set_num_residuals(len(P) + 3); s.set_parameter_block_sizes([6])
        def Evaluate(s, params, residuals, jacobians):
            p = np.array(params[0]); Q, J = _move(s.P, s.c, p); residuals[:] = np.concatenate([s.w * np.einsum('ij,ij->i', s.N, Q - s.P), s.ts * p[:3]])
            if jacobians is not None and jacobians[0] is not None:
                Jh = s.w[:, None] * np.einsum('ni,nij->nj', s.N, J); Js = np.hstack([s.ts * np.eye(3), np.zeros((3, 3))]); jacobians[0][:] = np.vstack([Jh, Js]).ravel()
            return True

    class SpringCost(pyceres.CostFunction):
        def __init__(s, wt, wr):
            super().__init__(); s.w = np.array([wt] * 3 + [wr] * 3); s.set_num_residuals(6); s.set_parameter_block_sizes([6])
        def Evaluate(s, params, residuals, jacobians):
            residuals[:] = s.w * np.array(params[0])
            if jacobians is not None and jacobians[0] is not None: jacobians[0][:] = np.diag(s.w).ravel()
            return True


def solve_bones(pairs, hc, centre, groups=None, hold=None, done=None, mult=None, c0=20.0, npt=6, hold_t=.05, hold_r=.5, max_iter=25):
    """the hard parts of `pairs` (a pair counts when both its parts are hard) solved at once by Ceres. hold {part: (P, N, w, tspring)} from hold_points; done {part: Field} parts already done (they only hold);
    mult {unit: factor} stronger hold; groups {part: group}. Returns {part: Field} for every hard part solved (every member of a group gets the same move and turn)."""
    if not HAVE: raise RuntimeError('pyceres is not installed in this python')
    groups = groups or {}; hold = hold or {}; done = done or {}; mult = mult or {}; uk = lambda n: cn.unit_key(n, hc, groups)
    hp = [(i, p) for i, p in enumerate(pairs) if hc[p[0]] and hc[p[1]]]; units = {}
    for i, (a, c, Pa, Pc, rd) in hp:
        for n in (a, c):
            if n not in done: units.setdefault(uk(n), set()).add(n)
    members = {}
    for n in hc:
        if hc[n] and n in groups: members.setdefault(('g', groups[n]), []).append(n)
    cen = {}
    for u in units:
        ms = [n for n in members[u] if n in centre] if isinstance(u, tuple) else [u]; cen[u] = np.mean([centre[n] for n in ms], 0)
    if not units: return {}
    x_ = {u: np.zeros(6) for u in units}; prob = pyceres.Problem(); keep = []      # every cost object lives until pyceres.solve has returned (a freed one crashed Ceres)
    for u in units: prob.add_parameter_block(x_[u], 6)
    r2 = {u: [] for u in units}
    for i, (a, c, Pa, Pc, rd) in hp:
        ua, uc = uk(a), uk(c)
        if ua == uc and isinstance(ua, tuple): continue                                                      # two members of one group do not move against each other
        sel = np.linspace(0, len(Pa) - 1, min(npt, len(Pa))).astype(int); wq = np.sqrt(c0 / len(sel)); ends = []; blocks = []
        for n, u, P in ((a, ua, Pa), (c, uc, Pc)):
            X = P[sel]
            if n in done: ends.append(dict(free=False, X=X + done[n].at(X), c=None))
            else: ends.append(dict(free=True, X=X, c=cen[u])); blocks.append(x_[u]); r2[u].append(X)
        if not blocks: continue      # both parts done: nothing to solve (a residual block without a parameter block crashed Ceres)
        pc = PairCost(ends, rd[sel], wq); keep.append((pc, ends, sel)); prob.add_residual_block(pc, None, blocks)
    for u in units:
        mu = float(mult.get(u, 1.0)); sm = np.sqrt(mu); pts = np.vstack(r2[u]) if r2[u] else cen[u][None]
        rr = max(float(np.mean(np.sum((pts - cen[u]) ** 2, 1))), 100.)
        sc = SpringCost(np.sqrt(c0 * hold_t * mu), np.sqrt(c0 * hold_r * rr * mu)); keep.append(sc); prob.add_residual_block(sc, None, [x_[u]])
        for n in (members[u] if isinstance(u, tuple) else [u]):
            if n in hold and n not in done:
                P, N, w, ts = hold[n]; hcst = HoldCost(cen[u], P, N, w * sm, ts * sm); keep.append((hcst, P, N, w)); prob.add_residual_block(hcst, None, [x_[u]])
    opt = pyceres.SolverOptions(); opt.linear_solver_type = pyceres.LinearSolverType.SPARSE_NORMAL_CHOLESKY; opt.max_num_iterations = max_iter; opt.num_threads = 1; opt.minimizer_progress_to_stdout = False
    S = pyceres.SolverSummary(); pyceres.solve(opt, prob, S); out = {}
    for u in units:
        for n in (members[u] if isinstance(u, tuple) else [u]): out[n] = cn.Field(True, cen=cen[u], t=x_[u][:3].copy(), th=x_[u][3:].copy())
    del prob; keep.clear()
    return out


def solve_ceres_connect(pairs, hc, centre, stages, K6=None, K3=None, hold=None, done=None, groups=None, mult=None, **kw):
    """same call as connect.solve_connect (so connect.solve_limited can take it as its solver): the bones by Ceres, then the soft parts by connect.solve_connect around them (they stretch between their neighbors)."""
    kb = {k: kw[k] for k in ('c0', 'npt', 'hold_t', 'hold_r') if k in kw}
    t0 = time.time(); B = solve_bones(pairs, hc, centre, groups=groups, hold=hold, done=done, mult=mult, **kb); t1 = time.time()
    Sx = cn.solve_connect(pairs, hc, centre, stages, K6={}, K3=K3, done={**(done or {}), **B}, groups=groups, mult=mult, **kw)
    LOG('    solve: bones by Ceres %d parts %.1f s, soft parts %d parts %.1f s (%d pairs)' % (len(B), t1 - t0, len(Sx), time.time() - t1, len(pairs)))
    return {**B, **Sx}


def solve_ordered(pairs, hc, centre, stages, measures, K6=None, K3=None, groups=None, boost=2.0, rounds=3, hold=None, **kw):
    """the order of the connection step: 1. BONES ALONE in their own limit loop (measures whose members are all hard) until none is over;
    2. the SOFT parts ONCE around the finished bones; 3. soft measures still over their limit: fit_limit takes their share directly (no boost loop), those are fixed, then ONE
    last soft solve around them. At most two soft solves. Returns (F, info) like connect.solve_limited."""
    kb = {k: kw[k] for k in ('c0', 'npt', 'hold_t', 'hold_r') if k in kw}; t0 = time.time()
    bone_m = [(mem, ex) for mem, ex in measures if all(hc.get(n) for n in mem)]; soft_m = [(mem, ex) for mem, ex in measures if not all(hc.get(n) for n in mem)]
    def bsolver(pairs, hc, centre, stages, K6=None, K3=None, done=None, groups=None, mult=None, **k):
        return solve_bones(pairs, hc, centre, groups=groups, hold=hold, done=done, mult=mult, **kb)
    B, binfo = cn.solve_limited(pairs, hc, centre, stages, bone_m, K6, K3, groups=groups, boost=boost, rounds=rounds, solver=bsolver, **kw)
    t1 = time.time(); LOG('    bones alone: %d parts, %d loops of solve, %.1f s' % (len(B), binfo['solves'], t1 - t0))
    Sx = cn.solve_connect(pairs, hc, centre, stages, K6={}, K3=K3, done=dict(B), groups=groups, **{k: v for k, v in kw.items() if k not in ('c0', 'npt')}); F = {**B, **Sx}
    t2 = time.time(); over = [(mem, ex) for mem, ex in soft_m if any(n in Sx for n in mem) and ex(F) > 1e-9]
    LOG('    soft parts once: %d parts %.1f s, %d of %d soft measures over' % (len(Sx), t2 - t1, len(over), len(soft_m))); held = list(binfo['held'])
    if over:
        F2, fx, out = cn.fit_limit(F, over, hc, groups, fixed=dict(B)); fixed = {n: F2[n] for n in fx if n not in B}; held += out
        if fixed:      # only the soft parts that touch a fixed one are solved again, the rest stay as they were
            aff = set(); [aff.update((a, c)) for a, c, *_ in pairs if a in fixed or c in fixed]; aff -= set(fixed) | set(B)
            pairs2 = [p for p in pairs if p[0] in aff or p[1] in aff]; rest = {n: F[n] for n in Sx if n not in aff and n not in fixed}
            Sy = cn.solve_connect(pairs2, hc, centre, stages, K6={}, K3=K3, done={**B, **fixed, **rest}, groups=groups, **{k: v for k, v in kw.items() if k not in ('c0', 'npt')}); F = {**B, **rest, **Sy, **fixed}
            LOG('    soft parts again around %d fixed ones: %.1f s' % (len(fixed), time.time() - t2))
    # last check (rerun 2): the soft solve around the fixed parts moved their neighbors again; a soft measure still over takes its share by fit_limit (no solve after it), so none is over at the end
    over2 = [(mem, ex) for mem, ex in soft_m if any(n in F for n in mem) and ex(F) > 1e-9]
    if over2:
        F3, fx3, out3 = cn.fit_limit(F, over2, hc, groups, fixed=set(B)); F = F3; held += out3
        LOG('    last check: %d soft measures over after the second solve, share fitted' % len(over2))
    return F, dict(solves=binfo['solves'] + 1, boosted=binfo['boosted'], held=held)
