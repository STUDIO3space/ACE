# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""merge-group library: whole-body registration of a traced person onto the reference body, and the group score.
No part name in here: a person arrives as a label volume (value = traced part id) plus a map tid -> kind + reference part names."""
import os, sys, json, time, pickle, numpy as np, trimesh
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
H = 4.5

def load_ref(pkl):
    d = pickle.load(open(pkl, 'rb')); return {x['name'].lower(): x for x in d if x['V'] is not None}
def umeyama(A, B):
    ma, mb = A.mean(0), B.mean(0); a, b = A - ma, B - mb
    U, D, Vt = np.linalg.svd(b.T @ a / len(A)); S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0: S[2, 2] = -1
    R = U @ S @ Vt; s = (D * np.diag(S)).sum() / (a ** 2).sum(1).mean(); return s, R, mb - s * R @ ma
def mat(s, R, t): M = np.eye(4); M[:3, :3] = s * R; M[:3, 3] = t; return M
def ap(M, P): return np.asarray(P) @ M[:3, :3].T + M[:3, 3]
def even_pts(V, F, n=2000, seed=3):
    P, _ = trimesh.sample.sample_surface(trimesh.Trimesh(V, F, process=False), n, seed=seed); return np.asarray(P)

def rasterize_into(Vp, F, shape, lo_edge, h=H):
    """filled mask of a (possibly open) mesh in a grid whose corner is lo_edge: dense surface samples, dilate, fill, erode"""
    g = np.zeros(shape, bool)
    m = trimesh.Trimesh(Vp, F, process=False); n = int(max(300, m.area / (0.5 * h) ** 2 * 0.6))
    P, _ = trimesh.sample.sample_surface(m, n, seed=1); idx = np.floor((P - lo_edge) / h).astype(int)
    ok = ((idx >= 0) & (idx < np.array(shape))).all(1)
    if not ok.any(): return g
    lo = np.maximum(idx[ok].min(0) - 3, 0); hi = np.minimum(idx[ok].max(0) + 4, np.array(shape))
    sub = np.zeros(tuple(hi - lo), bool); ii = idx[ok] - lo; sub[tuple(ii.T)] = True
    st = ndi.generate_binary_structure(3, 2)
    sub = np.pad(sub, 2); sub = ndi.binary_dilation(sub, st, 1); sub = ndi.binary_fill_holes(sub); sub = ndi.binary_erosion(sub, st, 1)[2:-2, 2:-2:, 2:-2]
    g[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]] = sub; return g

def part_points(mask, h=H):
    return (np.argwhere(mask) + 0.5) * h
def surf_pts(mask, h=H):
    sf = mask & ~ndi.binary_erosion(mask); return (np.argwhere(sf) + 0.5) * h

# ---------------- start placement: same for every way
def start_place(lab, pmap, ref, log=print):
    """reference mm -> person mm (4x4). Named pairs only (same traced part to its reference part): centroid (+ 4 extremes for bones),
    best of the 4 sign choices of x,y (z is up), then trimmed ICP on the bone surfaces."""
    parts = []
    for p in pmap:
        m = lab == p['tid']
        if m.sum() < 30: continue
        refs = [ref[r] for r in p['refs'] if r in ref]
        if not refs: continue
        parts.append((p, m, refs))
    def lm(P, bone):
        c = P.mean(0)
        if not bone: return [c]
        k = max(2, int(0.05 * len(P))); xs = np.argsort(P[:, 0]); ys = np.argsort(P[:, 1])
        return [c, P[xs[:k]].mean(0), P[xs[-k:]].mean(0), P[ys[:k]].mean(0), P[ys[-k:]].mean(0)]
    LB = []; EP = []; LAs = []
    for p, m, refs in parts:
        B = surf_pts(m); R = np.vstack([even_pts(r['V'], r['F'], 800) for r in refs]); bone = p['kind'] == 'bone'
        LB += lm(B, bone); LAs.append(lm(R, bone))
    LB = np.array(LB); best = None
    for sx in (1, -1):
        for sy in (1, -1):
            Rs = np.diag([sx, sy, 1.0]); LA = np.array([q for l in LAs for q in l]) @ Rs.T
            s, R, t = umeyama(LA, LB); s = float(np.clip(s, 0.6, 1.4)); t = LB.mean(0) - s * R @ LA.mean(0)
            res = np.median(np.linalg.norm(LB - (s * LA @ R.T + t), axis=1))
            if best is None or res < best[0]: best = (res, mat(s, R, t) @ mat(1, Rs, 0 * t))
    M = best[1]; log('start landmark residual %.1f mm' % best[0])
    # trimmed ICP on bones (one similarity for the whole body)
    bones = [(p, m, refs) for p, m, refs in parts if p['kind'] == 'bone']
    if len(bones) >= 4:
        A = np.vstack([even_pts(r['V'], r['F'], 400) for p, m, refs in bones for r in refs]); Bp = np.vstack([surf_pts(m) for p, m, refs in bones]); tB = cKDTree(Bp)
        for _ in range(25):
            Q = ap(M, A); d, i = tB.query(Q); k = d <= np.quantile(d, 0.7)
            tQ = cKDTree(Q); d2, i2 = tQ.query(Bp); k2 = d2 <= np.quantile(d2, 0.7)
            AA = np.vstack([Q[k], Q[i2[k2]]]); BB = np.vstack([Bp[i[k]], Bp[k2]])
            s, R, t = umeyama(AA, BB); s = float(np.clip(s, 0.9, 1.1)); t = BB.mean(0) - s * R @ AA.mean(0)
            Mn = mat(s, R, t) @ M
            if np.abs(Mn - M).max() < 1e-4: M = Mn; break
            M = Mn
        log('ICP bone mean dist %.1f mm' % float(cKDTree(ap(M, A)).query(Bp)[0].mean()))
    return M, best[0]

# ---------------- domain
class Dom:
    def __init__(self, lab_shape, ref_allV, M, pad=3):
        P = ap(M, ref_allV); lo = np.minimum(P.min(0), 0); hi = np.maximum(P.max(0), np.array(lab_shape) * H)
        self.off = np.floor(lo / H).astype(int) - pad; self.shape = tuple(np.ceil(hi / H).astype(int) + pad - self.off)
        self.lo_edge = self.off * H            # corner of voxel 0 in person mm; voxel centre = lo_edge + (i+.5)*H
        self.org = self.lo_edge + H / 2        # ANTs origin = voxel-centre
    def embed(self, arr):
        o = np.zeros(self.shape, arr.dtype); s = -self.off; o[s[0]:s[0] + arr.shape[0], s[1]:s[1] + arr.shape[1], s[2]:s[2] + arr.shape[2]] = arr; return o
    def box_mask(self, shape):
        return self.embed(np.ones(shape, np.uint8))
    def img(self, arr):
        import ants; return ants.from_numpy(np.ascontiguousarray(arr.astype('float32')), origin=tuple(self.org), spacing=(H, H, H))

def ref_masks(pmap_present, ref, M, dom):
    """filled mask of the placed reference parts per traced id"""
    out = {}
    for p in pmap_present:
        m = np.zeros(dom.shape, bool)
        for r in p['refs']:
            if r in ref: m |= rasterize_into(ap(M, ref[r]['V']), ref[r]['F'], dom.shape, dom.lo_edge)
        out[p['tid']] = m
    return out

# ---------------- W: whole body in one registration
def register_W(fixed_ch, moving_ch, fmask, dom, workdir, threads=4, its=(60, 30, 10), log=print):
    import ants
    os.environ['ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS'] = str(threads)
    fx = [dom.img(a) for a in fixed_ch]; mv = [dom.img(a) for a in moving_ch]; mk = dom.img(fmask)
    extras = [['MeanSquares', f, m, 1.0, 0] for f, m in zip(fx[1:], mv[1:])]
    t0 = time.time()
    r = ants.registration(fixed=fx[0], moving=mv[0], type_of_transform='SyNOnly', syn_metric='MeanSquares', syn_sampling=2, mask=mk,
                          multivariate_extras=extras, reg_iterations=its, grad_step=0.25, flow_sigma=3, total_sigma=0.5,
                          outprefix=os.path.join(workdir, 'w_'), verbose=False, random_seed=1)
    log('SyN %.0f s' % (time.time() - t0))
    return r

def warp_labels(r, ids_img_arr, dom):
    """moving label-id image (per kind) -> fixed space by nearest neighbour"""
    import ants
    f = dom.img(np.zeros(dom.shape)); m = dom.img(ids_img_arr)
    w = ants.apply_transforms(fixed=f, moving=m, transformlist=r['fwdtransforms'], interpolator='nearestNeighbor')
    return np.rint(w.numpy()).astype(np.int32)

def jacobian(r, dom):
    import ants
    f = dom.img(np.zeros(dom.shape)); wf = [t for t in r['fwdtransforms'] if t.endswith('.nii.gz')][0]
    return ants.create_jacobian_determinant_image(f, wf, do_log=False, geom=False).numpy()

def push_points(r, P):
    """moving-space points (placed reference, person mm) -> fixed space (where W puts them); inverse of the pull field, tested against the warped masks"""
    import ants, pandas as pd
    df = pd.DataFrame(P, columns=['x', 'y', 'z'])
    out = ants.apply_transforms_to_points(3, df, transformlist=r['fwdtransforms'])
    return out[['x', 'y', 'z']].values

# ---------------- score
def outer(m):
    f = ndi.binary_fill_holes(m); return f, f & ~ndi.binary_erosion(f)
def score_part(W, T, neg):
    """W: placed reference mask, T: tracing mask (same grid). p95 outer surface distance both directions (mm), volume ratio, folds in W"""
    if T.sum() < 5: return None
    z = np.nonzero(T.any((0, 1)))[0]; slab = np.zeros(T.shape, bool); slab[:, :, max(0, z.min() - 1):z.max() + 2] = True   # the scan cuts the part: score inside the traced z range
    Wc = W & slab
    if Wc.sum() < 3: return dict(p95=np.nan, vr=0.0, folds=0, n=int(T.sum()))
    Tf, Ts = outer(T); Wf, Ws = outer(Wc)
    d1 = ndi.distance_transform_edt(~Ts, sampling=H)[Ws]; d2 = ndi.distance_transform_edt(~Ws, sampling=H)[Ts]
    return dict(p95=float(np.percentile(np.concatenate([d1, d2]), 95)), vr=float(Wf.sum() / max(1, Tf.sum())), folds=int((neg & W).sum()), n=int(T.sum()))
