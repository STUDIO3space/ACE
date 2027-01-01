# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""The one start: every module imports, the computer is measured (also with no card), no fixed path or computer name is in the code."""
import importlib, os, pathlib, re, subprocess, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PIPE = ROOT / "src" / "ace" / "pipeline"
MODS = sorted(str(p.relative_to(ROOT / "src")).replace(os.sep, ".")[:-3] for p in PIPE.rglob("*.py") if p.name != "__init__.py")


@pytest.mark.parametrize("mod", MODS)
def test_compiles(mod):
    src = (ROOT / "src" / pathlib.Path(*mod.split("."))).with_suffix(".py").read_text(encoding="utf-8")
    compile(src, mod, "exec")


def test_light_modules_import():
    for m in ("ace.pipeline.hw", "ace.pipeline.settings", "ace.pipeline.start", "ace.pipeline.level1.markers", "ace.pipeline.level1.stick"):
        importlib.import_module(m)


def test_no_card_takes_the_slow_route(monkeypatch):
    monkeypatch.setenv("ACE_DEVICE", "cpu")
    from ace.pipeline import hw
    hw._CACHE.clear()
    assert hw.device(hw.measured()) == "cpu" and hw.torch_device() == "cpu" and hw.workers() >= 1
    hw._CACHE.clear()


def test_person_argument():
    from ace.pipeline.start import parse
    assert parse(["a=/x/y:f"])["a"]["sex"] == "F"
    with pytest.raises(SystemExit): parse(["a=/x/y"])
    with pytest.raises(SystemExit): parse(["a=/x/y:Q"])


def test_dry_run_names_what_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("ACE_REFS", str(tmp_path / "none"))
    from ace.pipeline import start
    assert start.main(["--work", str(tmp_path / "w"), "--dry", "p=%s:M" % (tmp_path / "scans")]) == 1


def test_no_fixed_paths_or_machine_names():
    bad = re.compile(r"[A-Za-z]:[\\/]|/Users/|/Volumes/|/home/", re.I)
    words = os.environ.get("ACE_PRIVATE_WORDS")      # your own computer and tool names, as a regular expression; kept out of the code
    if words: bad = re.compile(bad.pattern + "|" + words, re.I)
    hits = []
    for p in PIPE.rglob("*"):
        if p.suffix in (".py", ".md", ".tsv", ".blk", ".json") and p.is_file():
            for i, l in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if bad.search(l): hits.append("%s:%d" % (p.relative_to(ROOT), i))
    assert not hits, hits[:20]
