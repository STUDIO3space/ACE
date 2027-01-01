# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace change: the same person over time, also across scan types.

Every measure carries its date, scan type, position and error (measures.json). A change counts only if it is bigger than
BOTH errors (and than the two errors added together). A measure that posture changes (neck curve, disc height under load)
is never compared standing against lying, or when the position is unknown: it is listed as "not compared" with the reason.
A measure is only compared across scan types if it is declared valid for both (compare.scan_types_for).
Bigger changes than the error are facts about two scans, not about your health. Not a diagnosis.
"""
import math, os
from .study import Study


def compare_studies(older, newer):
    a, b = older.load("measures.json"), newer.load("measures.json")
    ma, mb = a["meta"], b["meta"]
    rows, skipped = [], []
    for k in sorted(set(a["measures"]) & set(b["measures"])):
        x, y = a["measures"][k], b["measures"][k]
        if ma["scan_type"] != mb["scan_type"] and not (ma["scan_type"] in y.get("scan_types", ["MRI"]) and mb["scan_type"] in y.get("scan_types", ["MRI"])):
            skipped.append({"measure": k, "why": "%s and %s are different scan types and this number is not valid across them" % (ma["scan_type"], mb["scan_type"])}); continue
        if x.get("position_sensitive") and (ma["position"] != mb["position"] or "unknown" in (ma["position"], mb["position"])):
            skipped.append({"measure": k, "why": "posture changes this number: %s then %s. Not compared." % (ma["position"], mb["position"])}); continue
        if x["unit"] != y["unit"]:
            continue
        d = y["value"] - x["value"]
        err = math.sqrt(x["error"] ** 2 + y["error"] ** 2)
        big = abs(d) > max(x["error"], y["error"], err)
        rows.append({"measure": k, "before": x["value"], "after": y["value"], "unit": x["unit"], "change": round(d, 2),
                     "error_before": x["error"], "error_after": y["error"], "error_combined": round(err, 2), "above_error": big,
                     "says": "changed by more than both errors: look at both scans with your doctor." if big else "no change beyond the error."})
    out = {"before": {k: ma[k] for k in ("scan_date", "scan_type", "position")}, "after": {k: mb[k] for k in ("scan_date", "scan_type", "position")},
           "rows": rows, "not_compared": skipped, "n_compared": len(rows), "n_changed": sum(r["above_error"] for r in rows),
           "note": "A change counts only if bigger than both errors. Not a diagnosis."}
    newer.save("change.json", out)
    return out
