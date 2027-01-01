# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""python -m ace.pipeline.trace.cuts CONFIG.json: find the openings (cuts) of every part in every scan from its boundary points, one row each in table cut, and the number still open over all scans in component.cuts.
cut(person,aim,scan,tool,cut_no,side,x,y,z,nx,ny,nz,area_mm2,n_points,joins_scan,state,ref_place): x,y,z = middle of the opening (body mm, LPS), nx,ny,nz = direction the part goes on, out through the opening.
A cut is closed when another scan with a different box covers the place just beyond it (same-visit same-box scans do not close each other). ref_place (the place on the generic part) is filled by the next step, not here.
0 open cuts = a whole part; 1 = one real end; 2 = a middle piece; 3 or more = a piece from inside a larger part."""
import sys, os, json, sqlite3, numpy as np
from scipy.spatial import cKDTree, ConvexHull
from . import s2p as run


def boxes(db):
    return {(p, s): (np.array(json.loads(b)), b) for p, s, b in db.execute("SELECT person,scan,box FROM scan WHERE box IS NOT NULL")}


def inside(c, q):
    """q in the (possibly tilted) box with 8 corners c; corner index = 4*a + 2*b + d for the box's own axes a, b, d"""
    o = c[0]; r = q - o
    for ax in (c[4] - o, c[2] - o, c[1] - o):
        t = float(r @ ax) / float(ax @ ax)
        if t < 0 or t > 1: return False
    return True


def work(cfg):
    db = run.connect(cfg)
    db.executescript("CREATE TABLE IF NOT EXISTS cut(person TEXT, aim INT, scan TEXT, tool TEXT, cut_no INT, side TEXT, x REAL, y REAL, z REAL, nx REAL, ny REAL, nz REAL, area_mm2 REAL, n_points INT, joins_scan TEXT, state TEXT, ref_place TEXT);")
    try: db.execute("ALTER TABLE component ADD COLUMN cuts INT")
    except sqlite3.OperationalError: pass
    B = boxes(db); rows = []
    for person, aim, scan, tool in db.execute("SELECT DISTINCT person,aim,scan,tool FROM point WHERE kind='boundary'").fetchall():
        P = db.execute("SELECT x,y,z,side FROM point WHERE person=? AND aim=? AND scan=? AND tool=? AND kind='boundary'", (person, aim, scan, tool)).fetchall()
        if len(P) < 8: continue
        xyz = np.array([p[:3] for p in P], float); side = np.array([p[3] for p in P])
        r_ = db.execute("SELECT pixel_mm FROM scan WHERE person=? AND scan=?", (person, scan)).fetchone()
        step = float((r_ and r_[0]) or 1.5) * 3.5       # points of one opening touch within about 3 pixels
        whole = np.array(db.execute("SELECT avg(x),avg(y),avg(z) FROM point WHERE person=? AND aim=? AND scan=? AND tool=? AND IFNULL(kind,'')!='boundary'", (person, aim, scan, tool)).fetchone(), float)
        part = whole if not np.isnan(whole).any() else xyz.mean(0); n = 0      # the middle of the whole part (not of its cut points): the opening's direction points away from it
        for sd in sorted(set(side)):
            q = xyz[side == sd]; t = cKDTree(q); lab = -np.ones(len(q), int); k = 0
            for i in range(len(q)):
                if lab[i] >= 0: continue
                stack = [i]; lab[i] = k
                while stack:
                    j = stack.pop()
                    for m in t.query_ball_point(q[j], step):
                        if lab[m] < 0: lab[m] = k; stack.append(m)
                k += 1
            for c in range(k):
                g = q[lab == c]
                if len(g) < 8: continue
                mid = g.mean(0); _, _, vt = np.linalg.svd(g - mid, full_matrices=False); nrm = vt[2]
                if float(nrm @ (mid - part)) < 0: nrm = -nrm
                try: area = float(ConvexHull((g - mid) @ vt[:2].T).volume)
                except Exception: area = 0.0
                n += 1; rows.append([person, aim, scan, tool, n, sd, *np.round(mid, 1).tolist(), *np.round(nrm, 3).tolist(), round(area, 1), len(g), '', 'open'])
    for r in rows:      # closed by a scan of another box that covers the place just beyond the opening and shows this part
        mine = B.get((r[0], r[2])); mid = np.array(r[6:9]); nrm = np.array(r[9:12])
        for (p, s), (c, b) in B.items():
            if p != r[0] or s == r[2] or (mine and b == mine[1]): continue
            if inside(c, mid + nrm * 8.0) and db.execute("SELECT 1 FROM point WHERE person=? AND aim=? AND scan=? AND IFNULL(kind,'')!='boundary' LIMIT 1", (p, r[1], s)).fetchone():
                r[14] = s; r[15] = 'closed'; break
    with db:
        db.execute("DELETE FROM cut")
        db.executemany("INSERT INTO cut(person,aim,scan,tool,cut_no,side,x,y,z,nx,ny,nz,area_mm2,n_points,joins_scan,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        db.execute("UPDATE component SET cuts=0")
        by = {}
        for r in rows:      # an opening counts once however many same-box scans show it
            if r[15] == 'open': by.setdefault((r[0], r[1]), []).append(np.array(r[6:9]))
        for (p, a), pts in by.items():
            uniq = []
            for q in pts:
                if all(np.linalg.norm(q - u) > 15 for u in uniq): uniq.append(q)
            db.execute("UPDATE component SET cuts=? WHERE person=? AND aim=?", (len(uniq), p, a))
    print(len(rows), 'cuts,', sum(1 for r in rows if r[15] == 'open'), 'open')


if __name__ == '__main__':
    work(json.load(open(sys.argv[1])))
