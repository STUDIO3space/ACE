# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. MuscleMap is by others and keeps its own name and license; the installed package is NOT changed.
"""python mm_fast.py -i IN -o OUTDIR -r wholebody -s 50   (same arguments as scripts.mm_segment; PYTHONPATH must hold the musclemap folder)
MuscleMap's 'largest piece of each label' (mm_util.connected_chunks) ran over the WHOLE volume once per label (44 of 120 s on a whole-body scan); here it runs in each label's own box. Same result (checked bit for bit on specks added to a real result; the tool's own run-to-run noise on the card is Dice 0.9991)."""
import sys, numpy as np
from scipy import ndimage as ndi
def fast_connected_chunks(seg, labels=None, connectivity=1):
    seg = np.asarray(seg); remove_dim = False
    if seg.ndim == 3: seg_ch = seg[None, ...]; remove_dim = True
    elif seg.ndim == 4 and seg.shape[0] == 1: seg_ch = seg
    else: raise ValueError(f"Expected (X,Y,Z) or (1,X,Y,Z), got {seg.shape}")
    if labels is None: labels = np.unique(seg_ch)
    labels = labels[labels != 0]
    if labels.size == 0:
        result = seg_ch.astype(np.int16, copy=False); return result[0] if remove_dim else result
    vol = seg_ch[0]; structure = ndi.generate_binary_structure(rank=3, connectivity=connectivity)
    objs = ndi.find_objects(vol.astype(np.int32, copy=False), max_label=int(labels.max()))
    for lab_id in labels:
        o = objs[int(lab_id) - 1] if 0 < int(lab_id) <= len(objs) else None
        if o is None: continue
        sub = vol[o]; m = sub == lab_id; lab, n = ndi.label(m, structure=structure)
        if n <= 1: continue
        sub[m & (lab != np.bincount(lab.ravel())[1:].argmax() + 1)] = 0
    seg_ch[0] = vol; result = seg_ch.astype(np.int16, copy=False)
    return result[0] if remove_dim else result
if __name__ == '__main__':
    import scripts.mm_util as U, scripts.mm_segment as M
    U.connected_chunks = fast_connected_chunks
    sys.argv = ['mm_segment'] + sys.argv[1:]; M.main()
