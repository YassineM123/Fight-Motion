import bpy
from collections import Counter

scene = bpy.context.scene
ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
rest = ob.data
groups = {g.index: g.name for g in ob.vertex_groups}
for frame in (1, 30, 48):
    scene.frame_set(frame)
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    posed = ev.to_mesh()
    bad = []
    votes = Counter()
    for poly in rest.polygons:
        ids = poly.vertices[:]
        lengths = []
        for i in range(len(ids)):
            a, b = ids[i], ids[(i + 1) % len(ids)]
            a0, b0 = rest.vertices[a].co, rest.vertices[b].co
            a1, b1 = posed.vertices[a].co, posed.vertices[b].co
            lengths.append(((a1 - b1).length / max((a0 - b0).length, 1e-5), (a1 - b1).length))
        stretch, posed_length = max(lengths)
        if stretch > 3 and posed_length > 0.1:
            bad.append((poly.index, round(stretch, 1), round(posed_length, 2)))
            for i in ids:
                v = rest.vertices[i]
                if v.groups:
                    g = max(v.groups, key=lambda x: x.weight)
                    votes[groups[g.group]] += 1
    print("FM_STRETCH", frame, "faces", len(bad), "groups", votes.most_common(10), "sample", bad[:10])
    ev.to_mesh_clear()
