# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
"""A start survives its parent: the parent makes the child with ace.detach.spawn, then the parent AND ITS WHOLE TREE are ended (taskkill /T /F, or killpg); the child must still be writing afterwards.
usage: python test_detach.py   (needs ace/detach.py importable; PYTHONPATH=src)"""
import os, subprocess, sys, tempfile, time
child_code = "import time,sys\nf=open(sys.argv[1],'a')\nfor i in range(600):\n    f.write('%d\\n'%i); f.flush(); time.sleep(0.5)\n"
parent_code = ("import sys,time; from ace import detach\n"
               "pid=detach.spawn([sys.executable,sys.argv[2],sys.argv[1]],sys.argv[1]+'.log')\n"
               "print(pid,flush=True); time.sleep(600)\n")
def alive(pid):
    if os.name == 'nt':
        return str(pid) in subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid], capture_output=True, text=True).stdout
    try: os.kill(pid, 0); return True
    except OSError: return False
d = tempfile.mkdtemp(); mark = os.path.join(d, 'mark.txt'); script = os.path.join(d, 'child.py'); open(script, 'w').write(child_code)
kw = dict(creationflags=0x00000200) if os.name == 'nt' else dict(start_new_session=True)
P = subprocess.Popen([sys.executable, '-c', parent_code, mark, script], stdout=subprocess.PIPE, text=True, **kw)
cpid = int(P.stdout.readline().strip()); time.sleep(3)
n0 = len(open(mark).read().split()) if os.path.exists(mark) else 0
if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(P.pid)], capture_output=True)
else:
    import signal; os.killpg(P.pid, signal.SIGKILL)
P.wait(); time.sleep(3)
n1 = len(open(mark).read().split())
ok = alive(cpid) and n1 > n0 > 0
print('parent ended; child pid', cpid, 'alive', alive(cpid), 'lines before/after', n0, n1, 'PASS' if ok else 'FAIL')
if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(cpid)], capture_output=True)
else:
    try: os.kill(cpid, 9)
    except OSError: pass
sys.exit(0 if ok else 1)
