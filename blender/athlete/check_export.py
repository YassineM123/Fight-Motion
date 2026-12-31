"""Opens a deliverable in an empty scene and reports what another program would see.   blender -b --factory-startup --python check_export.py -- file"""
import os
import sys

import bmesh
import bpy
import numpy as np

f = sys.argv[sys.argv.index("--") + 1]; ext = os.path.splitext(f)[1]
if ext == ".blend":
    bpy.ops.wm.open_mainfile(filepath=f)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    (bpy.ops.import_scene.fbx if ext == ".fbx" else bpy.ops.import_scene.gltf)(filepath=f)
arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]; meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith("FM_")]
P = np.vstack([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in meshes]); lo, hi = P.min(0), P.max(0)
print("FM_CHECK %s %.1f MB" % (os.path.basename(f), os.path.getsize(f) / 1e6), "bones", len(arm.data.bones), "deform", sum(b.use_deform for b in arm.data.bones), "size m", np.round(hi - lo, 4), "lowest z %.4f" % lo[2], "scale", tuple(round(s, 4) for s in arm.scale))
for o in meshes:
    me = o.data; bm = bmesh.new(); bm.from_mesh(me); w = np.array([sum(g.weight for g in v.groups if o.vertex_groups[g.group].name in arm.data.bones) for v in me.vertices]); inf = max(sum(o.vertex_groups[g.group].name in arm.data.bones for g in v.groups) for v in me.vertices)
    print("FM_CHECK   %-14s v %6d f %6d quads %6d tris %6d ngons %d  open edges %4d  nonmanifold %d  loose %d  zero-area %d  weights %.3f..%.3f  max influences %d  uv %s  images %s" % (o.name, len(me.vertices), len(me.polygons), sum(len(p.vertices) == 4 for p in me.polygons), sum(len(p.vertices) == 3 for p in me.polygons), sum(len(p.vertices) > 4 for p in me.polygons),
          sum(e.is_boundary for e in bm.edges), sum(len(e.link_faces) > 2 for e in bm.edges), sum(not v.link_faces for v in bm.verts), sum(q.calc_area() < 1e-10 for q in bm.faces), w.min(), w.max(), inf, [u.name for u in me.uv_layers],
          sorted({(n.image.name.split(".")[0], tuple(n.image.size)) for m in me.materials if m for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image})))
    bm.free()
arm.data.pose_position = 'POSE'
