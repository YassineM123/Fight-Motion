import bpy
import json
import sys

input_path, output_path, rings = sys.argv[sys.argv.index("--") + 1:]
with open(input_path, encoding="utf-8") as fh:
    faces = set(json.load(fh))
mesh = bpy.data.objects["FightMotion | multi-view reconstructed character"].data
adj = [[] for _ in mesh.vertices]
for poly in mesh.polygons:
    for v in poly.vertices:
        adj[v].append(poly.index)
for _ in range(int(rings)):
    verts = {v for i in faces for v in mesh.polygons[i].vertices}
    faces.update(i for v in verts for i in adj[v])
with open(output_path, "w", encoding="utf-8") as fh:
    json.dump(sorted(faces), fh)
print("FM_GROWN_FACES", len(faces))
