# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
import os, sqlite3, subprocess
from ace.pipeline import start


def test_restart_runs_fit_once_and_again_only_on_change(tmp_path, monkeypatch):
    work, refs = tmp_path / "w", tmp_path / "refs"
    l1 = work / "body" / "p" / "l1"
    for d in (l1, refs): os.makedirs(d)
    (l1 / "check.txt").write_text("PASS"); (l1 / "moves.pkl").write_bytes(b"m")
    for t in start.REF_TABLES: (refs / (t % "M")).write_bytes(b"r")
    c = sqlite3.connect(work / "points.db"); c.execute("CREATE TABLE point(person TEXT, x REAL)"); c.execute("INSERT INTO point VALUES('p', 1)"); c.commit()
    ran = []

    def fake(cmd, **kw):
        ran.append(cmd[2].rsplit(".", 1)[1])                                # "step" of ace.pipeline.fit.step
        out = cmd[5]; os.makedirs(out, exist_ok=True); open(os.path.join(out, "body.pkl"), "wb").write(b"b")
        return subprocess.CompletedProcess(cmd, 0, "ok", "")
    monkeypatch.setattr(start.subprocess, "run", fake)
    run = start.Run(str(work), str(refs))
    go = lambda: start.person_after(run, "p", dict(sex="M", folder=str(tmp_path / "scans")))
    assert go() == "merged" and ran == ["step"]
    assert go() == "merged" and ran == ["step"]                             # nothing changed: nothing redone
    c.execute("INSERT INTO point VALUES('p', 2)"); c.commit()
    assert go() == "merged" and ran == ["step", "step"]                     # new points: the fit again
    (l1 / "moves.pkl").write_bytes(b"m2")
    assert go() == "merged" and ran == ["step", "step"]                     # level 1 file is not an input of the fit: nothing redone
    os.remove(work / "fit-p" / "body.pkl")
    assert go() == "merged" and ran[-1] == "step" and len(ran) == 3         # a missing result is made again
