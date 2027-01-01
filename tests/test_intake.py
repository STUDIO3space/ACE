# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""Intake tests with SYNTHETIC data only (made here, no real person)."""
import json, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from ace.study import Study
from ace.intake import ingest

APPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<HealthData locale="en_US">
 <Me HKCharacteristicTypeIdentifierDateOfBirth="1990-05-05" HKCharacteristicTypeIdentifierBiologicalSex="HKBiologicalSexFemale" HKCharacteristicTypeIdentifierBloodType="HKBloodTypeNotSet"/>
 <Record type="HKQuantityTypeIdentifierHeight" sourceName="Jane Q Example's iPhone" unit="cm" startDate="2026-01-01 08:00:00 -0500" value="168"/>
 <Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Scale" unit="kg" startDate="2026-01-02 08:00:00 -0500" value="64.2"/>
 <Record type="HKQuantityTypeIdentifierStepCount" sourceName="x" unit="count" startDate="2026-01-02 09:00:00 -0500" value="500"/>
 <Record type="HKQuantityTypeIdentifierStepCount" sourceName="x" unit="count" startDate="2026-01-02 10:00:00 -0500" value="700"/>
</HealthData>"""

FHIR = {"resourceType": "Bundle", "entry": [
    {"resource": {"resourceType": "Patient", "name": [{"family": "Example", "given": ["Jane"]}]}},
    {"resource": {"resourceType": "Observation", "code": {"text": "Body height"}, "effectiveDateTime": "2026-02-03T10:00:00Z",
                  "valueQuantity": {"value": 168, "unit": "cm"}}},
    {"resource": {"resourceType": "Condition", "code": {"coding": [{"code": "M54.2", "display": "Cervicalgia"}]}, "onsetDateTime": "2025-11-01"}}]}


def test_apple_health_zip_synthetic(tmp_path):
    z = tmp_path / "export.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("apple_health_export/export.xml", APPLE_XML)
        f.writestr("apple_health_export/clinical-records/x.json", json.dumps(FHIR))
    st = Study(str(tmp_path / "w"))
    r = ingest(st, str(z))
    assert r["intake"] == "apple-health"
    saved = open(st.path("intake.json"), encoding="utf-8").read()
    assert "Jane" not in saved and "Example" not in saved and "iPhone" not in saved and "1990-05-05" not in saved   # names stripped
    recs = st.load("intake.json")["records"]
    assert any(x["what"] == "body mass" and x["value"] == 64.2 for x in recs)
    assert any(x["kind"] == "condition" and x["code"] == "M54.2" for x in recs)
    assert any(x["what"].startswith("step records") and x["value"] == 2 for x in recs)
    assert st.load("profile.json")["sex"] == "F" and st.load("profile.json")["height_cm"] == 168


def test_fhir_json_and_pdf(tmp_path):
    p = tmp_path / "b.json"; p.write_text(json.dumps(FHIR))
    st = Study(str(tmp_path / "w"))
    assert ingest(st, str(p))["records"] == 2        # Patient resource carries a name: dropped
    q = tmp_path / "r.pdf"; q.write_bytes(b"%PDF-1.4\n%%EOF")
    assert ingest(st, str(q))["intake"] == "pdf"
