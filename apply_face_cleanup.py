"""Apply tested face cleanup to a copy of the reconstructed source asset."""

import bmesh
import bpy
import json
import sys


faces_path, output_path = sys.argv[sys.argv.index("--") + 1:]
with open(faces_path, encoding="utf-8") as fh:
    remove = json.load(fh)
ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
bm = bmesh.new()
bm.from_mesh(ob.data)
bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in remove], context='FACES')
bm.to_mesh(ob.data)
bm.free()
ob.data.update()
bpy.ops.wm.save_as_mainfile(filepath=output_path, copy=True)
print("FM_CLEANED_ASSET", output_path, len(remove), "faces")
