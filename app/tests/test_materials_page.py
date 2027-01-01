# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
"""The "Get the materials" button in a real browser, against a made-up list and a local server (no real source, no real scan).
Catches what a unit test cannot: the page's own touch handlers once swallowed every tap on the panel. Skipped if playwright is not installed."""
import hashlib, http.server, json, os, sys, threading, time
import pytest
pw = pytest.importorskip("playwright.sync_api")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLOB = b"made-up bytes " * 20000


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", str(len(BLOB))); self.end_headers(); self.wfile.write(BLOB)


def test_button_gets_the_material(tmp_path, monkeypatch):
    if sys.platform == "win32":
        import asyncio; asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())      # playwright starts the browser as a subprocess
    src = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=src.serve_forever, daemon=True).start()
    lst = {"read_on": "test", "items": [{"id": "made-up", "name": "Made-up set", "used_for": "test", "official_page": "https://example.org/", "license": "CC0 test",
            "credit": "nobody", "folder": "mu", "default": True, "size_bytes": len(BLOB), "access": {"needs_account": False},
            "files": [{"name": "x.bin", "url": "http://127.0.0.1:%d/x" % src.server_address[1], "bytes": len(BLOB), "sha256": hashlib.sha256(BLOB).hexdigest()}]},
           {"id": "account-one", "name": "Needs an agreement", "used_for": "test", "official_page": "https://example.org/agree", "license": "its own terms", "credit": "someone",
            "folder": "ac", "size_bytes": None, "access": {"needs_account": True, "what_to_do": "sign the agreement at the official page"}, "files": []}]}
    lp = tmp_path / "list.json"; lp.write_text(json.dumps(lst))
    monkeypatch.setenv("ACE_MATERIALS_LIST", str(lp)); monkeypatch.setenv("ACE_MATERIALS", str(tmp_path / "mat"))
    import importlib
    import look                              # puts src/ first on the path (app/ace.py is another thing with the same name)
    importlib.reload(look.M)                 # read the made-up list
    s = look.server(None); threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page(viewport={"width": 390, "height": 844})
            pg.goto("http://127.0.0.1:%d/index.html?nosw=1&person=0" % s.server_address[1]); pg.wait_for_selector("#materials")
            text = pg.inner_text("#materials")
            assert "Made-up set" in text and "CC0 test" in text and "MB" in text or "KB" in text      # name, size and license first
            assert "sign the agreement at the official page" in text                                   # only the link and what to do
            assert pg.locator("input[type=checkbox]").count() == 1                                      # nothing to tick for the one that needs an agreement
            box = pg.locator('input[data-id="made-up"]'); box.uncheck(); assert not box.is_checked()     # taps reach the panel
            box.check()
            pg.click("#mget")
            for _ in range(60):
                if (tmp_path / "mat" / "mu" / "x.bin").is_file():
                    break
                time.sleep(0.25)
            assert (tmp_path / "mat" / "mu" / "x.bin").read_bytes() == BLOB
            b.close()
    finally:
        s.shutdown(); src.shutdown()
