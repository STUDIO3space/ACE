# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""hw: works on any computer, nothing is written for one machine.
probe() measures the computer the pipe is on, NOW: system, cores, memory, graphics card (NVIDIA, Apple, none) and its FREE memory. Nothing about a machine is written in the code.
device()      the device name TotalSegmentator is given: 'gpu' (NVIDIA), 'mps' (Apple), else 'cpu' (slower, same result)
fits(*gb)     True when the card has that much free memory for all the tools named together (they may then run side by side); False = back to back
NEEDS_GB      what each tool says it needs on the card (a tool states its need; if it does not fit the next tool in the slot runs, or it runs on the processor)"""
import os, platform, subprocess

NEEDS_GB = {'totalspineseg': 12.0, 'total_mr': 6.0, 'vertebrae_mr': 3.0}


def probe():
    hw = dict(system=platform.system(), machine=platform.machine(), cores=os.cpu_count() or 1, ram_gb=None, gpu_kind='none', gpu_name=None, gpu_total_gb=None, gpu_free_gb=None)
    try:
        import psutil; hw['ram_gb'] = round(psutil.virtual_memory().total / 2 ** 30, 1)
    except Exception: pass
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,memory.free', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        L = [l.split(',') for l in r.stdout.strip().splitlines() if l.strip()]
        if r.returncode == 0 and L:
            best = max(L, key=lambda x: float(x[2])); hw.update(gpu_kind='nvidia', gpu_name=best[0].strip(), gpu_total_gb=round(float(best[1]) / 1024, 1), gpu_free_gb=round(float(best[2]) / 1024, 1))
    except Exception: pass
    if hw['gpu_kind'] == 'none' and hw['system'] == 'Darwin' and hw['machine'] == 'arm64': hw.update(gpu_kind='apple', gpu_name='Apple silicon (shared memory)', gpu_free_gb=hw['ram_gb'])
    want = os.environ.get('ACE_DEVICE', '').lower()      # said from outside: cuda, mps or cpu
    if want == 'mps': hw.update(gpu_kind='apple', gpu_name=hw['gpu_name'] or 'Apple silicon (shared memory)', gpu_free_gb=hw['gpu_free_gb'] or hw['ram_gb'])
    if want == 'cpu' or os.environ.get('DTB_NO_CARD'): hw.update(gpu_kind='none', gpu_name=None, gpu_total_gb=None, gpu_free_gb=None)      # test switch: the card is switched off for this run
    return hw


def device(hw):
    return {'nvidia': 'gpu', 'apple': 'mps'}.get(hw['gpu_kind'], 'cpu')


def fits(hw, *tools):
    if hw['gpu_kind'] == 'none' or hw['gpu_free_gb'] is None: return False
    return sum(NEEDS_GB.get(t, 4.0) for t in tools) <= hw['gpu_free_gb']


_CACHE = {}


def measured():
    """The computer, measured once per run: cores, memory, card. Nothing is assumed."""
    if not _CACHE: _CACHE.update(probe())
    return _CACHE


def workers(per_worker_gb=2.0, cap=None):
    """How many worker processes this computer can carry: by cores and by memory, measured. At least 1."""
    hw = measured(); n = max(1, hw['cores'] - 1)
    if hw.get('ram_gb'): n = min(n, max(1, int(hw['ram_gb'] // per_worker_gb)))
    return min(n, cap) if cap else n


def torch_device():
    """'cuda', 'mps' or 'cpu' for code that calls torch directly. Without a card: 'cpu', the slower route."""
    return {'nvidia': 'cuda', 'apple': 'mps'}.get(measured()['gpu_kind'], 'cpu')
