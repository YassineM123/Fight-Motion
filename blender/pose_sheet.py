"""Fight Motion - pose sheet / illustration renderer (run inside Blender).

  blender -b assets/fm_base.blend --python pose_sheet.py -- --out DIR [--mode sheet|cards]
      [--ids jab,cross] [--size 512] [--stance orthodox]

sheet : for every technique, renders the impact pose from the front-quarter
        and from the side (used to review and tune the motion library).
cards : renders one clean line-art style card per technique on a light
        background (used by the overlay system as instructional illustrations).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from fm_core import motion  # noqa: E402
import fm_rig  # noqa: E402
from build_base import args_after_dashes  # noqa: E402


def place_camera(cam, azimuth, distance, height, target_z, lens=50.0, facing=0.0):
    a = math.radians(azimuth)
    cam.location = (distance * math.sin(a), -distance * math.cos(a), height)
    cam.rotation_euler = (Vector((0, 0, target_z)) - Vector(cam.location)).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens


def impact_pose(lib, tid, stance):
    tl = motion.Timeline(lib, stance=stance, idle=0.0)
    tl.technique(tid)
    return tl.pose_at(tl.events[0]["t_impact"] + 1e-4)


def main():
    args = args_after_dashes()
    out = os.path.abspath(args["out"])
    os.makedirs(out, exist_ok=True)
    mode = args.get("mode", "sheet")
    size = int(args.get("size", 512))
    stance = args.get("stance", "orthodox")
    lib = motion.load_library(args.get("library"))
    ids = args["ids"].split(",") if args.get("ids") else list(lib["techniques"].keys())
    scene = bpy.context.scene
    arm = bpy.data.objects["FM_Rig"]
    rig = fm_rig.Rig(arm)
    cam = scene.camera
    scene.render.image_settings.file_format = 'PNG'
    scene.render.film_transparent = False

    if mode == "cards":
        arena = bpy.data.collections.get("FM_Arena")
        if arena:
            arena.hide_render = True
        scene.render.engine = 'BLENDER_WORKBENCH'
        sh = scene.display.shading
        sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'
        sh.show_object_outline = True; sh.object_outline_color = (0.05, 0.05, 0.06)
        sh.show_cavity = True; sh.cavity_type = 'BOTH'
        sh.curvature_ridge_factor = 1.4; sh.curvature_valley_factor = 1.6
        sh.show_shadows = False
        scene.display.render_aa = '16'
        scene.render.film_transparent = True
        scene.render.resolution_x = scene.render.resolution_y = size
        for ob in bpy.data.objects:      # flat-shaded cards: logo prints would show as plain rectangles
            if ob.name.startswith("FM_Print_"):
                ob.hide_render = True
        for name in ("FM_Shirt", "FM_Shorts", "FM_Gloves", "FM_Shin", "FM_Strap", "FM_Instep", "FM_Body"):
            ob = bpy.data.objects.get(name)
            if ob:
                for slot in ob.material_slots:
                    slot.material.diffuse_color = (0.93, 0.93, 0.93, 1) if name in ("FM_Body",) else \
                        (0.22, 0.22, 0.24, 1) if name in ("FM_Shorts", "FM_Gloves", "FM_Shin", "FM_Strap", "FM_Instep") else (0.8, 0.8, 0.82, 1)
        poses = [("guard", motion.Timeline(lib, stance=stance, idle=0.0).pose_at(0.0))]
        poses += [(tid, impact_pose(lib, tid, stance)) for tid in ids]
        for tid, pose in poses:
            Hd = rig.apply(pose)
            bpy.context.view_layer.update()
            chest = Hd["spine_03"]
            arm.rotation_euler = (0, 0, math.radians(float(args.get("facing", 62))))
            place_camera(cam, 0.0, 3.3, 1.35, 1.14, lens=float(args.get("lens", 58)))
            scene.render.filepath = os.path.join(out, "card_%s.png" % tid)
            bpy.ops.render.render(write_still=True)
        print("FM_CARDS_DONE", out)
        return

    # review sheet with the real engine at low cost
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.eevee.taa_render_samples = 8
    scene.render.resolution_x, scene.render.resolution_y = size, int(size * 1.25)
    views = {"front": (float(args.get("az", -35)), 3.6), "side": (-90.0, 3.6), "back": (150.0, 3.6)}
    wanted = args.get("views", "front,side").split(",")
    poses = []
    if not args.get("ids") or "guard" in ids:
        poses.append(("guard", motion.Timeline(lib, stance=stance, idle=0.0).pose_at(0.0)))
    poses += [(tid, impact_pose(lib, tid, stance)) for tid in ids if tid != "guard"]
    if args.get("phases"):
        poses = []
        for tid in ids:
            tl = motion.Timeline(lib, stance=stance, idle=0.0)
            tl.technique(tid)
            n = int(args.get("phases"))
            for i in range(n):
                t = tl.events[0]["t0"] + (tl.events[0]["t1"] - tl.events[0]["t0"]) * i / (n - 1)
                poses.append(("%s_%02d" % (tid, i), tl.pose_at(t)))
    for tid, pose in poses:
        rig.apply(pose)
        for vname in wanted:
            az, dist = views[vname]
            place_camera(cam, az, dist, 1.25, 1.0, lens=45)
            scene.render.filepath = os.path.join(out, "%s_%s.png" % (tid, vname))
            bpy.ops.render.render(write_still=True)
    print("FM_SHEET_DONE", out)


if __name__ == "__main__":
    main()
