# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. TotalSpineSeg is by others and keeps its own name and license; the installed package is NOT changed.
"""Speed patch for the spine tool, same answer (mri-one-scan-speed-1231). Used by tss_worker (--boxes FILE).
 1. cut after the network: the network still sees the whole 1 mm scan; right after it the 1 mm image and the raw labels are cut to the box of the TotalSegmentator vertebra/sacrum/disc/cord mask + margin, so every clean-up and step 2 work on the box (w013 body-OUT: all 48 labels identical to the uncut run, Dice 1.0).
 2. fast label: iterative_label's extra-label merge fills holes in each vertebra's own box, not np.indices of the whole volume (identical, checked bit for bit).
 boxes file = JSON {stem: {"lo_mm":[x,y,z], "hi_mm":[x,y,z]}} in scanner millimetres (world_box() makes one); a series without an entry runs uncut."""
import os, json, itertools, pathlib
import numpy as np, nibabel as nib
from scipy import ndimage as ndi
TS_SPINE_LABELS = [18, 19, 20, 21]          # total_mr: sacrum, vertebrae, intervertebral_discs, spinal_cord
def world_box(scan, coarse, labels=TS_SPINE_LABELS, margin_mm=40.0):
    img = nib.load(scan); co = nib.load(coarse)
    if img.shape[:3] != co.shape[:3]: return None
    m = np.isin(np.asanyarray(co.dataobj), labels)
    if not m.any(): return None
    ix = [np.nonzero(m.any(axis=tuple(j for j in range(3) if j != a)))[0] for a in range(3)]
    cs = np.array([[ix[a][0] if c[a] == 0 else ix[a][-1] for a in range(3)] for c in itertools.product([0, 1], repeat=3)], float)
    w = nib.affines.apply_affine(img.affine, cs)
    return {'lo_mm': (w.min(0) - margin_mm).tolist(), 'hi_mm': (w.max(0) + margin_mm).tolist()}
def crop_world(img, wb):
    inv = np.linalg.inv(img.affine); cs = np.array([[wb['lo_mm'][a] if c[a] == 0 else wb['hi_mm'][a] for a in range(3)] for c in itertools.product([0, 1], repeat=3)])
    v = nib.affines.apply_affine(inv, cs); lo = np.floor(v.min(0)).astype(int).clip(0); hi = (np.ceil(v.max(0)).astype(int) + 1).clip(max=np.array(img.shape[:3]))
    if (hi <= lo).any(): return img
    return img.slicer[tuple(slice(int(l), int(h)) for l, h in zip(lo, hi))]
def _stem(name):
    s = name[:-7] if name.endswith('.nii.gz') else name
    while s.endswith('_0000'): s = s[:-5]
    return s
def _fast_label(IL):
    if getattr(IL, '_FAST', False): return
    S1 = ndi.iterate_structure(ndi.generate_binary_structure(3, 1), 1); _sort = IL._sort_labels_si
    def merge(seg, mask_labeled, num_labels, sorted_labels, sorted_z_indices, extra_labels, canal_centerline_indices, mask_aterior_to_canal):
        if num_labels == 0 or len(extra_labels) == 0: return mask_labeled, num_labels, sorted_labels, sorted_z_indices
        seg_data = np.asanyarray(seg.dataobj).round().astype(np.uint8); mask_extra = np.isin(seg_data, extra_labels)
        top = int(mask_labeled.max()); objs = ndi.find_objects(mask_labeled.astype(np.int32, copy=False), max_label=top)
        for i in range(num_labels - 1, -1, -1):
            lab = sorted_labels[i]; o = objs[lab - 1] if 0 < lab <= top else None
            if o is None: continue
            sl = tuple(slice(max(s.start - 1, 0), min(s.stop + 1, n)) for s, n in zip(o, mask_labeled.shape))
            sub = mask_labeled[sl]; m = ndi.binary_dilation(IL._fill(sub == lab), S1); sub[mask_extra[sl] & m] = lab
        sorted_z_indices, sorted_labels = _sort(mask_labeled, sorted_labels, canal_centerline_indices, mask_aterior_to_canal)
        return mask_labeled, num_labels, list(sorted_labels), list(sorted_z_indices)
    IL._merge_extra_labels_with_adjacent_vertebrae = merge; IL._FAST = True
def install(TI, boxes_file=None, fast_label=True):
    """TI = totalspineseg.inference. Call once before inference()."""
    import totalspineseg.utils.iterative_label as IL
    if fast_label: _fast_label(IL)
    if not boxes_file or not os.path.exists(boxes_file): return
    BOX = json.load(open(boxes_file)); _lc = TI.largest_component_mp; DONE = {'n': 0}
    def lc(src, dst, *a, **k):
        if DONE['n'] == 0:                       # the first call is step 1's (right after the step-1 network); the second one (step 2) works on the cut already
            DONE['n'] = 1; src = pathlib.Path(src)
            for d in (src.parent / 'input', src):
                for f in list(d.glob('*.nii.gz')):
                    wb = BOX.get(_stem(f.name))
                    if not wb: continue
                    im = nib.load(f); cut = crop_world(im, wb); nib.save(nib.Nifti1Image(cut.dataobj, cut.affine, cut.header), f)
        return _lc(src, dst, *a, **k)
    TI.largest_component_mp = lc
