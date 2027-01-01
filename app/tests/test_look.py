# © 2026 Jamie Moshe Straz, AIA. The viewer opens on this computer only, shows the chosen person, and gives out nothing else.
import json, os, sys, threading, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import look


def get(s, path):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (s.server_address[1], path)) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def test_look(tmp_path, monkeypatch):
    mat = tmp_path / "mat"; (mat / "built" / "std").mkdir(parents=True); (mat / "built" / "std" / "std.json").write_text('{"parts": []}')
    monkeypatch.setenv("ACE_MATERIALS", str(mat))
    p = tmp_path / "run" / "person"; p.mkdir(parents=True); (p / "scans.json").write_text('{"scans": [], "mine": true}')
    (tmp_path / "run" / "secret.txt").write_text("no")
    person, _ = look.person_of([str(tmp_path / "run")])
    s = look.server(person); threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        assert s.server_address[0] == "127.0.0.1"
        assert get(s, "/index.html?nosw=1")[0] == 200 and get(s, "/std/std.json")[0] == 200     # the standard body comes from the person's own downloads
        assert json.loads(get(s, "/person/scans.json")[1])["mine"] is True
        for bad in ("/person/../secret.txt", "/person/%2e%2e/secret.txt", "/../ace.py", "/%2e%2e/ace.py", "/person/", "/std/", "/std/../../secret.txt"):
            assert get(s, bad)[0] == 404, bad
    finally:
        s.shutdown()


def test_materials_api(tmp_path, monkeypatch):
    """the button's two doors: the list shows name, size and license before anything is fetched; a missing source is reported, never faked"""
    monkeypatch.setenv("ACE_MATERIALS", str(tmp_path / "mat"))
    s = look.server(None); threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        c, body = get(s, "/api/materials"); data = json.loads(body)
        assert c == 200 and data["items"] and all(i["name"] and i["license"] and "size_bytes" in i for i in data["items"])
        assert all(i["status"] in ("missing", "partly", "here", "by hand") for i in data["items"])
        assert get(s, "/std/std.json")[0] == 404                      # nothing built yet: the page then shows the materials panel
    finally:
        s.shutdown()


def test_standard_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(look, "PEOPLE", str(tmp_path / "nobody"))
    assert look.person_of([])[0] is None
