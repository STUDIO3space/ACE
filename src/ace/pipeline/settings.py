# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""Where things are, said from outside, never written in the code.
Environment variables (all optional):
  ACE_MATERIALS   the folder the materials go to (default ~/ACE/materials)
  ACE_REFS        the folder with the reference body tables (default <ACE_MATERIALS>/reference)
  ACE_PY_TS, ACE_PY_TSS, ACE_PY_MM   the python of each published tracing tool (TotalSegmentator, TotalSpineSeg, MuscleMap);
                  default: the python that runs ACE (works when the tools are installed in the same environment)
  ACE_MUSCLEMAP_SRC   the MuscleMap source folder (default <ACE_MATERIALS>/tools/musclemap)
  ACE_TOOL_TIMEOUT    seconds a tracing tool may stay silent before it is ended (default 180)"""
import os, sys


def repo_root():
    """the folder of a clone (the one that holds materials.json and src/), or None when ACE was installed some other way"""
    r = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return r if os.path.isfile(os.path.join(r, 'materials.json')) and os.path.isdir(os.path.join(r, 'src', 'ace')) else None


def materials():
    """ACE_MATERIALS, else the folder `materials` inside the clone, else ~/ACE/materials"""
    if os.environ.get('ACE_MATERIALS'): return os.environ['ACE_MATERIALS']
    r = repo_root()
    return os.path.join(r, 'materials') if r else os.path.join(os.path.expanduser('~'), 'ACE', 'materials')
def refs_dir(): return os.environ.get('ACE_REFS') or os.path.join(materials(), 'reference')
def tool_python(name):
    """name: 'ts' | 'tss' | 'mm'"""
    if os.environ.get('ACE_PY_' + name.upper()): return os.environ['ACE_PY_' + name.upper()]
    r = repo_root()                                       # `python install.py` writes the Pythons of the tool environments here
    try:
        import json; return json.load(open(os.path.join(r, 'state', 'tools.json')))['ACE_PY_' + name.upper()]
    except Exception: return sys.executable
def musclemap_src(): return os.environ.get('ACE_MUSCLEMAP_SRC') or os.path.join(materials(), 'tools', 'musclemap')
def tool_timeout(): return int(os.environ.get('ACE_TOOL_TIMEOUT', '180'))


def stand_alone_env(root):
    """what a run that must stand on its own sets for itself and every child: the profile folders, temp, caches and tool weights all lie inside the copy
    (ROOT/state), so nothing is read from or written to the person's own profile. Returns the dict (also put into os.environ by the caller)."""
    h = os.path.join(root, 'state'); e = {}
    for k, sub in (('HOME', 'home'), ('USERPROFILE', 'home'), ('APPDATA', 'home/AppData/Roaming'), ('LOCALAPPDATA', 'home/AppData/Local'), ('TMP', 'tmp'), ('TEMP', 'tmp'), ('TMPDIR', 'tmp'),
                   ('XDG_CACHE_HOME', 'home/.cache'), ('XDG_CONFIG_HOME', 'home/.config'), ('MPLCONFIGDIR', 'home/mpl'), ('TORCH_HOME', 'home/torch'), ('HF_HOME', 'home/hf'),
                   ('TOTALSEG_HOME_DIR', 'home/totalseg'), ('TOTALSPINESEG_DATA', 'home/totalspineseg'), ('CUDA_CACHE_PATH', 'home/cuda'), ('TRITON_CACHE_DIR', 'home/triton'),
                   ('PIP_CACHE_DIR', 'home/pip'), ('PYTHONPYCACHEPREFIX', 'pycache')):
        d = os.path.join(h, *sub.split('/')); os.makedirs(d, exist_ok=True); e[k] = d
    e.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', TOTALSEG_WEIGHTS_PATH=os.path.join(h, 'home', 'totalseg'), nnUNet_results=os.path.join(h, 'home', 'nnunet'), nnUNet_raw=os.path.join(h, 'home', 'nnunet-raw'), nnUNet_preprocessed=os.path.join(h, 'home', 'nnunet-pre'))
    os.makedirs(e['nnUNet_results'], exist_ok=True)
    return e
