# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""Runs INSIDE Blender: blender -b Startup.blend --disable-autoexec --python zanatomy_dump.py -- OUT.pkl
Writes {object name: (top collections, vertices float32 world metres z-up, triangles int32)} of every mesh and curve."""
import sys, pickle, bpy, numpy as np
out = sys.argv[sys.argv.index("--") + 1]
top = {}
def walk(c, chain):
    chain = chain + [c.name]
    for o in c.objects: top.setdefault(o.name, chain)
    for k in c.children: walk(k, chain)
for c in bpy.context.scene.collection.children: walk(c, [])
def show(layer):
    layer.exclude = False; layer.hide_viewport = False; layer.collection.hide_viewport = False
    for k in layer.children: show(k)
show(bpy.context.view_layer.layer_collection)
for o in bpy.data.objects: o.hide_viewport = False
print("showing done, evaluating", flush=True)
dg = bpy.context.evaluated_depsgraph_get(); res = {}
todo = [o for o in bpy.data.objects if o.type in ("MESH", "CURVE")]
for n, o in enumerate(todo):
    if n % 500 == 0: print("object %d of %d" % (n, len(todo)), flush=True)
    e = o.evaluated_get(dg)
    try: m = e.to_mesh()
    except RuntimeError: continue
    if m is None or not len(m.vertices): continue
    m.calc_loop_triangles()
    V = np.empty(len(m.vertices) * 3, np.float32); m.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
    F = np.empty(len(m.loop_triangles) * 3, np.int32); m.loop_triangles.foreach_get("vertices", F); F = F.reshape(-1, 3)
    M = np.array(e.matrix_world, np.float32); V = V @ M[:3, :3].T + M[:3, 3]
    if len(F): res[o.name] = (top.get(o.name, []), V.astype(np.float32), F)
    e.to_mesh_clear()
pickle.dump(res, open(out, "wb"), protocol=4)
print("DUMPED", len(res))
