# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""A start that outlives its parent. A long run (25 min and more) must not die when the job, shell, terminal or runner that started it ends.
Windows: the child is made by WMI (Win32_Process.Create), so its parent is the WMI service, not the caller, and it is in no job object of the caller.
Elsewhere: setsid (new session), stdin from /dev/null, output to the log. Returns the pid."""
import os, subprocess, sys


def spawn(argv, log, cwd=None, env=None):
    log = os.path.abspath(log); os.makedirs(os.path.dirname(log) or '.', exist_ok=True)
    if os.name == 'nt':
        q = lambda a: '"%s"' % a.replace('"', '\\"') if (not a or any(c in a for c in ' \t"')) else a
        senv = dict(os.environ if env is None else env)       # WMI gives the child a default environment: carry ACE_*, PYTHONPATH, PYTHONUTF8 on the command line
        sets = ''.join('set "%s=%s"&& ' % (k, v) for k, v in senv.items() if (k.startswith('ACE_') or k in ('PYTHONPATH', 'PYTHONUTF8')) and '"' not in v)
        inner = sets + ' '.join(q(a) for a in argv) + ' >> "%s" 2>&1 < nul' % log
        line = 'cmd.exe /c "%s"' % inner
        ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$env:ACE_DETACH_LINE; CurrentDirectory=$env:ACE_DETACH_CWD}; "
              "if($r.ReturnValue -ne 0){ exit 1 }; Write-Output $r.ProcessId")
        e = dict(os.environ if env is None else env); e['ACE_DETACH_LINE'] = line; e['ACE_DETACH_CWD'] = os.path.abspath(cwd or os.getcwd())
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, text=True, env=e, creationflags=(0x08000000 if os.name == 'nt' else 0))
        if r.returncode: raise OSError('WMI could not start the run: ' + (r.stderr or r.stdout).strip()[:300])
        return int(r.stdout.strip().split()[-1])      # the cmd.exe that holds the run; the run is its child
    with open(log, 'ab') as f:
        p = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=cwd, env=env, start_new_session=True, close_fds=True)
    return p.pid
