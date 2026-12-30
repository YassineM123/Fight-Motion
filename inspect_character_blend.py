import bpy
import json
from collections import Counter

scene = bpy.context.scene
objects = list(bpy.data.objects)
report = {
    "file": bpy.data.filepath,
    "scenes": [s.name for s in bpy.data.scenes],
    "object_types": dict(Counter(o.type for o in objects)),
    "meshes": [],
    "armatures": [],
    "missing_images": [],
    "external_libraries": [lib.filepath for lib in bpy.data.libraries],
}
for o in objects:
    if o.type == "MESH":
        report["meshes"].append({
            "name": o.name,
            "vertices": len(o.data.vertices),
            "polygons": len(o.data.polygons),
            "materials": [m.name if m else None for m in o.data.materials],
            "modifiers": [m.type for m in o.modifiers],
            "parent": o.parent.name if o.parent else None,
            "dimensions": [round(v, 3) for v in o.dimensions],
            "hidden_render": o.hide_render,
        })
    elif o.type == "ARMATURE":
        report["armatures"].append({"name": o.name, "bones": len(o.data.bones)})
for img in bpy.data.images:
    if img.source == "FILE" and not img.packed_file and not img.has_data:
        report["missing_images"].append({"name": img.name, "path": img.filepath})
print("FM_INSPECT_JSON " + json.dumps(report))
