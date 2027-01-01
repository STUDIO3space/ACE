# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""align.py - scans of one person to each other by shared markers (rigid, never scaled). Reports what is left over in mm.
Returns rows (person, scan_a, scan_b, n_shared, rms_before_mm, rms_after_mm, max_after_mm, note) and the move of scan_b onto scan_a."""
import numpy as np
from .markers import kabsch


def align_scans(person, readings, min_shared=4):
    scans = sorted({s for d in readings.values() for s in d}); rows = []; moves = {}
    for i, a in enumerate(scans):
        for b in scans[i + 1:]:
            sh = [m for m, d in readings.items() if a in d and b in d]
            if not sh: rows.append((person, a, b, 0, None, None, None, 'no shared marker')); continue
            A = np.array([readings[m][a] for m in sh]); B = np.array([readings[m][b] for m in sh])
            before = float(np.sqrt(((A - B) ** 2).sum(1).mean()))
            spread = np.ptp(A, axis=0)
            if len(sh) < min_shared or np.sort(spread)[1] < 5.0:
                rows.append((person, a, b, len(sh), before, before, float(np.linalg.norm(A - B, axis=1).max()),
                             'too few or in a line: not fitted, leftover is the plain difference')); continue
            s, R, t = kabsch(B, A); Bm = B @ R.T + t; d = np.linalg.norm(A - Bm, axis=1)
            rows.append((person, a, b, len(sh), before, float(np.sqrt((d ** 2).mean())), float(d.max()), 'rigid fit')); moves[(a, b)] = (R, t)
    return rows, moves
