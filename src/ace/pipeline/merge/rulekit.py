# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""rulekit.py : what every key of rules.tsv means, as small pure functions (numbers in, numbers out, no body, no file).
l2 calls each of them (rk.NAME).
VOCAB = the fixed list of keys and the words each may take. An unknown key, level, scope or word stops the run (validate_rows).
A key with no consumer here is an error: a rule nobody uses."""
import re
import numpy as np
from scipy.spatial import cKDTree

LEVELS = ('all', 'system', 'family', 'component')
FAMILIES = ('long bone', 'flat bone', 'skull vault and face', 'vertebra', 'rib and sternum', 'small bone of hand and foot', 'tooth', 'disc',
            'cartilage and meniscus', 'ligament and capsule', 'bursa', 'belly', 'broad flat muscle', 'tendon', 'fascia and retinaculum', 'solid',
            'hollow', 'paired air organ', 'gland', 'tube', 'heart', 'artery', 'vein', 'brain part', 'cord', 'nerve', 'eye and ear', 'node', 'spleen', 'skin')
SYSTEMS = ('skeleton', 'joints', 'muscles', 'organs', 'vessels', 'nerves', 'lymph', 'skin')
PLACE_WORDS = ('own', 'touching_hard', 'touching', 'neighbors', 'cavity', 'covers', 'content')
VOCAB = {                       # key -> (kind, allowed words)
    'order': ('int', tuple(range(1, 8))),
    'placed_by': ('word', ('level1',)),
    'places': ('list', PLACE_WORDS),
    'mirror': ('word', ('start_only', 'never')),
    'fold': ('word', ('never',)),
    'loops': ('word', ('no', 'yes')),
    'connections': ('word', ('hold', 'free')),
    'scanned': ('word', ('win',)),
    'linked': ('word', ('required',)),
    'bend': ('word', ('none', 'slightly', 'yes')),
    'size': ('word', ('whole', 'long_wide', 'keep_thick', 'keep_diam')),
    'no_cross': ('word', ('hard', 'hard_soft', 'none')),
    'crossing': ('word', ('none', 'allowed')),
    'cover': ('word', ('inside', 'free')),
    'role': ('word', ('container', 'content')),
    'group': ('word', ('head',)),
    'gap_tol': ('num', ()), 'scanned_tol': ('num', ()), 'cross_depth': ('num', ()), 'cross_tol': ('num', ()),
    'loops_cross_tol': ('num', ()), 'shape_tol_cut': ('num', ()), 'shape_tol_scanned': ('num', ()),
    'hold_t': ('num', ()), 'hold_r': ('num', ()), 'node_pull': ('num', ()), 'connect_rounds': ('num', ()), 'connect_slack': ('num', ()),
    'limit_boost': ('num', ()), 'limit_rounds': ('num', ()), 'size_chain': ('word', ('smooth', 'none')), 'size_chain_reach': ('num', ()), 'size_chain_far': ('num', ()),
    'size_axes': ('word', ('own_directions', 'off')), 'size_limit_lo': ('num', ()), 'size_limit_hi': ('num', ()), 'link_area': ('word', ('family_inside', 'off')), 'link_area_density': ('num', ()), 'link_area_reach': ('num', ()),
    'points_near': ('num', ()), 'points_some': ('num', ()), 'points_enough': ('num', ()), 'sides_min': ('num', ()), 'sides_enough': ('num', ()), 'bone_solver': ('word', ('ceres', 'linear')),
}
KEY_FN = {                      # key -> the function of this file that l2 calls for it
    'order': 'stages', 'placed_by': 'start_how', 'places': 'place_anchors', 'mirror': 'mirror_scales', 'fold': 'fold_ok',
    'loops': 'cross_tol_of', 'connections': 'holds', 'scanned': 'scan_margin', 'linked': 'link_stops', 'bend': 'bend_share',
    'size': 'size_fit', 'no_cross': 'cross_tested', 'crossing': 'cross_tested', 'cover': 'cover_tested', 'role': 'is_content', 'group': 'is_content',
    'gap_tol': 'holds', 'scanned_tol': 'scan_margin', 'cross_depth': 'penetration', 'cross_tol': 'cross_tol_of',
    'loops_cross_tol': 'cross_tol_of', 'shape_tol_cut': 'bend_share', 'shape_tol_scanned': 'bend_share',
    'hold_t': 'connect_params', 'hold_r': 'connect_params', 'node_pull': 'connect_params', 'connect_rounds': 'connect_params', 'connect_slack': 'connect_params',
    'limit_boost': 'connect_params', 'limit_rounds': 'connect_params', 'size_chain': 'chain_scales', 'size_chain_reach': 'chain_scales', 'size_chain_far': 'chain_scales',
    'size_axes': 'axis_sizes', 'size_limit_lo': 'axis_sizes', 'size_limit_hi': 'axis_sizes', 'link_area': 'link_area', 'link_area_density': 'link_area', 'link_area_reach': 'link_area',
    'points_near': 'part_assign_all', 'points_some': 'point_level', 'points_enough': 'point_level', 'sides_min': 'point_level', 'sides_enough': 'point_level', 'bone_solver': 'bone_solver'}
BEND = {'none': (1.0, 1.0), 'slightly': (0.5, 4.0), 'yes': (0.0, None)}   # share of the rigid fit kept outside the scanned stretch, factor on the shape tolerance


def check_value(key, val):
    """None when the key and the value are on the fixed list, else the reason."""
    if key not in VOCAB: return 'unknown key %r' % key
    kind, words = VOCAB[key]
    if kind == 'num':
        try:
            return None if float(val) > 0 else 'number must be above 0'
        except ValueError: return 'not a number: %r' % val
    if kind == 'int':
        return None if val.isdigit() and int(val) in words else 'not one of %s: %r' % (words, val)
    toks = val.split('+') if kind == 'list' else [val]
    bad = [t for t in toks if t not in words]
    return None if not bad and toks else 'word(s) not on the list %s: %s' % (words, bad or repr(val))


def validate_rows(rows, systems_families, parts, checks):
    """rows = [level, scope, key, value, check, reason]; stops (returns the problems) on any unknown level, scope, key, word or check."""
    out = []
    systems = set(SYSTEMS) | {s for s, f in systems_families}; fams = set(FAMILIES) | {f for s, f in systems_families}      # a family one body lacks (a reference may lack a part, such as a skin) is still a known family
    for c in rows:
        lvl, sc, key, val, chk = c[:5]
        if lvl not in LEVELS: out.append((c, 'unknown level')); continue
        if lvl == 'all' and sc != '*': out.append((c, 'level all needs scope *'))
        if lvl == 'system' and sc not in systems: out.append((c, 'unknown system'))
        if lvl == 'family' and sc not in fams: out.append((c, 'unknown family'))
        if lvl == 'component' and sc not in parts: out.append((c, 'unknown part'))
        e = check_value(key, val)
        if e: out.append((c, e))
        if chk not in checks: out.append((c, 'unknown check %r' % chk))
    return out


# ---- order: parts are done system by system ------------------------------------------------------------------------
def stages(ordr):
    """ordr {part: number} -> list of lists of parts, lowest number first (skeleton first, skin last)."""
    out = {}
    for n, o in ordr.items(): out.setdefault(o, []).append(n)
    return [sorted(out[o]) for o in sorted(out)]


# ---- placed_by / places: what puts a part in place before its own points -------------------------------------------
def start_how(value, has_move):
    """level1: a part with its own level 1 move keeps it; one without is placed by its anchors (place_anchors)."""
    return ('own' if has_move else 'anchors') if value == 'level1' else None


def place_anchors(tokens, n, touch, enclosers, enclosed, hc, ordr, fam, placed):
    """tokens: the words of places (own is the part's own points and is skipped here). Returns the anchors of the FIRST word that has any:
    touching_hard = hard parts it touches; touching = parts it touches; neighbors = touching parts of its own family; cavity = parts that enclose it
    (reference encl table); covers = parts it encloses; content = parts it encloses of any later system (a container follows its content).
    Only parts already placed, of an earlier or equal system (content: any), count."""
    ok = lambda m, any_order=False: m in placed and m != n and (any_order or ordr[m] <= ordr[n])
    for t in tokens:
        if t == 'own': continue
        if t == 'touching_hard': a = [m for m in touch.get(n, ()) if ok(m) and hc[m]]
        elif t == 'touching': a = [m for m in touch.get(n, ()) if ok(m)]
        elif t == 'neighbors': a = [m for m in touch.get(n, ()) if ok(m) and fam[m] == fam[n]]
        elif t == 'cavity': a = [m for m in enclosers.get(n, ()) if ok(m)]
        elif t == 'covers': a = [m for m in enclosed.get(n, ()) if ok(m)]
        elif t == 'content': a = [m for m in enclosed.get(n, ()) if ok(m, True)]
        else: a = []
        if a: return sorted(set(a))
    return []


# ---- mirror, fold, loops, connections, scanned, linked ------------------------------------------------------------
def mirror_scales(value, own_sc, partner_sc, own_whole, partner_whole):
    """start_only: the other side's size is a quick start only where this side is not scanned whole (and the other side is); scanned points win.
    never: always the own size. Returns (scales, assumed?)"""
    if value == 'start_only' and not own_whole and partner_whole and partner_sc is not None: return partner_sc, True
    return own_sc, False


def fold_ok(value, nfold):
    """fold never: a part with a fold at its points is not shown merged."""
    return nfold == 0 if value == 'never' else True


def cross_tol_of(loops, tol, loops_tol):
    """a part that may loop (a bowel) gets the wider crossing tolerance against others that loop too."""
    return loops_tol if loops == 'yes' else tol


def holds(value, gap, tol):
    """connections hold: the touching pair (reference gap under tol mm) keeps its reference gap; free: it does not."""
    return value == 'hold' and gap < tol


def scan_margin(value, tol):
    """scanned win: a merged part stays within tol mm of the fit it had; no other margin is allowed."""
    return tol if value == 'win' else None


def link_stops(value, n_unlinked):
    """linked required: any traced outline with no reference part, and not flagged, stops the run."""
    return value == 'required' and n_unlinked > 0


def is_content(role, group, g):
    """role content/container, group head: the group's content sizes and places its container as one move."""
    return role == 'content' and group == g


# ---- bend, size ---------------------------------------------------------------------------------------------------
def bend_share(value, tol=None):
    """(share of the rigid fit kept past the scanned stretch, factor on the shape tolerance). none: moves as a whole; slightly: half; yes: none."""
    sh, f = BEND[value]; return sh, (None if f is None or tol is None else tol * f)


def _umeyama(A, B):
    """turn R and scale s with B ~ s * A @ R.T (centred points, one to one)"""
    U, S, Vt = np.linalg.svd(A.T @ B); d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0; D = np.diag([1, 1, d])
    return Vt.T @ D @ U.T, float((S * np.diag(D)).sum() / max((A ** 2).sum(), 1e-9))


def size_fit(V0, V1, mode, clip=(0.85, 1.15)):
    """fit V1 ~ (V0 - m0) @ M.T + m1: a turn, a move and scales along the three own axes of V0 (longest first). mode: whole = one scale;
    long_wide = lengthwise and across; keep_thick = the shortest axis stays 1; keep_diam = only the longest axis scales. Scales are clipped.
    Returns dict(M, R, U, m0, m1, sc); size_apply(fit, V, sc) applies it, also with other scales (the other side's, mirror)."""
    V0 = np.asarray(V0, float); V1 = np.asarray(V1, float); m0, m1 = V0.mean(0), V1.mean(0); A, B = V0 - m0, V1 - m1
    R, s = _umeyama(A, B); U = np.linalg.svd(A, full_matrices=False)[2]                  # rows of U = axes of V0, longest first
    c = lambda x: float(np.clip(x, *clip))
    if mode == 'whole': sc = np.array([c(s)] * 3)
    else:
        e0 = np.sqrt(((A @ U.T) ** 2).mean(0)) + 1e-9; e1 = np.sqrt((((B @ R) @ U.T) ** 2).mean(0)) + 1e-9; r = e1 / e0   # the same axes after the turn
        if mode == 'long_wide': sc = np.array([c(r[0]), c(np.sqrt(r[1] * r[2])), c(np.sqrt(r[1] * r[2]))])
        elif mode == 'keep_thick': t = c(np.sqrt(r[0] * r[1])); sc = np.array([t, t, 1.0])
        elif mode == 'keep_diam': sc = np.array([c(r[0]), 1.0, 1.0])
        else: raise ValueError(mode)
    fit = dict(R=R, U=U, m0=m0, m1=m1, sc=sc); fit['M'] = R @ U.T @ np.diag(sc) @ U; return fit


def size_apply(fit, V, sc=None):
    """the fit applied to points V; sc = other scales along the same axes (the partner's, when mirror start_only says so)."""
    M = fit['M'] if sc is None else fit['R'] @ fit['U'].T @ np.diag(sc) @ fit['U']
    return (np.asarray(V, float) - fit['m0']) @ M.T + fit['m1']


# ---- no_cross, crossing, loops: parts that must not pass through each other --------------------------------------
def cross_tested(no_cross_n, no_cross_m, crossing, hard_m, n_in_m, m_in_n):
    """is part n tested against neighbor m? hard: only against hard neighbors; hard_soft: against any; none: never (skin, sheets). Never when the
    reference itself has one inside the other (encl table), when either part is none, or when crossing is allowed."""
    if crossing != 'none' or no_cross_n == 'none' or no_cross_m == 'none' or n_in_m or m_in_n: return False
    return hard_m if no_cross_n == 'hard' else True


def penetration(P, V, N, depth, tree=None):
    """share of points P that lie deeper than `depth` mm inside the surface (vertices V, outward normals N): by the nearest vertex and its normal;
    also returns the mean push (3,) that would take them out."""
    P = np.asarray(P, float); d, i = (tree if tree is not None else cKDTree(V)).query(P); s = -np.einsum('ij,ij->i', P - V[i], N[i]); hit = s > depth
    push = np.zeros(3)
    if hit.any():
        v = (N[i][hit] * s[hit, None]).mean(0); depth_m = float(s[hit].mean())
        if np.linalg.norm(v) >= 0.5 * depth_m: push = v                                    # the nearest faces agree: out through them
        else:                                                                              # deep inside: they cancel; go out along the line between the two centres
            c = P.mean(0) - V.mean(0); nc = np.linalg.norm(c); push = c / nc * depth_m if nc > 1e-9 else v
    return float(hit.mean()), push

def cover_tested(cover_m, crossing, n_in_m):
    """is part n kept INSIDE m? Only when the reference holds n inside m (encl table) and m's layer says cover inside. This is the test cross_tested leaves out
    (it skips every enclosing pair, and a sheet such as skin has no_cross none): what a layer covers must not come out through it."""
    return crossing == 'none' and cover_m == 'inside' and bool(n_in_m)


def outside(P, V, N, depth, tree=None):
    """share of points P that lie more than `depth` mm OUTSIDE the surface (vertices V, outward normals N), by the nearest vertex and its normal;
    also the mean push (3,) that takes them back in (against the normal)."""
    P = np.asarray(P, float); d, i = (tree if tree is not None else cKDTree(V)).query(P); s = np.einsum('ij,ij->i', P - V[i], N[i]); hit = s > depth
    push = np.zeros(3)
    if hit.any(): push = -(N[i][hit] * s[hit, None]).mean(0)
    return float(hit.mean()), push


def yields(ord_a, ord_b, hard_a, hard_b):
    """who moves out of a crossing: the part of the later system takes all of it; same system: the soft part; both alike: half each. -> (share a, share b)"""
    if ord_a != ord_b: return (1.0, 0.0) if ord_a > ord_b else (0.0, 1.0)
    if hard_a != hard_b: return (0.0, 1.0) if hard_a else (1.0, 0.0)
    return 0.5, 0.5


# ---- the connection step: its numbers come from the table; neighbors in a chain share a smooth size ---------------------
CONNECT_KEYS = ('hold_t', 'hold_r', 'node_pull', 'connect_rounds', 'connect_slack', 'limit_boost', 'limit_rounds', 'size_chain_reach', 'size_chain_far')


def connect_params(get):
    """the numbers of the connection step from the table: get(key) -> text. Rounds are whole numbers."""
    out = {k: float(get(k)) for k in CONNECT_KEYS}
    for k in ('connect_rounds', 'limit_rounds', 'size_chain_reach', 'size_chain_far'): out[k] = max(1, int(round(out[k])))
    return out


def chain_scales(sc, nbrs, w, reach, decay=0.5, far=40, low=0.01):
    """neighbors in a chain (vertebra, vertebra ...) share a smooth size. sc {part: scales (3,)}, nbrs {part: neighbors of the same family}, w {part: how much of the part was measured, 0..1; at most `low`
    = not measured: it learns from its neighbors and teaches none}. Returns {part: scales}: the mean over the part and the parts within `reach` steps along the chain (a part that was not measured: within `far` steps,
    the nearest measured ones first), each weighted by its measured share and by decay per step, so a part measured only in a little stretch leans on the well measured ones around it, a well measured part stays itself,
    and a part with nothing measured takes the size of the nearest measured parts: the reference's own proportion, no taper."""
    out = {}
    for n in sc:
        hop = {n: 0}; fr = [n]; lim = far if w.get(n, 1.0) <= low else reach
        for h in range(1, lim + 1):
            nf = []
            for m in fr:
                for k in nbrs.get(m, ()):
                    if k in sc and k not in hop: hop[k] = h; nf.append(k)
            fr = nf
        ww = np.array([(w.get(k, 1.0) * decay ** h if w.get(k, 1.0) > low else 0.0) for k, h in hop.items()]); S = np.array([np.asarray(sc[k], float) for k in hop])
        if ww.sum() <= 0: out[n] = np.asarray(sc[n], float); continue                                  # nobody measured within reach: its own (nan when it has none)
        k_ = ww > 0; out[n] = (ww[k_, None] * S[k_]).sum(0) / ww[k_].sum()
    return out


# ---- POINTS DECIDE what a part may learn from the scan: counted per single part, on surface points only -------------------
def level_params(get):
    """the numbers of the point rule from the table"""
    return {k: float(get(k)) for k in ('points_near', 'points_some', 'points_enough', 'sides_min', 'sides_enough')}


def part_assign(B, S, others, near):
    """which of the points B belong to ONE part: within `near` mm of its surface samples S and nearer to it than to any other part of the same outline (others: list of sample arrays). Returns a mask."""
    B = np.asarray(B, float)
    if len(B) == 0: return np.zeros(0, bool)
    d = cKDTree(S).query(B)[0]; m = d <= near
    for o in others: m &= d <= cKDTree(o).query(B)[0] + 1e-9
    return m


def part_assign_all(B, Ss, near):
    """part_assign for every part of an outline at once: one distance table (parts x points), masks per part"""
    B = np.asarray(B, float)
    if len(B) == 0 or not len(Ss): return [np.zeros(len(B), bool) for _ in Ss]
    D = np.array([cKDTree(S).query(B)[0] for S in Ss]); lo = D.min(0)
    return [(D[k] <= near) & (D[k] <= lo + 1e-9) for k in range(len(Ss))]


def part_sides(P, S, frac=0.4):
    """how the points P lie round a part with surface samples S: along each of its three own axes (longest first), the number of points on the + side and on the - side (beyond `frac` of the half extent from the middle)"""
    if len(P) == 0: return [(0, 0)] * 3
    c = S.mean(0); U = np.linalg.svd(S - c, full_matrices=False)[2]; h = np.maximum(np.abs((S - c) @ U.T).max(0), 1e-9); co = (np.asarray(P, float) - c) @ U.T / h
    return [(int((co[:, a] > frac).sum()), int((co[:, a] < -frac).sum())) for a in range(3)]


def point_level(n, sides, p, clipped=False):
    """none / some / enough for ONE part. none: too few points (skipped: no fit, no size, no shape from the scan). some: points, but on one side or a short stretch, or a size that ends at the clip (not measurable): place and
    direction only. enough: at least points_enough points and opposite sides covered on at least sides_enough axes (each side with at least the share sides_min of the part's points): place, direction, size, shape inside the scanned stretch."""
    both = sum(1 for a, b in sides if a >= p['sides_min'] * n and b >= p['sides_min'] * n)
    if n < p['points_some']: return 'none'
    if clipped or n < p['points_enough'] or both < p['sides_enough']: return 'some'
    return 'enough'


def size_clipped(sc, clip=(0.85, 1.15)):
    """a size that ends at the clip of size_fit was not measurable (the points wanted more)"""
    return bool(np.any(np.isclose(np.asarray(sc, float), clip[0], atol=1e-6) | np.isclose(np.asarray(sc, float), clip[1], atol=1e-6)))


def mode_scales(mode, s):
    """the scales of a size mode for one measured size s: whole and long_wide s on every axis, keep_thick the shortest axis stays 1, keep_diam only the longest axis scales"""
    return np.array({'whole': [s, s, s], 'long_wide': [s, s, s], 'keep_thick': [s, s, 1.0], 'keep_diam': [s, 1.0, 1.0]}[mode], float)


def scalar_size(sc):
    """one number for the size of a part (geometric mean of the scales that are not fixed at 1)"""
    sc = np.asarray(sc, float); v = sc[~np.isclose(sc, 1.0)]; return float(np.exp(np.log(v).mean())) if len(v) else 1.0


def rescale(sc, ratio):
    """the scales of a part multiplied by a ratio, an axis fixed at 1 stays 1"""
    sc = np.asarray(sc, float); return np.where(np.isclose(sc, 1.0), sc, sc * ratio)


def nearest_size(c, cs, vals, k=5):
    """the size of the nearest measured parts: centre c, centres cs (n, 3), their sizes vals; weights 1/(d + 20 mm); None when there are none"""
    if len(cs) == 0: return None
    d, i = cKDTree(cs).query(c, k=min(k, len(cs))); d = np.atleast_1d(d); i = np.atleast_1d(i); w = 1 / (d + 20.0); return float((w * np.asarray(vals)[i]).sum() / w.sum())


def size_chain_on(value, hard=True):
    """does this part take its size from the chain? only a hard part, and only where its family says smooth"""
    return bool(value == 'smooth')


def bone_solver(value, have_ceres):
    """which solver takes the bones: ceres (needs pyceres in this python: None when it is not there, the run stops) or the linear one of connect.py"""
    if value == 'ceres': return 'ceres' if have_ceres else None
    return 'linear'


# ---- SIZE DIRECTION BY DIRECTION and LINK_AREA ----------------------------------------------------------------
SIZE_GROUPS = {'whole': ([0, 1, 2],), 'long_wide': ([0], [1, 2]), 'keep_thick': ([0, 1],), 'keep_diam': ([0],)}   # axes that share one scale in each size mode; the others stay 1


def axis_ratios(V0, V1, ft):
    """the part's own size along each of its three axes (longest first, the axes of V0 as in size_fit): per axis the least squares scale of the reference coordinates onto the fitted ones after the turn of the fit
    (num / den, so that pooled over all three axes it is exactly the scale size_fit gives). Returns (r, num, den); not clipped."""
    V0 = np.asarray(V0, float); V1 = np.asarray(V1, float); A = (V0 - ft['m0']) @ ft['U'].T; B = ((V1 - ft['m1']) @ ft['R']) @ ft['U'].T
    num = (A * B).sum(0); den = (A * A).sum(0) + 1e-9
    return num / den, num, den


def axes_covered(sides, n, sides_min):
    """per axis: both sides hold at least the share sides_min of the part's n points"""
    return np.array([a >= sides_min * n and b >= sides_min * n for a, b in sides], bool)


def axis_sizes(r, cov, mode, lim, chain_v, nd=None):
    """THE RULE, per direction: an axis whose both sides are covered (and whose size is inside the limit the reference allows) keeps the part's own size. An axis that is not takes the size of the chain,
    in the reference's proportion to the axes measured on this same part: the same scale as them when the mode ties the axes, else the chain. lim = (lo, hi). chain_v = size from chain/family/system/region.
    Returns (scales (3,), how per axis: 'own' | 'tied' (from the measured axes of this part) | 'chain' | 'fixed'), flagged axes (covered but outside the limit: flagged, not used)."""
    lo, hi = lim; grp = SIZE_GROUPS[mode]; free = sorted({a for g in grp for a in g}); ok = cov & (r >= lo) & (r <= hi); flag = [a for a in range(3) if cov[a] and not ok[a] and a in free]
    val = {}
    for g in grp:
        m = [a for a in g if ok[a]]
        if m: val[tuple(g)] = float(nd[0][m].sum() / nd[1][m].sum()) if nd is not None else float(np.exp(np.log(r[m]).mean()))      # pooled over the measured axes of the group
    sc = np.ones(3); how = ['fixed'] * 3
    for g in grp:
        if tuple(g) in val:
            for a in g: sc[a] = val[tuple(g)]; how[a] = 'own' if ok[a] else 'tied'
        else:
            oth = [v for k, v in val.items() if k != tuple(g)]
            for a in g:
                if oth: sc[a] = float(np.exp(np.log(oth).mean())); how[a] = 'tied'
                else: sc[a] = chain_v; how[a] = 'chain'
    return sc, how, flag


def anchor_shift(Vfit, E, ft, how, sides, n, sides_min):
    """an axis that took its size from elsewhere and has points on ONE side only: the scanned end stays where the scan put it (the missing end moves). Returns the shift of E in world coordinates."""
    R, U = ft['R'], ft['U']; shift = np.zeros(3)
    for a in range(3):
        if how[a] in ('own', 'fixed'): continue
        up, dn = sides[a]; d = R @ U[a]; pa = (Vfit - ft['m1']) @ d; pe = (E - ft['m1']) @ d
        w = float(np.clip(1 - min(up, dn) / max(sides_min * n, 1e-9), 0, 1))      # a side with a few points holds a little, an empty side not at all: the weight of the anchor goes from 0 to 1
        if up >= dn: shift += w * (pa.max() - pe.max()) * d
        else: shift += w * (pa.min() - pe.min()) * d
    return shift


def sides_in_frame(Bp, Vfit, ft, frac=0.4):
    """the scan points Bp of a part, counted on the + and - side of each axis of the fit (the same axes and signs as ft, so the anchor and the size agree), beyond frac of the half extent of the fitted mesh Vfit"""
    out = []
    for a in range(3):
        d = ft['R'] @ ft['U'][a]; c = (np.asarray(Vfit, float) - ft['m1']) @ d; mid = (c.max() + c.min()) / 2; h = max((c.max() - c.min()) / 2, 1e-9)
        co = ((np.asarray(Bp, float) - ft['m1']) @ d - mid) / h; out.append((int((co > frac).sum()), int((co < -frac).sum())))
    return out


# ---- link_area: every reference part of the family that lies inside the height of an outline is in its link ----------------
def surf_area(V, F):
    V = np.asarray(V, float); F = np.asarray(F, int); return float(0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum())


def link_area(outlines, ref, placed, PS, touch, enclosers, near, density_k, surface, part_assign_all, own_ok=lambda n: True, reach=25.0):
    """outlines {id: dict(name, refs, B)}. A reference part r (no outline of its own, same system and family as the linked parts, not enclosed by a linked part, its middle inside the height of the points along their
    main axis) that TOUCHES a linked part carrying density_k times the points per mm2 of surface that the outline's parts carry in the middle, belongs to the outline: its points went to the neighbor and squeeze it.
    Returns [(outline id, outline name, part, neighbor, density of neighbor / middle density)]; nothing is changed here."""
    owner = set(r for q in outlines.values() for r in q['refs']); out = []
    for i, q in outlines.items():
        R = [r for r in q['refs'] if r in ref]
        if len(R) < 2 or len(q['B']) < 1500: continue
        fams = {PS[r] for r in R}
        if len(fams) != 1: continue
        fam = next(iter(fams)); B = np.asarray(q['B'], float); tree = cKDTree(B[::max(1, len(B) // 20000)]); c = B.mean(0); ax = np.linalg.svd(B[::max(1, len(B) // 5000)] - c, full_matrices=False)[2][0]; pb = (B - c) @ ax; lo, hi = np.percentile(pb, [0.5, 99.5])
        Ss = [surface(placed[r][0], placed[r][1], 600, 1) for r in R]; mk = part_assign_all(B, Ss, near); dens = {r: m.sum() / max(surf_area(*placed[r]), 1.0) for r, m in zip(R, mk)}; mid = float(np.median(list(dens.values())))
        if mid <= 0: continue
        for r in ref:
            if r in owner or r not in PS or PS[r] != fam or not own_ok(r): continue
            if any(m in R for m in enclosers.get(r, ())): continue
            pc = float((placed[r][0].mean(0) - c) @ ax)
            if not (lo - reach <= pc <= hi + reach): continue
            if float((tree.query(surface(placed[r][0], placed[r][1], 300, 1))[0] <= reach).mean()) < 0.5: continue      # most of its surface lies within `reach` mm of the points (the area of the outline)
            hop = set(touch.get(r, ())) | {k for m in touch.get(r, ()) for k in touch.get(m, ())}      # the squeezed neighbor is a touching part or one more step along the chain
            nb = [(dens[m], m) for m in hop if m in dens and dens[m] >= density_k * mid]
            if nb: d_, m_ = max(nb); out.append((i, q['name'], r, m_, d_ / mid))
    return out


