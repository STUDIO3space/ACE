#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
"""The placing fit and its gates, no tool needed. Known pose, then every way a study must refuse to be placed."""
import math, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import place
bad = []
def check(ok, text): print(("PASS " if ok else "FAIL ") + text); (ok or bad.append(text))
rows = place.selftest()
for name, err, st, loo in rows:
    check(st == "placed" and err < 6.0, "%s: %.1f mm on 200 body points (limit 6), status %s" % (name, err, st))
Q = np.array([[62, -393, 17], [-58, -412, 25], [85, -344, 31], [0, -388, 6], [0, -416, 12], [0, -356, 0], [92, -830, 18], [-90, -830, 18]], float)
r = place.fit(Q[:3], Q[:3]); check(r["status"] == "not placed" and "only 3" in r["reason"], "too few landmarks refused: " + r["reason"])
line = np.array([[0, -388 - 30 * i, 6] for i in range(6)], float)
r = place.fit(line, line); check(r["status"] == "not placed" and "line" in r["reason"], "landmarks in a line refused: " + r["reason"])
th = math.radians(100); Rz = np.array([[math.cos(th), -math.sin(th), 0], [math.sin(th), math.cos(th), 0], [0, 0, 1]])
r = place.fit(Q @ Rz.T, Q); check(r["status"] == "not placed" and "turn" in r["reason"], "a turn DICOM axes do not allow is refused: " + r["reason"])
P = Q.copy(); P[2] += [120, 90, -80]                                  # one landmark named wrong: left out, the rest still place
r = place.fit(P, Q); check(r["status"] == "placed" and 2 not in r["used"], "one landmark that disagrees is left out, the rest place")
rng = np.random.default_rng(3); r = place.fit(rng.uniform(-200, 200, (8, 3)), Q)
check(r["status"] == "not placed", "unrelated landmarks refused: " + r["reason"])
print("RESULT all passed" if not bad else "RESULT %d failed: %s" % (len(bad), "; ".join(bad)))
sys.exit(1 if bad else 0)
