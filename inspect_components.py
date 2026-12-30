import bpy
from collections import Counter

ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
mesh = ob.data
n = len(mesh.vertices)
parent = list(range(n))


def root(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


for edge in mesh.edges:
    a, b = edge.vertices
    ra, rb = root(a), root(b)
    if ra != rb:
        parent[rb] = ra

parts = {}
for v in mesh.vertices:
    parts.setdefault(root(v.index), []).append(v)
groups = {g.index: g.name for g in ob.vertex_groups}
print("FM_COMPONENT_COUNT", len(parts))
for part in sorted(parts.values(), key=len, reverse=True)[:30]:
    co = [v.co for v in part]
    votes = Counter()
    for v in part:
        for g in v.groups:
            votes[groups[g.group]] += g.weight
    print("FM_COMPONENT", len(part),
          "bbox", [(round(min(p[i] for p in co), 3), round(max(p[i] for p in co), 3)) for i in range(3)],
          "groups", votes.most_common(5))
