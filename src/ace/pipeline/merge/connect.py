# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""connect.py : the connection step and the shape rules of l2 as small pure functions (numbers in, numbers out, no body, no file).
The rules: a bone is one move, one turn, one size; a connection turns and moves a bone but never bends it; a soft part between two others stretches;
neighbors in a row are solved together; the push-out and the connections repeat until neither gets worse; a cut muscle goes on as the reference to its attachment.
l2 calls these (cn.NAME)."""
import math
import time
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree


def skew(v): return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0.]])


def rot(th):
    """rotation matrix of the turn vector th (Rodrigues)"""
    a = np.linalg.norm(th)
    if a < 1e-12: return np.eye(3)
    k = skew(th / a); return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k


def rigid_move(P, c, t, th):
    """points P turned by th about c, then moved by t: the whole of a hard part moves like this and nothing else"""
    return (np.asarray(P, float) - c) @ rot(th).T + c + t


# ---- 1. a hard part is one move, one turn, one size, then at most a smooth change of its own points -----------------
def adjacency(F, n):
    """sparse vertex neighbor matrix of a mesh"""
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    return ((A + A.T) > 0).astype(float)


def shape_enforce(V, E, F, tol, iters=3):
    """V = what the points and the finish made, E = the rigid fit (one turn, one move, the family's size) of the reference to it. Returns E + the smooth change
    of V from E, cut to at most `tol` mm (tol: one number or one per vertex). The result is always within tol of a rigid fit: the rule is enforced, not only checked."""
    V = np.asarray(V, float); E = np.asarray(E, float); D = V - E; A = adjacency(np.asarray(F), len(V)); deg = np.asarray(A.sum(1)).ravel()[:, None]
    for _ in range(iters): D = (D + A @ D) / (1 + deg)                     # smooth: neighbors share their change
    tol = np.broadcast_to(np.asarray(tol, float), (len(V),))[:, None]; n = np.linalg.norm(D, axis=1)[:, None]
    return E + D * np.minimum(1.0, tol / np.maximum(n, 1e-9))


def smooth_w(x):
    """0 to 1 smooth step"""
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def tol_along(w, tol_cut, tol_scanned):
    """allowed shape change at a vertex: shape_tol_scanned inside the scanned stretch (w = 0), shape_tol_cut far past a cut (w = 1), smooth between"""
    w = np.asarray(w, float).reshape(-1); return tol_cut + (tol_scanned - tol_cut) * (1 - w)


def past_cut(V, E, w):
    """a part cut by the scan: inside the scanned stretch (w = 0) its finished points, past it (w = 1) the reference shape E in line with the scanned stretch; smooth between, so no step"""
    w = np.asarray(w, float).reshape(-1, 1); return (1 - w) * np.asarray(V, float) + w * np.asarray(E, float)


# ---- 2/3. the connection step: bones turn and move, soft parts stretch, a chain is solved together ----------------------
def stiff6(Bs, ws, cen, k=10):
    """6x6 matrix (move 3, turn 3): how much a move and a turn of a hard part take its surface off its own points (surface directions of the points, plus the lever)"""
    k = min(k, len(Bs)); nb = cKDTree(Bs).query(Bs, k=k)[1]; Pn = Bs[nb] - Bs[nb].mean(1, keepdims=True); n = np.linalg.eigh(np.einsum('nki,nkj->nij', Pn, Pn))[1][:, :, 0]
    g = np.hstack([n, np.cross(Bs - cen, n)]); H = (g * ws[:, None]).T @ g
    return H / max(ws.sum(), 1e-9)


import os
FIELD = os.environ.get('CN_FIELD', 'smooth')      # 'old' = the 3 mm nearest-node field (tears soft parts between nodes that move differently); 'smooth' = smooth_field


REACH = float(os.environ.get('CN_REACH', '0.7'))


def smooth_field(nodes, u, P, reach=None):
    """the move of a soft part between its nodes (contact places): a smooth blend of ALL nodes, weights 1/(d^2 + h^2), h = the part's own node spacing (median distance of a node to its nearest other node, at
    least 8 mm). Nothing in it is a step: the move changes over a stretch as long as the nodes are apart, so neighbouring points of one surface move alike and a surface cannot fold through itself."""
    nodes = np.asarray(nodes, float); u = np.asarray(u, float); P = np.asarray(P, float)
    if len(nodes) == 1: return np.repeat(u[:1], len(P), 0)
    nn = cKDTree(nodes).query(nodes, k=2)[0][:, 1]; h = max(8.0, float(np.median(nn))) * (REACH if reach is None else reach)
    out = np.zeros_like(P)
    for a in range(0, len(P), 20000):
        Q = P[a:a + 20000]; d2 = ((Q[:, None, :] - nodes[None]) ** 2).sum(2); w = 1.0 / (d2 + h * h); w /= w.sum(1, keepdims=True); out[a:a + 20000] = w @ u
    return out


class Field:
    """what a solved connection step does to one part: hard = (centre, t, th) rigid; soft = nodes (places, moves) and a smooth field between them"""
    def __init__(s, hard, cen=None, t=None, th=None, nodes=None, u=None):
        s.hard, s.cen, s.t, s.th, s.nodes, s.u = hard, cen, t, th, nodes, u
        if not hard and nodes is not None and len(nodes): s.tr = cKDTree(nodes)

    def at(s, P):
        """move of each point of P"""
        P = np.asarray(P, float)
        if len(P) == 0: return P
        if s.hard: return rigid_move(P, s.cen, s.t, s.th) - P
        if s.nodes is None or not len(s.nodes): return np.zeros_like(P)
        if FIELD == 'smooth': return smooth_field(s.nodes, s.u, P)
        k = min(8, len(s.nodes)); d, i = s.tr.query(P, k=k)
        if k == 1: d, i = d[:, None], i[:, None]
        w = 1 / ((d / 3.0) ** 4 + 1); w /= w.sum(1, keepdims=True); return np.einsum('nk,nkj->nj', w, s.u[i])


LOG = print      # l2 sets it to its say


def unit_key(n, hc, groups):
    """the unknown a part belongs to: its group (one move, one turn for all hard members) or itself"""
    return ('g', groups[n]) if groups and n in groups and hc.get(n) else n


def group_matrix(K6, members, cen, cg):
    """hold matrices K6 of members (each about its own centre) as ONE 6x6 about the group centre cg: a turn th about cg moves a member's centre by -skew(c-cg) th"""
    out = np.zeros((6, 6))
    for n in members:
        if n in K6:
            T = np.eye(6); T[:3, 3:] = -skew(cen[n] - cg); out += T.T @ K6[n] @ T
    return out


def solve_connect(pairs, hc, centre, stages, K6=None, K3=None, c0=20.0, npt=6, eps=.01, done=None, hold_t=.05, hold_r=.5, node_pull=.004, groups=None, mult=None):
    """pairs: [(a, c, Pa, Pc, refd)]: contact places of part a and part c as they are now (k x 3 each) and the reference distance of each place pair (k).
    A pair wants its places refd apart (along the line between them; below 0.5 mm: together). hc[n]: hard (one move + one turn about centre[n]) or soft (a move at each
    of its contact places, the field between them follows smoothly). groups {part: group}: the hard parts of one group are ONE unknown (one move, one turn about the group centre):
    they never move against each other, and a member with no contact place moves with the rest. mult {part or ('g', group): factor}: a stronger hold on the part's own points.
    stages: list of lists of parts; each stage is solved all at once (a chain vertebra, disc, vertebra is one stage), what an earlier stage did stays done and holds.
    `done`: {part: Field} of parts that are already done (they only hold). hold_t, hold_r: what holds a bone where it is (move, turn); node_pull: how strongly the nodes of a soft part
    pull to their mean (share of c0). Returns {part: Field} of every part solved here."""
    K6 = K6 or {}; K3 = K3 or {}; groups = groups or {}; mult = mult or {}; F = dict(done or {}); ends = {}; uk = lambda n: unit_key(n, hc, groups)
    for pi, (a, c, Pa, Pc, rd) in enumerate(pairs):
        ends.setdefault(a, []).append((pi, 0)); ends.setdefault(c, []).append((pi, 1))
    end_pts = lambda pi, e: pairs[pi][2] if e == 0 else pairs[pi][3]
    members = {}
    for n in hc:
        if hc[n] and n in groups: members.setdefault(('g', groups[n]), []).append(n)
    ucen = {}
    def cen_of(u):
        if u not in ucen:
            ms = [n for n in members[u] if n in centre] if isinstance(u, tuple) else [u]; ucen[u] = np.mean([centre[n] for n in ms], 0)
        return ucen[u]
    for stg in stages:
        U = []; seen = set()
        for n in stg:
            if n not in ends or n in F: continue
            u = uk(n) if hc[n] else n
            if u in seen: continue
            if isinstance(u, tuple) and any(m in F for m in members[u]): continue                     # the group is done already
            seen.add(u); U.append(u)
        Us = set(U); col = {}; nc = 0
        for u in U:
            if isinstance(u, tuple) or hc[u]: col[u] = nc; nc += 6
            else:
                for (pi, e) in ends[u]: col[(u, pi, e)] = nc; nc += 3
        if not nc: continue
        part_u = lambda n: (uk(n) if hc[n] else n)
        rows = []; cols = []; vals = []; b = []; nr = 0
        for pi, (a, c, Pa, Pc, rd) in enumerate(pairs):
            ia = part_u(a) in Us; ic = part_u(c) in Us
            if not (ia or ic) or not ((ia or a in F) and (ic or c in F)): continue
            if hc[a] and hc[c] and uk(a) == uk(c) and isinstance(uk(a), tuple): continue               # two members of one group do not move against each other
            wc = c0 if (hc[a] or hc[c]) else c0 / 10          # a soft part follows what it touches: as strong as bone to bone; soft to soft is gentler
            sel = np.linspace(0, len(Pa) - 1, min(npt, len(Pa))).astype(int); wq = np.sqrt(wc / len(sel))
            X = Pa[sel]; Y = Pc[sel]; Vv = Y - X; cur = np.linalg.norm(Vv, axis=1); Ud = np.where(cur[:, None] > 1e-6, Vv / np.maximum(cur, 1e-12)[:, None], 0.0); rq = rd[sel]
            L = (rq >= .5) & (cur >= .5); nrow = np.where(L, 1, 3); offs = nr + np.cumsum(nrow) - nrow; iL = np.where(L)[0]; iP = np.where(~L)[0]
            rhs = np.zeros(int(nrow.sum())); rhs[offs[iL] - nr] = rq[iL] - cur[iL]                                 # keep the distance along the line between them
            rP = (offs[iP] - nr)[:, None] + np.arange(3); rhs[rP.ravel()] = (rq[iP, None] * Ud[iP] - Vv[iP]).ravel()  # together (or a very thin gap): all three directions
            for n, e, P_, sg, inU in ((a, 0, X, -1., ia), (c, 1, Y, 1., ic)):
                if inU:
                    if hc[n]:
                        uu = uk(n); j0 = col[uu]; D_ = P_ - cen_of(uu)
                        if len(iL):                                                                              # a row [u, d x u]
                            M = np.hstack([Ud[iL], np.cross(D_[iL], Ud[iL])]) * sg * wq; rows.append(np.repeat(offs[iL], 6)); cols.append(np.tile(np.arange(j0, j0 + 6), len(iL))); vals.append(M.ravel())
                        if len(iP):                                                                              # 3 rows [I, -skew(d)]
                            for k_, i_ in enumerate(iP):
                                M = np.hstack([np.eye(3), -skew(D_[i_])]) * sg * wq; rows.append(np.repeat(offs[i_] + np.arange(3), 6)); cols.append(np.tile(np.arange(j0, j0 + 6), 3)); vals.append(M.ravel())
                    else:
                        j0 = col[(n, pi, e)]
                        if len(iL): rows.append(np.repeat(offs[iL], 3)); cols.append(np.tile(np.arange(j0, j0 + 3), len(iL))); vals.append((Ud[iL] * sg * wq).ravel())
                        if len(iP): rows.append((offs[iP][:, None] + np.arange(3)).ravel()); cols.append((j0 + np.arange(3))[None, :].repeat(len(iP), 0).ravel()); vals.append(np.full(3 * len(iP), sg * wq))
                else:                                                                                            # an earlier stage is done: it only holds
                    mv = F[n].at(P_)
                    if len(iL): rhs[offs[iL] - nr] -= sg * np.einsum('ij,ij->i', Ud[iL], mv[iL])
                    if len(iP): rhs[rP.ravel()] -= sg * mv[iP].ravel()
            b.append(wq * rhs); nr += len(rhs)
        rows = np.concatenate(rows) if rows else np.zeros(0, int); cols = np.concatenate(cols) if cols else np.zeros(0, int); vals = np.concatenate(vals) if vals else np.zeros(0); bv = np.concatenate(b) if b else np.zeros(0)
        A = sparse.csc_matrix((vals, (rows, cols)), shape=(max(nr, 1), nc)); bb = np.zeros(max(nr, 1)); bb[:len(bv)] = bv
        Hm = (A.T @ A).tocsr(); g = A.T @ bb; rr = []; cc = []; vv = []
        def put(j0, j1, M):
            M = np.asarray(M, float); ri, ci = np.nonzero(M); rr.extend((j0 + ri).tolist()); cc.extend((j1 + ci).tolist()); vv.extend(M[ri, ci].tolist())
        for u in U:                                                                                     # what holds a part where it is: a weak spring, its own points; soft parts tie their nodes together
            mu = float(mult.get(u, 1.0))
            if isinstance(u, tuple) or hc[u]:
                ms = [n for n in members[u] if n in ends] if isinstance(u, tuple) else [u]; cu = cen_of(u)
                r2 = max(float(np.mean(np.sum((np.vstack([end_pts(pi, e) for n in ms for pi, e in ends[n]]) - cu) ** 2, 1))), 100.)
                Ku = group_matrix(K6, members[u], centre, cu) if isinstance(u, tuple) else (K6[u] if u in K6 else 0)
                put(col[u], col[u], np.diag([eps + c0 * hold_t * mu] * 3 + [eps * r2 + c0 * hold_r * r2 * mu] * 3) + mu * Ku)      # a bone stays where it is unless a connection asks; a turn costs as much as the move it makes at the part's radius
            else:
                m = len(ends[u]); K = mu * K3.get(u, 0 * np.eye(3)) / m; ts = c0 * node_pull
                for (pi, e) in ends[u]:
                    j0 = col[(u, pi, e)]; put(j0, j0, (eps + ts) * np.eye(3) + K)
                    for (pj, f) in ends[u]: put(j0, col[(u, pj, f)], -ts / m * np.eye(3))                # a soft part's nodes pull toward its mean move: it stretches, it does not tear
        D = sparse.csr_matrix((vv, (rr, cc)), shape=(nc, nc))
        sol = np.atleast_1d(spsolve((Hm + D).tocsc(), g))
        for u in U:
            if isinstance(u, tuple):
                j0 = col[u]; cu = cen_of(u)
                for n in members[u]: F[n] = Field(True, cen=cu, t=sol[j0:j0 + 3], th=sol[j0 + 3:j0 + 6])      # the same move and turn for every member, also one with no contact place
            elif hc[u]: j0 = col[u]; F[u] = Field(True, cen=cen_of(u), t=sol[j0:j0 + 3], th=sol[j0 + 3:j0 + 6])
            else:
                nd = np.array([end_pts(pi, e).mean(0) for pi, e in ends[u]]); uu = np.array([sol[col[(u, pi, e)]:col[(u, pi, e)] + 3] for pi, e in ends[u]]); F[u] = Field(False, nodes=nd, u=uu)
    return {n: f for n, f in F.items() if not done or n not in done}


# ---- the scan limit INSIDE the connection step ------------------------------------------------------------------------
def scaled(f, s):
    """a field taken back to the share s of its move AND turn (a hard part stays rigid, a soft part's nodes all move s as far)"""
    if f.hard: return Field(True, cen=f.cen, t=f.t * s, th=f.th * s)
    return Field(False, nodes=f.nodes, u=f.u * s)


def fit_limit(F, measures, hc, groups=None, fixed=(), iters=14):
    """take the share of the move of a measured part down to the most it may have: for every measure (members, excess) over its limit (excess(F) > 0), ONE common share s of all its
    not yet fixed units (a group is one unit) is found by halving; those units are fixed at that share. Returns (F, set of fixed parts, list of (members, s))."""
    F = dict(F); fixed = set(fixed); out = []
    for mem, ex in measures:
        if ex(F) <= 1e-9: continue
        us = {}
        for n in mem:
            if n in F and n not in fixed: us.setdefault(unit_key(n, hc, groups), []).append(n)
        if not us: continue
        allm = [n for ms in us.values() for n in ms]
        for u, ms in us.items():                                                                          # a group: every member moves with it
            if isinstance(u, tuple): allm += [n for n in F if hc.get(n) and groups.get(n) == u[1] and n not in allm and n not in fixed]
        base = {n: F[n] for n in allm}
        def at(s):
            G = dict(F)
            for n in allm: G[n] = scaled(base[n], s)
            return G
        lo, hi = 0.0, 1.0
        if ex(at(0.0)) > 1e-9: hi = 0.0
        for _ in range(iters):
            if hi == 0.0: break
            mid = (lo + hi) / 2
            if ex(at(mid)) <= 1e-9: lo = mid
            else: hi = mid
        s = lo; F = at(s); fixed |= set(allm); out.append((mem, s))
    return F, fixed, out


def solve_limited(pairs, hc, centre, stages, measures, K6=None, K3=None, groups=None, boost=4.0, rounds=4, done=None, solver=None, **kw):
    """the connection step with the scan limit inside it. measures: [(members, excess)], excess(F) in mm > 0 when the members, moved by the fields F {part: Field}, leave their own points by
    more than the limit. After each solve every measure over its limit gives its parts a stronger hold (x boost) and the neighbors are solved again around it; after `rounds` boosts a part
    that is still over is held at the most it may move (a scaled move AND turn, rigid) and the others are solved again around it. Ends only when every measure is within its limit
    (a part moved by 0 is the state it began in, which is within it). Returns (F, info): info = dict(solves, boosted, held [(members, share)])."""
    mult = {}; fixed = {}; held = []; solves = 0; boosted = set()
    for it in range(rounds + len(hc) + 2):
        t_s = time.time(); Fn = (solver or solve_connect)(pairs, hc, centre, stages, K6=K6, K3=K3, done={**(done or {}), **fixed}, groups=groups, mult=mult, **kw); solves += 1; F = {**fixed, **Fn}; t_m = time.time()
        over = [(mem, ex) for mem, ex in measures if any(n in F and n not in fixed for n in mem) and ex(F) > 1e-9]; LOG('    limit loop %d: solve %.1f s, %d measures tested %.1f s, %d over' % (it, t_m - t_s, len(measures), time.time() - t_m, len(over)))
        if not over: break
        if it < rounds:
            for mem, ex in over:
                for n in mem:
                    if n in F and n not in fixed: u = unit_key(n, hc, groups); mult[u] = mult.get(u, 1.0) * boost; boosted.add(u)
        else:
            F2, fx, out = fit_limit(F, over, hc, groups, fixed=fixed)
            for n in fx - set(fixed): fixed[n] = F2[n]
            held += out
    return F, dict(solves=solves, boosted=len(boosted), held=held)


def limit_shifts(shift, measures, hc, groups=None):
    """the push-out moves a part by a shift; a measured part that this takes off its points by more than the limit is given the largest share of its shift that stays within it.
    A group has ONE shift (the mean of those asked of its members). Returns {part: shift}."""
    groups = groups or {}; sh = {n: np.asarray(v, float) for n, v in shift.items()}; byg = {}
    for n, v in sh.items():
        if hc.get(n) and n in groups: byg.setdefault(groups[n], []).append(v)
    for g, vs in byg.items():
        m = np.mean(vs, 0)
        for n in [n for n in hc if hc[n] and groups.get(n) == g]: sh[n] = m
    F = {n: Field(True, cen=np.zeros(3), t=v, th=np.zeros(3)) for n, v in sh.items()}
    F2, _, _ = fit_limit(F, measures, hc, groups)
    return {n: f.t for n, f in F2.items()}


def gap_errors(pairs, F, refd_mean):
    """for every pair: how far its mean place distance is from the reference after the fields F are applied (a part not in F stays)"""
    out = []
    for (a, c, Pa, Pc, rd), rm in zip(pairs, refd_mean):
        qa = Pa + (F[a].at(Pa) if a in F else 0); qc = Pc + (F[c].at(Pc) if c in F else 0); out.append(abs(np.linalg.norm(qc.mean(0) - qa.mean(0)) - rm))
    return np.array(out)


def repeat_until_flat(state, steps, score, rounds=4, slack=0.0):
    """connections and push-out together: apply the steps one after the other; repeat while neither count (score: state -> tuple of counts) gets worse (by more than `slack`, a share) and one gets better;
    returns the best state, never one worse than where it began (a run that ends with more broken connections takes the step back)."""
    best = state; sb = score(best)
    for _ in range(rounds):
        cur = best
        for f in steps: cur = f(cur)
        sc = score(cur)
        if all(x <= y * (1 + slack) for x, y in zip(sc, sb)) and any(x < y for x, y in zip(sc, sb)): best, sb = cur, sc
        else: break
    return best


def chain_stages(stages, chain):
    """the parts named in `chain` (a part between two of the stage before, thickness kept: a disc between vertebrae) are solved WITH the stage before, not after it"""
    out = []
    for s in stages:
        ch = [n for n in s if n in chain]; rest = [n for n in s if n not in chain]
        if out and ch: out[-1] = out[-1] + ch
        elif ch: rest = rest + ch
        if rest: out.append(rest)
    return out


def is_chain_link(places, size):
    """a part that links its neighbors in a row with its thickness kept: size keep_thick, placed by the hard parts it touches"""
    return size == 'keep_thick' and 'touching_hard' in places.split('+')


def clip_change(P, E, tol):
    """points P (no mesh: contact places) held within tol mm of the rigid fit E; tol one number or one per point"""
    P = np.asarray(P, float); E = np.asarray(E, float); D = P - E; n = np.linalg.norm(D, axis=1)[:, None]; tol = np.broadcast_to(np.asarray(tol, float), (len(P),))[:, None]
    return E + D * np.minimum(1.0, tol / np.maximum(n, 1e-9))


def rigid_fit(A, B):
    """turn R and move t with B ~ A @ R.T + t (no size), least squares (Kabsch)"""
    ma, mb = A.mean(0), B.mean(0); U, S, Vt = np.linalg.svd((A - ma).T @ (B - mb)); d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    R = Vt.T @ np.diag([1, 1, d]) @ U.T; return R, mb - R @ ma


def group_spread(V0, V1, groups, probe=300):
    """do the members of a group move as one? V0, V1: {part: vertices} before and after. Each member's own rigid fit (turn and move) is applied to the same probe points of its group;
    returns {group: (members, the most two members' moves of a probe point differ, mm)}. 0 = one move and one turn."""
    out = {}; rng = np.random.default_rng(0)
    for g in sorted(set(groups.values())):
        ms = [n for n in groups if groups[n] == g and n in V0 and n in V1 and len(V0[n]) >= 4 and len(V0[n]) == len(V1[n])]
        if len(ms) < 2: out[g] = (len(ms), 0.0); continue
        P = np.vstack([V0[n][rng.choice(len(V0[n]), min(len(V0[n]), probe), False)] for n in ms]); moved = []
        for n in ms:
            R, t = rigid_fit(V0[n], V1[n]); moved.append(P @ R.T + t - P)
        moved = np.array(moved); out[g] = (len(ms), float(np.linalg.norm(moved - moved.mean(0), axis=2).max()))
    return out


def far_s(Sl, B, box):
    """95 of 100 distances between the points B and surface samples Sl (list of arrays), both ways; only samples inside the scanned box count (nan when fewer than 20)"""
    S = np.vstack(Sl); k = ((S > box[0]) & (S < box[1])).all(1)
    if k.sum() < 20: return float('nan')
    S = S[k]; return float(np.percentile(np.concatenate([cKDTree(S).query(B)[0], cKDTree(B).query(S)[0]]), 95))


def make_measures(parts, FVs, Fs, surface, SM):
    """THE SCAN LIMIT as one measure per merged part: (its parts, excess(Fd)) with excess in mm over the limit when the parts are moved by the fields Fd {part: Field}.
    parts {id: dict(st, refs, kind_cut, B, box, d_fin, d1w)}: a part scanned whole must keep 95 of 100 distances both ways inside its box under d_fin + SM; a part scanned only in part:
    its points must lie on its surface under d1w + SM. d_fin, d1w: what it had when the loop began. Surface samples are taken once, from the state FVs, and moved by the fields (a rigid part's samples move exactly like its vertices).
    Fs {part: faces}; surface(V, F, n, seed) as body.surface."""
    out = []
    for i, q in parts.items():
        refs = q.get('mrefs', q['refs']); B = q.get('Bm', q['B'])                                      # the single parts that have points (rules.tsv points_*) and the points that belong to them
        if q.get('st') != 'merged' or not refs or not all(r in FVs for r in refs): continue
        Sl = {r: surface(FVs[r], Fs[r], 3000, 5) for r in refs}; whole = q['kind_cut'] == 'whole'; lim = (q['d_fin'] if whole else q['d1w']) + SM
        def ex(Fd, q=q, Sl=Sl, whole=whole, lim=lim, refs=refs, B=B):
            mv = [Sl[r] + Fd[r].at(Sl[r]) if r in Fd else Sl[r] for r in refs]
            d = far_s(mv, B, q['box']) if whole else float(np.percentile(cKDTree(np.vstack(mv)).query(B)[0], 95))
            return d - lim if math.isfinite(d) and math.isfinite(lim) else 0.0
        out.append((list(refs), ex))
    return out
