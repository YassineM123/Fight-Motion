"""Trim inner glove geometry incorrectly fused to the shorts in source mesh."""

import bmesh
import bpy
import sys

out = sys.argv[sys.argv.index("--") + 1]
ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
groups = {g.index: g.name for g in ob.vertex_groups}
dominant = []
for v in ob.data.vertices:
    group = max(v.groups, key=lambda item: item.weight)
    dominant.append(groups[group.group])
remove = []
for face in ob.data.polygons:
    ids = face.vertices[:]
    if all(dominant[i] in ("LeftHand", "RightHand") for i in ids):
        centre = sum((ob.data.vertices[i].co for i in ids), ob.data.vertices[ids[0]].co.copy() * 0) / len(ids)
        if abs(centre.x) < 0.285 and 0.75 < centre.z < 1.02:
            remove.append(face.index)
print("FM_TRIM_FACES", len(remove))
bm = bmesh.new()
bm.from_mesh(ob.data)
bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in remove], context='FACES')
bm.to_mesh(ob.data)
bm.free()
ob.data.update()
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
