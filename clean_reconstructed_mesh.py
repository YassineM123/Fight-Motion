"""Remove reconstructed mesh faces that bridge independently animated parts."""

import bmesh
import bpy
import json
import sys


args = sys.argv[sys.argv.index("--") + 1:]
out_blend, out_faces, out_preview = args
scene = bpy.context.scene
ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
rest = ob.data
bad = set()
for frame in (1, 30, 48):
    scene.frame_set(frame)
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    posed = ev.to_mesh()
    for poly in rest.polygons:
        ids = poly.vertices[:]
        for i in range(len(ids)):
            a, b = ids[i], ids[(i + 1) % len(ids)]
            old_length = (rest.vertices[a].co - rest.vertices[b].co).length
            new_length = (posed.vertices[a].co - posed.vertices[b].co).length
            if new_length > 0.1 and new_length > 3.0 * max(old_length, 1e-5):
                bad.add(poly.index)
                break
    ev.to_mesh_clear()
print("FM_CLEAN_FACE_COUNT", len(bad))
with open(out_faces, "w", encoding="utf-8") as fh:
    json.dump(sorted(bad), fh)
bm = bmesh.new()
bm.from_mesh(rest)
bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in sorted(bad)], context='FACES')
bm.to_mesh(rest)
bm.free()
rest.update()
bpy.ops.wm.save_as_mainfile(filepath=out_blend, copy=True)
scene.frame_set(30)
scene.render.resolution_percentage = 100
scene.render.filepath = out_preview
bpy.ops.render.render(write_still=True)
