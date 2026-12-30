import bpy
from collections import Counter

ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
mesh = ob.data
groups = {g.index: g.name for g in ob.vertex_groups}
dominant = []
for v in mesh.vertices:
    g = max(v.groups, key=lambda x: x.weight)
    dominant.append(groups[g.group])
counts = Counter()
samples = {}
for face in mesh.polygons:
    names = sorted(set(dominant[i] for i in face.vertices))
    if len(names) > 1:
        key = tuple(names)
        counts[key] += 1
        samples.setdefault(key, face.index)
for key, count in counts.most_common(35):
    print("FM_MIX", count, key, samples[key])
