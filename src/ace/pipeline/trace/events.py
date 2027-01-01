# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""events.py - the one small helper every step of the pipe calls to say what it just made.

One event = one line in the run's database (table event: n, time, person, step, aim/scan, what, ...)
plus the same line in events/log.jsonl, plus (only when the item has a picture or a mesh)
a few bytes in events/pack.bin. The first-load screen only READS these files, as the run goes on:
  events/log.jsonl   one json line per event; the page asks for the bytes after the last line it has
  events/pack.bin    small pictures / meshes / outline points, read by (off, len)
Nothing here needs a server beyond the one that hosts the page (plain static files, Range requests).

All coordinates written here are in the PAGE frame (mm): page = (x, z, -y) of the scanner (LPS) frame,
so the screen computes nothing: no data, nothing drawn.

Use from a step:
    from ace.pipeline.trace.events import Run
    run = Run("RUNFOLDER/events", person="PERSON", run="one-run")
    run.slice(scan="s01", n=1, origin=o, u=u, v=v, size=(384, 312), png_bytes=small_picture)      # lands at its header place
    run.outline(scan="s01", n=1, rings=[(aim, kind, [[x,y,z],...]), ...], step="bones-traced")
    run.size(aim=2559, kind="bone", name="vertebrae_C1", centre=c, axes=3x3, ext=(e1,e2,e3))      # simple stand-in shape
    run.mesh(aim=2559, kind="bone", level=2, verts=Nx3, tris=Mx3, step="reference placed")          # a part, replaced by its better version
    run.marker(...), run.line(...), run.shift(scan=..., matrix=4x4), run.missing(step, what), run.say(step, what), run.finished()
CLI:  python -m ace.pipeline.trace.events show EVENTSDIR [N]     (last N lines)
"""
import json, os, sqlite3, struct, sys, time
import numpy as np

LEVELS = {0: "data", 1: "whole body (stick figure)", 2: "areas", 3: "components", 4: "surface"}

# which stand-in shape a KIND gets, from the size table only (no part names in the code).
# long = longest extent is at least LONG_RATIO times the middle one. A setting, not a rule of the body.
SHAPE_BY_KIND = {"bone": "cyl-if-long", "muscle": "cyl-if-long", "vessel": "cyl", "nerve": "cyl",
                 "disc": "ell", "organ": "ell", "joint": "ell"}
LONG_RATIO = 1.8


def to_page(a):
    """scanner LPS mm -> page frame mm; works on (3,) and (N,3)."""
    a = np.asarray(a, float)
    return np.stack([a[..., 0], a[..., 2], -a[..., 1]], -1)


def _r(a, k=2):
    return np.round(np.asarray(a, float), k).tolist()


class Run:
    def __init__(self, folder, person="person", run="run", live=True, start_clock=None):
        self.dir = folder
        os.makedirs(folder, exist_ok=True)
        self.person, self.run_name = person, run
        self.log_path = os.path.join(folder, "log.jsonl")
        self.pack_path = os.path.join(folder, "pack.bin")
        self.db = sqlite3.connect(os.path.join(folder, "events.db"), check_same_thread=False)
        self.db.execute("""create table if not exists event(n integer primary key, t real, time text, person text,
            step text, aim int, scan text, what text, kind text, level int, key text, run text, basis text,
            file text, off int, len int, data text)""")
        row = self.db.execute("select max(n) from event").fetchone()
        self.n = row[0] or 0
        self.t = 0.0 if self.n == 0 else self.db.execute("select max(t) from event").fetchone()[0]
        self.clock = start_clock
        if not os.path.exists(self.log_path) or os.path.getsize(self.log_path) == 0:
            with open(self.log_path, "w") as f:
                f.write(json.dumps({"header": 1, "person": person, "live": bool(live), "frame": "page mm = (x, z, -y) of scanner LPS",
                                    "levels": LEVELS}) + "\n")
        self.pack = open(self.pack_path, "ab")
        self.pack_off = os.path.getsize(self.pack_path)

    # ---- writing
    def _blob(self, b):
        if not b:
            return None, None
        off = self.pack_off
        self.pack.write(b)
        self.pack.flush()
        self.pack_off += len(b)
        return off, len(b)

    def add(self, step, what, kind="say", t=None, seconds=None, aim=None, scan=None, level=0, key=None, data=None,
            blob=None, basis="measured", time_text=None, person=None, run=None):
        """t = seconds since the run's first event (default: now - start). seconds = how long the step really took (None = not known)."""
        self.n += 1
        if t is None:
            if self.clock is None:
                self.clock = time.time()
            t = time.time() - self.clock
        self.t = max(self.t, t)
        off, ln = self._blob(blob)
        d = dict(data or {})
        if seconds is not None:
            d["seconds"] = round(seconds, 2)
        line = {"n": self.n, "t": round(t, 2), "person": person or self.person, "step": step, "aim": aim, "scan": scan,
                "what": what, "kind": kind, "level": level, "key": key, "run": run or self.run_name, "basis": basis}
        if off is not None:
            line.update({"off": off, "len": ln})
        if d:
            line["d"] = d
        wall = time_text or time.strftime("%Y-%m-%d %H:%M:%S")
        self.db.execute("insert into event values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (self.n, t, wall, line["person"], step, aim, scan, what, kind, level, key, line["run"], basis,
                         "pack.bin" if off is not None else None, off, ln, json.dumps(d) if d else None))
        with open(self.log_path, "a") as f:
            f.write(json.dumps(line, separators=(",", ":")) + "\n")
        return self.n

    def commit(self):
        self.db.commit()

    # ---- the kinds of items (all in page mm)
    def say(self, step, what, **k):
        return self.add(step, what, kind="say", **k)

    def missing(self, step, what, level=0, **k):
        """a level or item that does not exist yet: written down as missing, never faked, never drawn."""
        return self.add(step, what, kind="missing", level=level, **k)

    def finished(self, what="the body is built", **k):
        return self.add("finished", what, kind="finished", **k)

    def slice(self, scan, n, origin, u, v, size, png_bytes=None, step="native-scans", what=None, aside=False, **k):
        """one picture lands at the place its file header gives. origin/u/v given in scanner LPS (u, v = mm per pixel)."""
        o = to_page(origin)
        U = to_page(np.asarray(u) * size[0])
        V = to_page(np.asarray(v) * size[1])
        d = {"o": _r(o, 1), "U": _r(U, 1), "V": _r(V, 1), "px": list(size), "place": "header"}
        if aside:
            d["aside"] = True
        return self.add(step, what or f"slice {n} of {scan} lands in its place", kind="slice", scan=scan,
                        key=f"slice:{scan}:{n}", level=0, data=d, blob=png_bytes, **k)

    def outline(self, scan, n, rings, step="bones-traced", what=None, **k):
        """rings = [(aim, kind, Nx3 page-frame points)]. Points go in the pack as float32, the line says how many per ring."""
        buf, meta = [], []
        for aim, kind, pts in rings:
            p = np.asarray(pts, np.float32)
            buf.append(p.tobytes())
            meta.append([int(aim), kind, len(p)])
        return self.add(step, what or f"outline of {len(rings)} parts traced on slice {n} of {scan}", kind="outline",
                        scan=scan, key=f"outline:{scan}:{n}", level=0, data={"rings": meta, "slice": n},
                        blob=b"".join(buf), **k)

    def size(self, aim, kind, name, centre, axes, ext, step="sizes", volume=None, **k):
        """stand-in shape for one part from the size table: centre, axes (3x3 rows, scanner LPS), ext (3 full lengths, mm)."""
        e = sorted(ext, reverse=True)
        how = SHAPE_BY_KIND.get(kind, "ell")
        shape = "cyl" if how == "cyl" or (how == "cyl-if-long" and e[0] >= LONG_RATIO * max(e[1], 1e-6)) else "ell"
        A = np.asarray(axes, float).reshape(3, 3)
        Ap = to_page(A)  # rows are directions: same linear map
        d = {"k": kind, "shape": shape, "c": _r(to_page(centre), 1), "axes": _r(Ap, 4), "ext": _r(ext, 1)}
        if volume is not None:
            d["ml"] = round(volume, 1)
        return self.add(step, f"simple {'cylinder' if shape == 'cyl' else 'ellipsoid'} for {name}", kind="size", aim=aim,
                        key=f"part:{aim}:shape", level=0, data=d, **k)

    def marker(self, aim, kind, name, point, step="markers", level=1, **k):
        return self.add(step, f"marker on {name}", kind="marker", aim=aim, key=f"marker:{aim}:{name}", level=level,
                        data={"p": _r(to_page(point), 1), "k": kind}, **k)

    def line(self, aim, kind, name, points, step="stick-figure", level=1, **k):
        return self.add(step, f"center line of {name}", kind="line", aim=aim, key=f"line:{aim}", level=level,
                        data={"k": kind, "pts": _r(to_page(points), 1)}, **k)

    def mesh(self, aim, kind, level, verts, tris, name="", step="reference placed", what=None, merged=False, **k):
        """a part as a triangle mesh in page mm, positions packed to int16 inside the part's own box."""
        V = np.asarray(verts, float)
        T = np.asarray(tris)
        lo, hi = V.min(0), V.max(0)
        sc = np.where(hi - lo > 0, hi - lo, 1.0)
        q = np.round((V - lo) / sc * 65535 - 32768).astype(np.int16)
        blob = q.tobytes() + T.astype(np.uint16).tobytes()
        return self.add(step, what or f"{name or aim} placed", kind="mesh", aim=aim, key=f"part:{aim}:mesh", level=level,
                        data={"k": kind, "lo": _r(lo, 2), "sc": _r(sc, 2), "nv": len(V), "nt": len(T), "name": name, "merged": bool(merged)},
                        blob=blob, **k)

    def shift(self, scan, matrix, step="line-up", **k):
        """the whole scan set moves to its exact place once markers line it up (4x4, page frame)."""
        return self.add(step, f"scan {scan} moves to its exact place", kind="shift", scan=scan, level=0,
                        data={"m": _r(np.asarray(matrix).reshape(16), 5)}, **k)


def show(folder, last=10):
    L = open(os.path.join(folder, "log.jsonl")).read().splitlines()
    print(len(L) - 1, "events")
    for l in L[-last:]:
        print(l[:220])


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "show":
        show(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10)
    else:
        print(__doc__)
