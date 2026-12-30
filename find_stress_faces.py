import bpy
import json
import math
import sys

output = sys.argv[sys.argv.index("--") + 1]
arm = bpy.data.objects["FightMotion_Rig"]
for name, angle, axis in (("LeftArm", 55, 1), ("LeftForeArm", 55, 0),
                          ("RightArm", -55, 1), ("RightForeArm", 55, 0)):
    pb = arm.pose.bones[name]
    pb.rotation_mode = 'XYZ'
    angles = [0.0, 0.0, 0.0]
    angles[axis] = math.radians(angle)
    pb.rotation_euler = angles
ob = bpy.data.objects["FightMotion | multi-view reconstructed character"]
ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
posed = ev.to_mesh()
bad = []
for poly in ob.data.polygons:
    ids = poly.vertices[:]
    for i in range(len(ids)):
        a, b = ids[i], ids[(i + 1) % len(ids)]
        old = (ob.data.vertices[a].co - ob.data.vertices[b].co).length
        new = (posed.vertices[a].co - posed.vertices[b].co).length
        if new > 0.15 and new > 1.5 * max(old, 1e-5):
            bad.append(poly.index)
            break
with open(output, 'w', encoding='utf-8') as fh:
    json.dump(bad, fh)
print('FM_STRESS_BAD', len(bad))
ev.to_mesh_clear()
