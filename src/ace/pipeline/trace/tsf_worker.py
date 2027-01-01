# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. TotalSegmentator is by others and keeps its own name and license; the installed package is NOT changed.
"""python -m ace.pipeline.trace.tsf_worker JOBS.json RESULT.json [--gpu] [--step S] [--wait FILE]
One process, models kept, a list of jobs (this replaces one TotalSegmentator call per series). With --gpu (a card was measured): the package's predict_from_files (worker processes, temp pickles, CPU resampling) is replaced by gpu_export.predict_gpu."""
import sys, os, json, time
os.environ.setdefault('TORCH_CUDNN_V8_API_DISABLED', '1')      # cuDNN v9 graph API builds its engines for ~20 s at the first call of a big 3D net; the older path takes ~4 s
def main():
    a = sys.argv[1:]; jobs = json.load(open(a[0])); resf = a[1]; opt = lambda n, d=None: (a[a.index(n) + 1] if n in a else d)
    GPU = '--gpu' in a; STEP = opt('--step'); STEP = float(STEP) if STEP else None
    import torch as _t_; _tl = _t_.load; _t_.load = lambda *x, **k: _tl(*x, **{**k, 'weights_only': False})      # the checkpoints are the tools' own local files; the safe unpickler needs ~5 s each
    import torch, totalsegmentator.nnunet as TN
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor as P0
    from . import gpu_export
    from .. import hw
    from totalsegmentator import config as tc; tc.set_config_key('send_usage_stats', False)
    PH = {'model_load': 0.0}; T = {}; CACHE = {}
    class P(P0):
        def __init__(s, *aa, **kk):
            if STEP is not None: kk['tile_step_size'] = STEP
            super().__init__(*aa, **kk)
        def initialize_from_trained_model_folder(s, model_folder, use_folds, checkpoint_name='checkpoint_final.pth'):
            key = (str(model_folder), str(use_folds), checkpoint_name); t_ = time.time()
            if key in CACHE:
                c = CACHE[key]
                for k_ in ('plans_manager', 'configuration_manager', 'list_of_parameters', 'network', 'dataset_json', 'trainer_name', 'allowed_mirroring_axes', 'label_manager'):
                    if hasattr(c, k_): setattr(s, k_, getattr(c, k_))
            else:
                super().initialize_from_trained_model_folder(model_folder, use_folds, checkpoint_name); CACHE[key] = s
            PH['model_load'] += time.time() - t_
        def predict_from_files(s, indir, outdir, *aa, **kk):
            if not GPU: return super().predict_from_files(indir, outdir, *aa, **kk)
            os.makedirs(outdir, exist_ok=True)
            names = sorted(f[:-12] for f in os.listdir(indir) if f.endswith('_0000.nii.gz'))
            for n in names: gpu_export.predict_gpu(s, [os.path.join(indir, n + '_0000.nii.gz')], os.path.join(outdir, n + '.nii.gz'), T)
    TN.nnUNetPredictor = P
    from totalsegmentator.python_api import totalsegmentator
    res = []; WAIT = opt('--wait')
    def run_jobs(jobs):
      for j in jobs:
          if j.get('skip_if_exists') and os.path.exists(j['out']): continue
          PH['model_load'] = 0.0; T.clear(); t = time.time(); err = None
          try: totalsegmentator(j['in'], j['out'], task=j.get('task', 'total_mr'), ml=True, device=hw.device(hw.measured()), quiet=True, fast=bool(j.get('fast')), fastest=bool(j.get('fastest')), roi_subset=j.get('roi_subset'))
          except Exception as e:
              import traceback; err = repr(e)[:200] + ' @ ' + ' | '.join(l.strip() for l in traceback.format_exc().splitlines()[-6:-1])[:500]
          rep = None
          if j.get('report') and not err:
              try:
                  import numpy as np, nibabel as nb
                  from totalsegmentator.map_to_binary import class_map
                  im = nb.load(j['out']); L = np.asarray(im.dataobj); vox = float(np.prod(np.sqrt((im.affine[:3, :3] ** 2).sum(0)))) / 1000.0
                  u, c = np.unique(L[L > 0], return_counts=True); cm_ = class_map[j.get('task', 'total_mr')]
                  rep = {cm_.get(int(a), str(a)): round(float(b) * vox, 2) for a, b in zip(u, c)}      # cm3 per part found
              except Exception as e: rep = {'_error': repr(e)[:100]}
          w = time.time() - t; res.append(dict(id=j.get('id', j['in']), seconds=round(w, 2), model_load=round(PH['model_load'], 2), found_cm3=rep, **{k: round(v, 2) for k, v in T.items()}, error=err))
          print(res[-1], flush=True); json.dump(res, open(resf, 'w'), indent=1)
    run_jobs(jobs)
    if WAIT:                                       # models are loaded and warm: wait (up to 10 min) for the plan's job list, then run it in this same process
        t_w = time.time()
        while not os.path.exists(WAIT) and time.time() - t_w < 600: time.sleep(0.2)
        if os.path.exists(WAIT): time.sleep(0.2); run_jobs(json.load(open(WAIT)))
if __name__ == '__main__': main()
