import bpy

scene = bpy.context.scene
ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
scene.frame_set(30)
ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
posed = ev.to_mesh()
for threshold in (1.5, 2.0, 2.5, 3.0):
    count = 0
    for poly in ob.data.polygons:
        ids = poly.vertices[:]
        for i in range(len(ids)):
            a, b = ids[i], ids[(i + 1) % len(ids)]
            old = (ob.data.vertices[a].co - ob.data.vertices[b].co).length
            new = (posed.vertices[a].co - posed.vertices[b].co).length
            if new > 0.15 and new > threshold * max(old, 1e-5):
                count += 1
                break
    print("FM_THRESHOLD", threshold, count)
ev.to_mesh_clear()
