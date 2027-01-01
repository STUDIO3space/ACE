# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. TotalSpineSeg is by others and keeps its own name and license; the installed package is NOT changed.
"""python -m ace.pipeline.trace.tss_worker IN_DIR OUT_DIR [--gpu] [--step 0.5] [--amp] [--keep-models] [--reps N] [--threads W] [--steps FILE] [--boxes FILE] [--no-fast]
TotalSpineSeg in ONE process (env-totalspineseg python) with the knobs of the speed job:
  --step S      nnU-Net tile step (package default 0.5; mirroring is already off in both models of the package)
  --amp         half precision (torch autocast fp16) around the network
  --keep-models predictors are built once and kept for the next call in this process (--reps > 1 shows the warm cost)
  --reps N      run the same folder N times in this process (rep 1 = cold: models loading; later reps = what a long-lived process costs)
Every package step is timed (steps file). Preview pictures and extra outputs are left out (keep_only step2_output), like trace_tss.py."""
import sys, os, json, time, pathlib, importlib, importlib.resources, pkgutil, shutil
os.environ.setdefault('TORCH_CUDNN_V8_API_DISABLED', '1')      # cuDNN v9 graph API builds its engines for ~20 s at the first call of a big 3D net; the older path takes ~4 s
from concurrent.futures import ThreadPoolExecutor
def main():
    a = sys.argv[1:]; inp, out = a[0], a[1]
    opt = lambda n, d=None: (a[a.index(n) + 1] if n in a else d)
    from .. import hw; W = int(opt('--threads', hw.workers(1.0, cap=4))); STEP = float(opt('--step', 0.5)); AMP = '--amp' in a; KEEP = '--keep-models' in a; REPS = int(opt('--reps', 1)); GPU = '--gpu' in a; steps_file = opt('--steps')
    import totalspineseg, totalspineseg.utils as U
    STEPS = []
    KEEP_DIR = os.path.join(os.path.dirname(os.path.abspath(out)), 'keep')      # finished scans stay here when the tool is ended and started again
    def rec(name, t_): STEPS.append((name, round(time.time() - t_, 2)))
    def pm(fn, *its, max_workers=None, chunksize=1, disable=False, **kw):
        t_ = time.time(); items = list(zip(*its)); nm = getattr(getattr(fn, 'func', fn), '__name__', 'step')
        if len(items) <= 1 or W <= 1: r_ = [fn(*x) for x in items]
        else:
            with ThreadPoolExecutor(min(W, len(items))) as ex: r_ = list(ex.map(lambda x: fn(*x), items))
        rec(nm, t_); return r_
    for m in pkgutil.iter_modules(U.__path__):
        mod = importlib.import_module('totalspineseg.utils.' + m.name)
        if hasattr(mod, 'process_map'): mod.process_map = pm
    import torch as _t_; _tl = _t_.load; _t_.load = lambda *x, **k: _tl(*x, **{**k, 'weights_only': False})      # the checkpoints are the tools' own local files; the safe unpickler needs ~5 s each
    import torch
    from totalspineseg import models
    from totalspineseg.init_inference import init_inference
    from totalspineseg.inference import inference, ZIP_URLS
    import totalspineseg.inference as TI
    if '--no-fast' not in a: from . import tss_fast; tss_fast.install(TI, opt('--boxes'), fast_label=True)      # speed patch 1231: cut after the network (--boxes FILE) + box-local label merge; same answer
    import totalspineseg.utils.predict_nnunet as PN
    data_path = pathlib.Path(os.environ.get('TOTALSPINESEG_DATA') or importlib.resources.files(models)); rel = list(ZIP_URLS.values())[0].split('/')[-2]
    t_ = time.time(); init_inference(data_path=data_path, dict_urls=ZIP_URLS, quiet=True); rec('init_inference', t_)
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    PRED = {}
    def pn(model_folder, images_dir, output_dir, device, folds=(0,), step_size=0.5, disable_tta=False, checkpoint='checkpoint_final.pth', npp=3, nps=3, **kw):
        tag = pathlib.Path(model_folder).parent.name[-14:] + '_' + pathlib.Path(str(images_dir)).name
        key = str(model_folder); t_ = time.time(); pathlib.Path(output_dir).mkdir(parents=True, exist_ok=True)
        pr = PRED.get(key) if KEEP else None
        if pr is None:
            pr = nnUNetPredictor(tile_step_size=STEP, use_gaussian=True, use_mirroring=not disable_tta, perform_everything_on_device=True, device=device, verbose=False, verbose_preprocessing=False, allow_tqdm=False)
            with PN.use_default_trainer(): pr.initialize_from_trained_model_folder(model_folder, [i if i == 'all' else int(i) for i in folds], checkpoint_name=checkpoint)
            if KEEP: PRED[key] = pr
            rec('model_load_' + tag, t_)
        t_ = time.time()
        if AMP:
            class _Amp:                     # fp16 autocast around the network's forward
                def __init__(s, net): s.net = net
                def __call__(s, *x, **k):
                    with torch.autocast(pr.device.type, dtype=torch.float16): return s.net(*x, **k)
                def __getattr__(s, n): return getattr(s.net, n)
            if not isinstance(pr.network, _Amp): pr.network = _Amp(pr.network)
        if GPU:
            from . import gpu_export
            Tg = {}
            import hashlib
            kd = os.path.join(KEEP_DIR, hashlib.md5(('%s|%s|%s|%s' % (key, STEP, AMP, pathlib.Path(str(images_dir)).name)).encode()).hexdigest()[:10])
            for f in sorted(os.listdir(str(images_dir))):
                if f.endswith('_0000.nii.gz'):
                    chans = [os.path.join(str(images_dir), f[:-12] + '_%04d.nii.gz' % i) for i in range(8) if os.path.exists(os.path.join(str(images_dir), f[:-12] + '_%04d.nii.gz' % i))]
                    dst = os.path.join(str(output_dir), f[:-12] + '.nii.gz')
                    # a scan this tool already finished (same input file, same model, same step) is taken from the keep folder: a restarted tool does not start from zero
                    org = os.path.join(inp, f[:-12] + '_0000.nii.gz'); kf = os.path.join(kd, f[:-12] + '.%d.nii.gz' % os.path.getsize(org)) if os.path.exists(org) else None
                    if kf and os.path.exists(kf):
                        shutil.copyfile(kf, dst); Tg['kept_scans'] = Tg.get('kept_scans', 0) + 1; continue
                    gpu_export.predict_gpu(pr, chans, dst, Tg)
                    if kf and os.path.exists(dst):
                        os.makedirs(kd, exist_ok=True); shutil.copyfile(dst, kf + '.tmp'); os.replace(kf + '.tmp', kf)
            rec('predict_' + tag, t_); STEPS.append(('  gpu parts ' + tag + ' ' + str({k: round(v, 2) for k, v in Tg.items()}), 0)); return
        pr.predict_from_files(str(images_dir), str(output_dir), save_probabilities=False, overwrite=True, num_processes_preprocessing=npp, num_processes_segmentation_export=nps, folder_with_segs_from_prev_stage=None, num_parts=1, part_id=0)
        rec('predict_' + tag, t_)
    TI.predict_nnunet = pn
    if '--nocudnn' in a: torch.backends.cudnn.enabled = False
    if '--bench' in a: torch.backends.cudnn.benchmark = True
    dev = torch.device(hw.torch_device())      # measured: cuda, mps, or cpu (no card: the slower route, same result)
    torch.set_num_threads(1 if dev.type != 'cpu' else hw.workers(1.0, cap=4)); torch.set_num_interop_threads(1); T0 = time.time()
    for rep in range(REPS):
        o = pathlib.Path(out + ('' if rep == 0 else '_rep%d' % rep)); shutil.rmtree(o, ignore_errors=True); STEPS.append(('--- rep %d' % (rep + 1), 0)); t = time.time()
        try:
            inference(input_path=pathlib.Path(inp), output_path=o, data_path=data_path, default_release=rel, output_iso=False, loc_path=None, suffix=[''], loc_suffix='', step1_only=False, keep_only=['step2_output'],
                      max_workers=W, max_workers_nnunet=2, device=dev, quiet=True)
        except ValueError as e_:       # the package raises when step 1 numbers no vertebra on ANY image of the folder: an empty answer, not a failure
            print('EMPTY ANSWER (no vertebra on any image):', str(e_)[:80], flush=True)
        STEPS.append(('TOTAL_rep%d' % (rep + 1), round(time.time() - t, 2))); print('tss rep %d done in %.1fs' % (rep + 1, time.time() - t), flush=True)
    TW = opt('--then-wait')
    if TW:                                         # models and cuDNN are warm: wait for the plan (JSON {"in": dir, "out": dir} or {"none": true}), then run it in this same process
        t_w = time.time()
        while not os.path.exists(TW) and time.time() - t_w < 600: time.sleep(0.2)
        if os.path.exists(TW):
            time.sleep(0.2); pl = json.load(open(TW))
            if not pl.get('none'):
                o = pathlib.Path(pl['out']); shutil.rmtree(o, ignore_errors=True); STEPS.append(('--- plan run', 0)); t = time.time()
                try:
                    inference(input_path=pathlib.Path(pl['in']), output_path=o, data_path=data_path, default_release=rel, output_iso=False, loc_path=None, suffix=[''], loc_suffix='', step1_only=False, keep_only=['step2_output'],
                              max_workers=W, max_workers_nnunet=2, device=dev, quiet=True)
                except ValueError as e_: print('EMPTY ANSWER (no vertebra on any image):', str(e_)[:80], flush=True)
                STEPS.append(('TOTAL_plan_run', round(time.time() - t, 2))); print('tss plan run done in %.1fs' % (time.time() - t), flush=True)
    if steps_file:
        with open(steps_file, 'w') as f_: f_.write('step\tseconds\n' + ''.join('%s\t%s\n' % x for x in STEPS) + 'TOTAL_since_start\t%.2f\n' % (time.time() - T0))
if __name__ == '__main__': main()
