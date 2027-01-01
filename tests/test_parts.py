# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
import ast, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ace.segment import _spine_names

TS_CLASSES = ROOT / "src/ace/data/total_mr_classes.json"   # class names of TotalSegmentator task total_mr, read from its package
PARTS = json.loads((ROOT / "src/ace/data/parts.json").read_text(encoding="utf-8"))
FIELDS = ["name", "title", "what_it_is", "what_it_does", "connects_to", "system",
          "standard_id", "sources", "checked"]


def _names():
    sp = _spine_names()
    a = list(sp.values()) if isinstance(sp, dict) else list(sp)
    out = list(json.loads(TS_CLASSES.read_text(encoding="utf-8")).values())
    return a, out


def test_every_part_has_entry():
    a, b = _names()
    names = set(a) | set(b)
    have = {e["name"] for e in PARTS}
    print(f"{len(names & have)} of {len(names)} parts have entries")
    assert names <= have
    assert "muscle group" in have


def test_fields_sources_ids_words():
    for e in PARTS:
        for f in FIELDS:
            assert f in e, (e.get("name"), f)
        assert isinstance(e["checked"], bool)
        if not e["checked"]:
            assert e.get("note")
        assert e["sources"], e["name"]
        for s in e["sources"]:
            assert s["url"].startswith("http") and s["license"] and s["title"]
        std = e["standard_id"]
        assert std["FMA"] is None or re.match(r"^\d+$", std["FMA"])
        assert std["TA2"] is None or re.match(r"^A\d{2}\.", std["TA2"])
        text = json.dumps(e).lower()
        assert not re.search(r"\b(diagnos\w*|treat\w*)\b", text), e["name"]
