import bpy

scene = bpy.context.scene
mesh = bpy.data.objects["FightMotion | multi-view reconstructed character"]
scene.frame_set(30)
evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
deformed = evaluated.to_mesh()
groups = {g.index: g.name for g in mesh.vertex_groups}
rows = []
for i, (rest, posed) in enumerate(zip(mesh.data.vertices, deformed.vertices)):
    distance = (posed.co - rest.co).length
    if distance > 0.5:
        weights = sorted(((groups[g.group], round(g.weight, 2)) for g in rest.groups),
                         key=lambda p: -p[1])[:4]
        rows.append((round(distance, 3), i, tuple(round(x, 3) for x in rest.co), weights))
print("FM_DISPLACED", len(rows), "of", len(mesh.data.vertices))
print("FM_LARGEST", sorted(rows, reverse=True)[:25])
evaluated.to_mesh_clear()
