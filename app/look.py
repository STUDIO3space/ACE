#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. Credit: Jamie Moshe Straz, AIA.
# License: ACE LICENSE (see LICENSE). For education only. Not medical advice.
"""look: opens the ACE viewer in your browser. Only this computer can reach it, and nothing is sent anywhere.

    python look.py                  your newest scans on the standard body, or the standard body alone
    python look.py FOLDER           one folder that ace.py made

The standard body is not in this program. The first time, the page says what to get and has one button,
"Get the materials": it shows name, size and license, then downloads from the official places to your own computer.
"""
import functools, json, os, sys, threading, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__)); VIEWER = os.path.join(HERE, "viewer")
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
from ace import materials as M            # standard library only
PEOPLE = os.path.join(os.path.expanduser("~"), "ACE", "people")


def person_of(args):
    """-> the person folder to show (None = the standard body alone), and what to call it"""
    if args:
        for p in (os.path.join(args[0], "person"), args[0]):
            if os.path.isfile(os.path.join(p, "scans.json")):
                return os.path.abspath(p), "your scans"
        sys.exit("No scans.json in %s. Give the folder that ace.py made." % args[0])
    mine = [os.path.join(PEOPLE, n, "person") for n in (os.listdir(PEOPLE) if os.path.isdir(PEOPLE) else [])]
    mine = [p for p in mine if os.path.isfile(os.path.join(p, "scans.json"))]
    if mine:
        return max(mine, key=lambda p: os.path.getmtime(os.path.join(p, "scans.json"))), "your newest scans"
    return None, "the standard body alone, because no scans were brought in yet"


JOB = {"running": False, "finished": False, "built": False, "say": ""}


def api_items():
    data = M.load_list()
    out = []
    for it in data["items"]:
        a = it.get("access") or {}
        out.append({"id": it["id"], "name": it["name"], "used_for": it.get("used_for"), "size_bytes": it.get("size_bytes"), "license": it.get("license"),
                    "credit": it.get("credit"), "official_page": it.get("official_page"), "access": a, "default": bool(it.get("default")),
                    "can_download": not a.get("needs_account") and bool(M.item_files(it)), "status": M.status(it)})
    return {"read_on": data.get("read_on"), "items": out}


def start_get(ids):
    if JOB["running"]:
        return
    JOB.update(running=True, finished=False, built=False, say="Starting")
    def work():
        try:
            data = M.load_list(); items = M.pick(data, ids)
            res = M.get(items, say=lambda s: JOB.update(say=s))
            bad = [k for k, v in res.items() if v.startswith("failed")]
            from ace.stdbuild import build_all, built_ok
            if any(v == "done" for v in res.values()) or built_ok():
                JOB.update(say="Building the standard body on your computer")
                build_all(None, say=lambda s: JOB.update(say=s))
            JOB.update(built=built_ok(), say=("Some failed: " + "; ".join(res[k] for k in bad) + ". Press again to go on.") if bad else "Done.")
        except Exception as e:
            JOB.update(say="Stopped: %s. Press the button again to go on from where it stopped." % e)
        finally:
            JOB.update(running=False, finished=True)
    threading.Thread(target=work, daemon=True).start()


def server(person, port=0):
    class H(SimpleHTTPRequestHandler):
        extensions_map = dict(SimpleHTTPRequestHandler.extensions_map, **{".js": "text/javascript", ".wasm": "application/wasm"})

        def log_message(self, *a):
            pass

        def translate_path(self, path):
            clean = path.split("?", 1)[0].split("#", 1)[0]
            if clean.startswith("/std/"):                     # the standard body, built on this computer
                self.directory = os.path.join(M.home(), "built", "std")
                return super().translate_path(clean[len("/std"):])
            inside = clean.startswith("/person/") and person
            self.directory = person if inside else VIEWER
            return super().translate_path(clean[len("/person"):] if inside else clean)

        def _json(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            p = self.path.split("?", 1)[0]
            if p == "/api/materials":
                return self._json(api_items())
            if p == "/api/materials/progress":
                return self._json(JOB)
            return super().do_GET()

        def do_POST(self):
            if self.path.split("?", 1)[0] != "/api/materials/get":
                return self.send_error(404)
            try:
                ids = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}").get("ids") or ["default"]
                ids = [i for i in ids if isinstance(i, str)]
            except ValueError:
                return self.send_error(400)
            start_get(ids)
            return self._json({"started": True})

        def list_directory(self, path):
            self.send_error(404)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()
    return ThreadingHTTPServer(("127.0.0.1", port), functools.partial(H, directory=VIEWER))


def main(args):
    if "-h" in args or "--help" in args:
        print(__doc__); return 0
    if not os.path.isdir(VIEWER):
        sys.exit("The viewer is not here: %s" % VIEWER)
    person, what = person_of(args)
    s = server(person); url = "http://127.0.0.1:%d/index.html?nosw=1%s" % (s.server_address[1], "" if person else "&person=0")
    print("Showing %s: %s\nFor education only. Not medical advice.\nClose this window to stop." % (what, url), flush=True)
    threading.Timer(0.5, webbrowser.open, (url,)).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
