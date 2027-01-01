# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace intake: ONE interface, every source ends in the same internal record.

Level 1 (built): the user uploads whatever they have. Each Intake plug-in says whether it can read a path
(`accepts`) and returns plain Records (`read`). Names are stripped here, before anything is saved.
Level 2 (automatic ingestion from phones/hospitals) and level 3 (images from hospitals) are plans: app/HOW-TO-USE.md.

Record = {"kind": "image-study" | "measurement" | "condition" | "medication" | "document" | "profile",
          "when": "YYYY-MM-DD or ''", "what": "short text", "value": number|null, "unit": "", "code": "", "source": "plug-in name"}
"""
import io, json, os, re, zipfile, datetime
import xml.etree.ElementTree as ET


class Intake:
    name = ""
    accepts_what = ""

    def accepts(self, path):
        raise NotImplementedError

    def read(self, path):
        raise NotImplementedError


def rec(kind, what, source, when="", value=None, unit="", code=""):
    return {"kind": kind, "when": when[:10], "what": what, "value": value, "unit": unit, "code": code, "source": source}


def _names(path):
    if os.path.isdir(path):
        for d, _, fs in os.walk(path):
            for f in fs:
                yield os.path.join(d, f)
    elif zipfile.is_zipfile(path):
        for i in zipfile.ZipFile(path).namelist():
            yield i


def _read(path, name):
    if os.path.isdir(path):
        return open(name, "rb").read()
    return zipfile.ZipFile(path).read(name)


class ImageIntake(Intake):
    """DICOM folder/zip, NIfTI, picture stack: only recorded as an image study; `ace import` does the work."""
    name = "images"
    accepts_what = "DICOM folder or zip, NIfTI, PNG/JPG stack"

    def accepts(self, path):
        low = path.lower()
        if low.endswith((".nii", ".nii.gz")):
            return True
        return any(n.lower().endswith((".dcm", ".nii", ".nii.gz", ".png", ".jpg", ".jpeg")) for n in _names(path)) if (os.path.isdir(path) or low.endswith(".zip")) else False

    def read(self, path):
        from ..importer import detect
        return [rec("image-study", "image study found (%s): run `ace import`" % detect(path), self.name)]


class PdfIntake(Intake):
    """A PDF report is kept as a document on the user's computer. Text is read only if pypdf is installed."""
    name = "pdf"
    accepts_what = "PDF reports"

    def accepts(self, path):
        return path.lower().endswith(".pdf")

    def read(self, path):
        text = ""
        try:
            from pypdf import PdfReader
            text = " ".join((p.extract_text() or "") for p in PdfReader(path).pages)
        except Exception:
            pass
        return [rec("document", "PDF report, %d characters of text read" % len(text), self.name)] + [
            rec("document", s.strip()[:200], self.name) for s in re.split(r"(?<=[.!?])\s+", text)
            if re.search(r"impression|finding|stenosis|herniation|protrusion", s, re.I)][:20]


FHIR_KINDS = {"Observation": "measurement", "Condition": "condition", "MedicationRequest": "medication",
              "MedicationStatement": "medication", "DiagnosticReport": "document", "ImagingStudy": "image-study",
              "Procedure": "document", "Immunization": "document", "AllergyIntolerance": "condition"}


def fhir_resources(obj):
    t = obj.get("resourceType") if isinstance(obj, dict) else None
    if t == "Bundle":
        for e in obj.get("entry", []):
            if isinstance(e.get("resource"), dict):
                yield e["resource"]
    elif t:
        yield obj


def _fhir_text(r):
    for key in ("code", "medicationCodeableConcept", "vaccineCode", "type"):
        c = r.get(key)
        if isinstance(c, dict):
            if c.get("text"):
                return c["text"], (c.get("coding") or [{}])[0].get("code", "")
            if c.get("coding"):
                return c["coding"][0].get("display", ""), c["coding"][0].get("code", "")
    return r.get("description", r["resourceType"]), ""


def read_fhir_obj(obj, source):
    out = []
    for r in fhir_resources(obj):
        kind = FHIR_KINDS.get(r.get("resourceType"))
        if not kind:
            continue  # Patient, Practitioner, Organization ... carry names: dropped, never read into a record
        what, code = _fhir_text(r)
        when = r.get("effectiveDateTime") or r.get("onsetDateTime") or r.get("authoredOn") or r.get("started") or \
            (r.get("period") or {}).get("start", "") or r.get("recordedDate", "") or ""
        vq = r.get("valueQuantity") or {}
        out.append(rec(kind, what, source, when, vq.get("value"), vq.get("unit", ""), code))
    return out


class FhirIntake(Intake):
    name = "fhir"
    accepts_what = "FHIR JSON (a Resource or a Bundle)"

    def accepts(self, path):
        if not path.lower().endswith(".json"):
            return False
        try:
            return "resourceType" in json.load(open(path, encoding="utf-8"))
        except Exception:
            return False

    def read(self, path):
        return read_fhir_obj(json.load(open(path, encoding="utf-8")), self.name)


class AppleHealthIntake(Intake):
    """Apple Health export.zip. Reads export.xml (Record elements) and, if present, FHIR JSON files of the
    export's clinical records folder. Identifying parts are dropped: <Me> keeps only sex and age; source and device names are ignored.
    What the real export holds is in app/HOW-TO-USE.md; this code only reads what exists and says what it found."""
    name = "apple-health"
    accepts_what = "Apple Health export (export.zip)"
    KEEP = {"HKQuantityTypeIdentifierBodyMass": "body mass", "HKQuantityTypeIdentifierHeight": "height",
            "HKQuantityTypeIdentifierBodyMassIndex": "body mass index", "HKQuantityTypeIdentifierHeartRate": "heart rate",
            "HKQuantityTypeIdentifierRestingHeartRate": "resting heart rate", "HKQuantityTypeIdentifierBloodPressureSystolic": "systolic blood pressure",
            "HKQuantityTypeIdentifierBloodPressureDiastolic": "diastolic blood pressure", "HKQuantityTypeIdentifierStepCount": "steps"}

    def accepts(self, path):
        return zipfile.is_zipfile(path) and any(n.endswith("export.xml") for n in zipfile.ZipFile(path).namelist())

    def read(self, path):
        z = zipfile.ZipFile(path)
        out = []
        xml = [n for n in z.namelist() if n.endswith("export.xml")][0]
        daily = {}
        for ev, el in ET.iterparse(io.BytesIO(z.read(xml)), events=("end",)):
            if el.tag == "Me":
                dob = el.get("HKCharacteristicTypeIdentifierDateOfBirth", "")
                sex = {"HKBiologicalSexMale": "M", "HKBiologicalSexFemale": "F"}.get(el.get("HKCharacteristicTypeIdentifierBiologicalSex", ""), "")
                age = None
                if re.match(r"\d{4}-", dob):
                    age = datetime.date.today().year - int(dob[:4])
                if sex:
                    out.append(rec("profile", "sex", self.name, value=None, unit=sex))
                if age is not None:
                    out.append(rec("profile", "age (years, from birth year only)", self.name, value=age, unit="years"))
                el.clear()
            elif el.tag == "Record" and el.get("type") in self.KEEP:
                t = el.get("type")
                if t == "HKQuantityTypeIdentifierStepCount":  # too many: keep a count only
                    daily["steps"] = daily.get("steps", 0) + 1
                else:
                    try:
                        out.append(rec("measurement", self.KEEP[t], self.name, el.get("startDate", ""), float(el.get("value")), el.get("unit", "")))
                    except (TypeError, ValueError):
                        pass
                el.clear()
        if daily:
            out.append(rec("measurement", "step records present (not listed one by one)", self.name, value=daily["steps"], unit="records"))
        for n in z.namelist():
            if n.lower().endswith(".json") and "clinical" in n.lower():
                try:
                    out += read_fhir_obj(json.loads(z.read(n)), self.name)
                except Exception:
                    pass
        return out


INTAKES = [ImageIntake(), PdfIntake(), FhirIntake(), AppleHealthIntake()]


def ingest(study, path):
    """Pick the intake that accepts the path, strip names, save intake.json (appends)."""
    for it in INTAKES[::-1]:   # most specific first: Apple Health, FHIR, PDF, images
        if it.accepts(path):
            records = it.read(path)
            old = study.load("intake.json", {"records": []})
            old["records"] += records
            study.save("intake.json", old)
            prof = {}
            for r in records:
                if r["kind"] == "profile" and r["what"] == "sex":
                    prof["sex"] = r["unit"]
                if r["kind"] == "profile" and r["what"].startswith("age"):
                    prof["age"] = r["value"]
                if r["kind"] == "measurement" and r["what"] == "height" and r["value"]:
                    prof["height_cm"] = r["value"] * (100 if r["unit"] == "m" else 1) if r["unit"] in ("m", "cm") else None
            prof = {k: v for k, v in prof.items() if v is not None}
            if prof:
                cur = study.load("profile.json", {})
                cur.update({k: v for k, v in prof.items() if k not in cur})
                study.save("profile.json", cur)
            return {"intake": it.name, "records": len(records), "kinds": sorted({r["kind"] for r in records})}
    raise ValueError("ACE does not know this file. It reads: " + "; ".join(i.accepts_what for i in INTAKES))
