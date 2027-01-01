# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""The materials getter, against a small local server that serves made-up bytes (no real source, no real scan):
the card shows name, size and license first; a stopped download goes on; a wrong checksum is refused; an item that needs an
account or an agreement is only shown as a link and never fetched; the list itself has what every row must have."""
import hashlib, http.server, json, os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from ace import materials as M

BLOB = bytes(range(256)) * 4000            # about 1 MB of made-up bytes
HITS = []


class H(http.server.BaseHTTPRequestHandler):
    cut = {"on": False}

    def log_message(self, *a):
        pass

    def do_GET(self):
        HITS.append(self.path)
        start = 0
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
        body = BLOB[start:]
        self.send_response(206 if rng else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if H.cut["on"] and not rng:                  # the connection drops half way, once
            H.cut["on"] = False
            self.wfile.write(body[:len(body) // 2]); self.wfile.flush(); self.connection.close(); return
        self.wfile.write(body)


def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, "http://127.0.0.1:%d/blob" % s.server_address[1]


def item(url, sha=None, **kw):
    f = {"name": "blob.bin", "url": url, "bytes": len(BLOB)}
    if sha:
        f["sha256"] = sha
    return dict({"id": "t", "name": "Made-up set", "used_for": "a test", "official_page": "https://example.org/", "license": "CC0 test",
                 "credit": "nobody", "size_bytes": len(BLOB), "folder": "t", "files": [f]}, **kw)


def test_card_first_and_resume(tmp_path):
    s, url = serve()
    try:
        it = item(url, hashlib.sha256(BLOB).hexdigest())
        card = M.card(it, str(tmp_path))
        assert "Made-up set" in card and "CC0 test" in card and "MB" in card and "missing" in card and not HITS    # nothing fetched to show the card
        H.cut["on"] = True
        res = M.get([it], str(tmp_path), say=lambda s: None)
        assert res == {"t": "done"}, res
        assert open(M.file_path(it, it["files"][0], str(tmp_path)), "rb").read() == BLOB
        assert M.status(it, str(tmp_path)) == "here"
        assert any(h for h in HITS) and json.load(open(M.lock_path(str(tmp_path))))["t/blob.bin"]["checked_against"] == "published sha256"
    finally:
        s.shutdown()


def test_resume_from_part_file(tmp_path):
    s, url = serve()
    try:
        it = item(url, hashlib.sha256(BLOB).hexdigest())
        p = M.file_path(it, it["files"][0], str(tmp_path)); os.makedirs(os.path.dirname(p))
        open(p + ".part", "wb").write(BLOB[:300000])
        assert M.status(it, str(tmp_path)) == "partly"
        assert M.get([it], str(tmp_path), say=lambda s: None) == {"t": "done"}
        assert open(p, "rb").read() == BLOB
    finally:
        s.shutdown()


def test_wrong_checksum_refused(tmp_path):
    s, url = serve()
    try:
        it = item(url, "0" * 64)
        res = M.get([it], str(tmp_path), say=lambda s: None)
        assert res["t"].startswith("failed") and "checksum" in res["t"]
        assert not os.path.exists(M.file_path(it, it["files"][0], str(tmp_path)))
    finally:
        s.shutdown()


def test_account_item_is_only_a_link(tmp_path):
    n = len(HITS)
    it = item("http://127.0.0.1:9/never", access={"needs_account": True, "what_to_do": "sign the agreement on the official page"})
    res = M.get([it], str(tmp_path), say=lambda s: None)
    assert res["t"].startswith("by hand") and "official page" in res["t"] and len(HITS) == n
    assert M.status(it, str(tmp_path)) == "by hand"


def test_the_list_is_complete():
    data = M.load_list()
    ids = [i["id"] for i in data["items"]]
    assert len(ids) == len(set(ids)) and data["items"]
    for i in data["items"]:
        for k in ("name", "used_for", "official_page", "license", "credit", "folder"):
            assert i.get(k), (i["id"], k)
        assert "size_bytes" in i
        for f in M.item_files(i):
            assert f["url"].startswith("https://") and f["name"] and "bytes" in f, (i["id"], f)
