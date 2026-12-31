"""Stage 8: preview renders of the delivered file (Cycles, dark studio).

    blender -b FM_Athlete.blend --python s8_render.py -- out_dir 1080x1720 front,back,...  [a_pose]"""
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import posing
import studio

a = sys.argv[sys.argv.index("--") + 1:]; out, (W, H), views = os.path.abspath(a[0]), (int(v) for v in a[1].split("x")), a[2].split(","); ap = "a_pose" in a
rig = bpy.data.objects["FM_Rig"]
if rig.animation_data:
    rig.animation_data.action = None
posing.clear(rig) if ap else posing.stance(rig)
cam, piv = studio.setup(W, H, 64, cycles=True); sc = bpy.context.scene; sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGB'; os.makedirs(out, exist_ok=True)
FR = {"top": ((0, -0.02, 0.93), 0.62), "bottom": ((0, -0.03, 0.93), 0.62), "top_front": ((0, 0, 0.98), 1.24), "bottom_front": ((0, 0, 0.90), 1.34)}
for v in views:
    t = time.time(); c, h = FR.get(v, ((0, 0, 0.925), 2.04))
    if v in FR:                                                          # wide frame: the body is seen along its height
        sc.render.resolution_x, sc.render.resolution_y = H, W
    else:
        sc.render.resolution_x, sc.render.resolution_y = W, H
    studio.aim(cam, piv, v, c, h)
    bpy.data.materials["FM_Floor"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.020, 0.0208, 0.0216, 1) if v.startswith("top") else (0.064, 0.0665, 0.069, 1)      # the key light falls straight on the floor seen from above
    if v in FR or ap:                                                    # ortho_scale follows the longer side
        cam.data.ortho_scale = h * max(1.0, sc.render.resolution_x / sc.render.resolution_y)
    sc.render.filepath = os.path.join(out, "FM_Athlete_%s%s.png" % ("A_pose_" if ap else "", v)); bpy.ops.render.render(write_still=True)
    print("FM_RENDER %s %.0fs" % (v, time.time() - t), flush=True)
