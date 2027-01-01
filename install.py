#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending. Source available: see LICENSE.
"""The install command: one line makes everything the one start (`ace start`) needs, INSIDE this folder.

    python install.py [--sex M|F|MF] [--local FOLDER] [--no-reference] [--yes]

  1. its own environment `.venv` (Python 3.10 or newer), ACE with the pipeline and merge extras, TotalSegmentator, TotalSpineSeg
     (Windows with an NVIDIA card: the CUDA build of torch first)
  2. its own MuscleMap environment (Python 3.11: MuscleMap pins old packages) in materials/tools/env-musclemap, with the MuscleMap source
  3. the public materials the reference body is built from (links, license and checksum shown first; `--local FOLDER` lets a copy of the
     same public file stand in for a download when its sha256 is the listed one), then the reference body and its tables
  4. state/tools.json: where each tool's Python is, so `ace start` finds them without environment variables

Nothing is read from or written to anywhere but this folder, except pip's own download cache and the places pip, git and the sources are fetched from.
Run it again after a stop: finished steps are skipped. Needs: git, Blender (https://www.blender.org/download/, free; or set ACE_BLENDER)."""
import json, os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
WIN = os.name == 'nt'
VENV = os.path.join(ROOT, '.venv')
MAT = os.path.join(ROOT, 'materials')
STATE = os.path.join(ROOT, 'state')
TIMES = os.path.join(ROOT, 'state', 'INSTALL-TIMES.tsv')


def vpy(v): return os.path.join(v, 'Scripts' if WIN else 'bin', 'python.exe' if WIN else 'python')


def run(cmd, **kw):
    print('+', ' '.join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], **kw)
    if r.returncode: raise SystemExit('install stopped: %s (exit %d)' % (' '.join(str(c) for c in cmd[:4]), r.returncode))
    return r


def step(name, fn):
    t0 = time.time(); os.makedirs(STATE, exist_ok=True)
    fn()
    with open(TIMES, 'a', encoding='utf8') as f: f.write('%s\t%.1f\n' % (name, time.time() - t0))
    print('== %s done in %.0f s' % (name, time.time() - t0), flush=True)


def has_nvidia():
    try: return subprocess.run(['nvidia-smi', '-L'], capture_output=True).returncode == 0
    except OSError: return False


def python311():
    """a Python 3.11 for MuscleMap: the Windows launcher, a python3.11 on the path, or uv (which fetches one)"""
    cands = [['py', '-3.11'], ['python3.11']]
    for c in cands:
        try:
            if subprocess.run(c + ['-c', 'import sys;assert sys.version_info[:2]==(3,11)'], capture_output=True).returncode == 0: return c
        except OSError: pass
    return None


def main(argv):
    sex = 'MF'; local = None; yes = '--yes' in argv; ref = '--no-reference' not in argv
    if '--sex' in argv: sex = argv[argv.index('--sex') + 1].upper()
    if '--local' in argv: local = os.path.abspath(argv[argv.index('--local') + 1])
    if sys.version_info < (3, 10): raise SystemExit('ACE needs Python 3.10 or newer to install; this is %s' % sys.version.split()[0])
    py = vpy(VENV)
    env = dict(os.environ, ACE_MATERIALS=MAT, PYTHONUTF8='1')
    if local: env['ACE_LOCAL_COPIES'] = local + (os.pathsep + env['ACE_LOCAL_COPIES'] if env.get('ACE_LOCAL_COPIES') else '')

    def venv():
        if not os.path.exists(py): run([sys.executable, '-m', 'venv', VENV])
        run([py, '-m', 'pip', 'install', '--upgrade', 'pip'])
        if WIN and has_nvidia(): run([py, '-m', 'pip', 'install', 'torch', 'torchvision', '--index-url', 'https://download.pytorch.org/whl/cu126'])
        run([py, '-m', 'pip', 'install', '-e', '.[pipeline,merge]'], cwd=ROOT)
        run([py, '-m', 'pip', 'install', 'TotalSegmentator', 'totalspineseg'])
    step('environment, ACE, TotalSegmentator, TotalSpineSeg', venv)

    def musclemap():
        src = os.path.join(MAT, 'tools', 'musclemap'); envd = os.path.join(MAT, 'tools', 'env-musclemap')
        os.makedirs(os.path.dirname(src), exist_ok=True)
        if not os.path.isdir(src): run(['git', 'clone', '--depth', '1', 'https://github.com/MuscleMap/MuscleMap', src])
        if not os.path.exists(vpy(envd)):
            p = python311()
            if p: run(p + ['-m', 'venv', envd])
            elif shutil.which('uv'): run(['uv', 'venv', '--python', '3.11', envd])
            else: raise SystemExit('MuscleMap needs Python 3.11 (py -3.11, python3.11 or uv). Install one from python.org, then run this again.')
        mp = vpy(envd)
        has_pip = subprocess.run([mp, '-m', 'pip', '--version'], capture_output=True).returncode == 0
        pip = [mp, '-m', 'pip', 'install'] if has_pip else ['uv', 'pip', 'install', '--python', mp]      # an environment made by uv has no pip inside
        run(pip + ['-e', src])
        if WIN and has_nvidia(): run(pip + ['--force-reinstall', '--no-deps', 'torch==2.4.1', '--index-url', 'https://download.pytorch.org/whl/cu121'])
        json.dump({'ACE_PY_TS': py, 'ACE_PY_TSS': py, 'ACE_PY_MM': mp}, open(os.path.join(STATE, 'tools.json'), 'w'), indent=1)
    step('MuscleMap environment', musclemap)

    if ref:
        a = ['--yes'] if yes or not sys.stdin.isatty() else []
        names = ['z-anatomy'] + (['hra-female'] if 'F' in sex else [])
        step('get the materials', lambda: run([py, '-m', 'ace.materials', 'get'] + names + a, env=env))
        step('build the reference body', lambda: run([py, '-m', 'ace.materials', 'build', 'reference'], env=env))
        step('reference tables (ace reference)', lambda: run([py, '-c', 'import sys; from ace.cli import main; sys.argv[0]="ace"; sys.exit(main())', 'reference', '--sex', sex], env=env))
    print('Installed. Next: %s -m ace.cli start --work work/run1 --dry NAME=SCANFOLDER:M|F   (see README)' % py)


if __name__ == '__main__':
    main(sys.argv[1:])
