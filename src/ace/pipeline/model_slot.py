# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""The model slot: `ace start --model FOLDER`. FOLDER holds model.glb and CATALOG.tsv. Every catalog row (column `aim`, plain `name`) is matched to its mesh BY AIM;
no row without a mesh, no mesh without a row: parts in = parts out, or the slot refuses. No part, sex or person is named here.
A mesh node is found by its name being the aim, starting with `aim_`, or equal to the catalog name. Optional catalog column `sex` (M, F, both/empty) is the list gate.

  load(folder, sex=None)   -> list of {id, name, V, F}
  build(parts, names, folder)  writes model.glb + CATALOG.tsv from a reference (the stand-in until the published woman and the master catalog land)"""
import os, csv


class Bad(Exception):
    pass


def read_catalog(path):
    with open(path, encoding='utf8', newline='') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    if not rows or 'aim' not in rows[0]: raise Bad('CATALOG.tsv needs a column "aim": %s' % path)
    ids = [r['aim'] for r in rows]
    if len(set(ids)) != len(ids): raise Bad('CATALOG.tsv: an aim is used twice')
    return rows


def glb_of(folder):
    """the mesh file of a model folder: model.glb, else the one *.glb there (woman.glb), else none (the path of model.glb, said missing by load)"""
    import glob
    g = os.path.join(folder, 'model.glb')
    if os.path.exists(g): return g
    f = sorted(glob.glob(os.path.join(folder, '*.glb')))
    return f[0] if len(f) == 1 else g


def load(folder, sex=None):
    from ..page import glbio
    g, c = glb_of(folder), os.path.join(folder, 'CATALOG.tsv')
    if not os.path.exists(c): c = os.path.join(folder, 'lists', 'CATALOG.tsv')      # the woman folder keeps its catalog in lists/
    for f in (g, c):
        if not os.path.exists(f): raise Bad('model slot %s: %s is missing' % (folder, os.path.basename(f)))
    rows = read_catalog(c)
    x = os.path.join(folder, 'stand-in-exact.pkl')      # the TEST stand-in only: the reference's own vertices (a Draco glb re-encodes them, and the lock's checks name reference vertex numbers)
    if os.path.exists(x):
        import pickle
        by = {str(p['id']): p for p in pickle.load(open(x, 'rb'))}
        parts = [dict(by[r['aim']], id=int(r['aim']) if r['aim'].lstrip('-').isdigit() else r['aim'], name=r.get('name', r['aim'])) for r in rows
                 if not (sex and r.get('sex', '').strip().upper() not in ('', 'BOTH', sex.upper()))]
        if len(parts) != len(by): raise Bad('model slot: stand-in-exact.pkl and CATALOG.tsv differ: parts in != parts out, not started')
        return parts
    _, nodes = glbio.read_glb(g)
    by_aim, by_name = {}, {}
    for n in nodes:
        by_name[n] = n; by_aim[n.split('_', 1)[0]] = n
    parts, used, miss = [], set(), []
    for r in rows:
        a = r['aim'].strip(); nm = r.get('name', a)
        if sex and r.get('sex', '').strip().upper() not in ('', 'BOTH', sex.upper()): continue      # list gate: the other sex's part is not part of this body
        k = a if a in nodes else by_aim.get(a) or (nm if nm in nodes else None)
        if k is None: miss.append(a); continue
        V, F = nodes[k]; used.add(k); parts.append(dict(id=int(a) if a.lstrip('-').isdigit() else a, name=nm, V=V, F=F))
    if miss: raise Bad('model slot: %d catalog rows have no mesh by aim (first: %s): parts in != parts out, not started' % (len(miss), miss[:5]))
    left = set(nodes) - used
    skipped = [r for r in rows if sex and r.get('sex', '').strip().upper() not in ('', 'BOTH', sex.upper())]
    if len(left) != len(skipped) and left: raise Bad('model slot: %d meshes have no catalog row (first: %s)' % (len(left), sorted(left)[:5]))
    return parts


def build(parts, folder, sex_col=None):
    """a model folder from a reference list: every part in, written complete (the stand-in until the published model lands)."""
    from ..page import glbio
    os.makedirs(folder, exist_ok=True)
    glbio.write_glb(os.path.join(folder, 'model.glb'), [('%s_%s' % (p['id'], p['name']), p['V'], p['F']) for p in parts])
    with open(os.path.join(folder, 'CATALOG.tsv'), 'w', encoding='utf8') as f:
        f.write('aim\tname\n'); [f.write('%s\t%s\n' % (p['id'], p['name'])) for p in parts]
    return len(parts)


if __name__ == '__main__':
    import sys, pickle
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'stand-in':      # python -m ace.pipeline.model_slot stand-in std_parts-F.pkl OUTFOLDER: the stand-in model for a test (NOT the published woman)
        parts = pickle.load(open(a[1], 'rb')); parts = list(parts.values()) if isinstance(parts, dict) else parts
        n = build(parts, a[2]); pickle.dump(parts, open(os.path.join(a[2], 'stand-in-exact.pkl'), 'wb'), protocol=4)
        print('stand-in model: %d parts in %s (model.glb, CATALOG.tsv, stand-in-exact.pkl)' % (n, a[2]))
    else: print(__doc__)
