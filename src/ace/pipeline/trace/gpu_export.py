# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. nnU-Net and TotalSegmentator are by others and keep their own names and licenses; no installed package is changed.
"""gpu_export.py - in-process nnU-Net prediction with resampling and argmax on the card. No worker processes, no temp files, probabilities never leave the card.
predict_gpu(predictor, input_files, out_file, timing) : preprocess (nnU-Net's own run_case) -> sliding window (nnU-Net's own, fp16 autocast, mirroring as the predictor says)
 -> logits resampled to the cropped shape on the card (torch linear, chunks of classes with a running argmax) -> label inserted into the full volume -> written ONCE."""
import time, numpy as np, torch, torch.nn.functional as F
from .. import hw


def _sync(dev):
    """wait for the card to finish (cuda or mps); nothing to wait for on the processor"""
    if dev.type == 'cuda': torch.cuda.synchronize()
    elif dev.type == 'mps': torch.mps.synchronize()


def _label_gpu(logits, shape, chunk=24):
    """logits [C,x,y,z] on the card -> label [shape] on the card. Same as resampling every class (linear) and argmax, done chunk by chunk."""
    C = logits.shape[0]; best = None; arg = None
    for c0 in range(0, C, chunk):
        part = logits[c0:c0 + chunk].float()[None]
        if tuple(part.shape[2:]) != tuple(int(s) for s in shape): part = F.interpolate(part, size=tuple(int(s) for s in shape), mode='trilinear', align_corners=False)
        v, i = part[0].max(0); i = i + c0
        if best is None: best, arg = v, i
        else: m = v > best; best = torch.where(m, v, best); arg = torch.where(m, i, arg)
        del part
    return arg
def _regions_gpu(logits, shape, order):
    """region (sigmoid) outputs: each region channel resampled linearly, > 0 (= probability > 0.5), later regions overwrite earlier ones - nnU-Net's own rule."""
    seg = torch.zeros(tuple(int(s) for s in shape), dtype=torch.int16, device=logits.device)
    for i, c in enumerate(order):
        ch = logits[i].float()[None, None]
        if tuple(ch.shape[2:]) != tuple(seg.shape): ch = F.interpolate(ch, size=tuple(seg.shape), mode='trilinear', align_corners=False)
        seg[ch[0, 0] > 0] = int(c)
    return seg
def predict_gpu(P, input_files, out_file, T=None):
    T = T if T is not None else {}; t = time.time()
    pm, cm, dj = P.plans_manager, P.configuration_manager, P.dataset_json; lm = pm.get_label_manager(dj)
    pre = cm.preprocessor_class(verbose=False)
    data, _, props = pre.run_case(list(input_files), None, pm, cm, dj); T['preprocess'] = T.get('preprocess', 0) + time.time() - t; t = time.time()
    x = torch.from_numpy(data); logits = None
    for params in P.list_of_parameters:
        (P._load_parameters(params) if hasattr(P, '_load_parameters') else P.network.load_state_dict(params)); p = P.predict_sliding_window_return_logits(x)
        logits = p if logits is None else logits + p
    if len(P.list_of_parameters) > 1: logits = logits / len(P.list_of_parameters)
    dev = torch.device(hw.torch_device())      # measured: cuda, mps, or cpu when there is no card
    if logits.device.type != dev.type: logits = logits.to(dev)
    _sync(logits.device); T['network'] = T.get('network', 0) + time.time() - t; t = time.time()
    shp = props['shape_after_cropping_and_before_resampling']
    if lm.has_regions: seg = _regions_gpu(logits, shp, lm.regions_class_order)
    else: seg = _label_gpu(logits, shp)
    del logits
    full = torch.zeros(tuple(props['shape_before_cropping']), dtype=torch.uint8 if len(lm.foreground_labels) < 255 else torch.int16, device=dev)
    bb = props['bbox_used_for_cropping']; full[tuple(slice(*b) for b in bb)] = seg.to(full.dtype)
    out = full.cpu().numpy().transpose(pm.transpose_backward); T['resample_argmax_gpu'] = T.get('resample_argmax_gpu', 0) + time.time() - t; t = time.time()
    pm.image_reader_writer_class().write_seg(out, out_file, props); T['write'] = T.get('write', 0) + time.time() - t
    return out
