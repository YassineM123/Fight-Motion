"""Fight Motion Combat - multi-angle previews (inside Blender). One render shows the athlete from four sides.

  sheet: blender -b FILE --python preview.py -- --sheet DIR --only A,B [--n 6]     (still frames, for review)
  video: blender -b FILE --python preview.py -- --video DIR --part 0/3             (every frame, 60 fps)
"""
import math
import os
import subprocess
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

VIEWS = (("FRONT", 0), ("3/4", 35), ("SIDE", 90), ("BACK", 180))
CELL = 1.85
ROW_Y = 60.0


def setup(w, h):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'; sh.color_type = 'TEXTURE'; sh.show_cavity = True; sh.cavity_type = 'BOTH'
    sh.curvature_ridge_factor = 0.4; sh.curvature_valley_factor = 0.9
    sh.show_shadows = True; sh.shadow_intensity = 0.35; sh.show_specular_highlight = False
    sc.display.light_direction = (0.35, 0.45, 0.82)
    sh.background_type = 'WORLD'
    sc.world.color = (0.40, 0.40, 0.41)
    sc.display.render_aa = '8'
    sc.render.use_simplify = True; sc.render.simplify_subdivision_render = 0; sc.render.simplify_subdivision = 0
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = 'Standard'
    char = bpy.data.collections["FM_Character"]
    for o in bpy.data.collections["FM_Studio"].objects:
        o.hide_render = True
    inst = []
    for i, (_, az) in enumerate(VIEWS):
        e = bpy.data.objects.new("VIEW_%d" % i, None)
        e.instance_type = 'COLLECTION'; e.instance_collection = char
        sc.collection.objects.link(e); inst.append(e)
    def quad(name, v, f, cols, idx=None):
        me = bpy.data.meshes.new(name); me.from_pydata(v, [], f)
        for c in cols:
            mt = bpy.data.materials.new(name); mt.diffuse_color = (*c, 1); me.materials.append(mt)
        if idx:
            me.polygons.foreach_set("material_index", idx)
        g = bpy.data.objects.new(name, me); sc.collection.objects.link(g)
        return g
    x0, x1 = -CELL / 2 - 1, CELL * (len(VIEWS) - 0.5) + 1
    quad("floor", [(x0, ROW_Y - 9, -.004), (x1, ROW_Y - 9, -.004), (x1, ROW_Y + 2.4, -.004), (x0, ROW_Y + 2.4, -.004)], [(0, 1, 2, 3)], [(.19, .195, .205)])
    for i in range(1, len(VIEWS)):        # thin lines between the views, in front of everything
        x = CELL * (i - .5)
        quad("line", [(x - .006, ROW_Y - 6, -2), (x + .006, ROW_Y - 6, -2), (x + .006, ROW_Y - 6, 6), (x - .006, ROW_Y - 6, 6)], [(0, 1, 2, 3)], [(.75, .75, .75)])
    # round mat of 20 cm squares, fixed to the world: a sliding foot is visible at once
    for i in range(len(VIEWS)):
        v, f, m, s = [], [], [], 0.2
        for a in range(-5, 5):
            for b in range(-5, 5):
                if math.hypot(a + .5, b + .5) * s < 0.86:
                    n = len(v)
                    v += [(a * s, b * s, 0), ((a + 1) * s, b * s, 0), ((a + 1) * s, (b + 1) * s, 0), (a * s, (b + 1) * s, 0)]
                    f.append((n, n + 1, n + 2, n + 3)); m.append((a + b) % 2)
        inst[i]["grid"] = quad("grid%d" % i, v, f, [(.225, .23, .24), (.175, .18, .19)], m).name
    cam = sc.camera
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = CELL * len(VIEWS); cam.data.shift_x = cam.data.shift_y = 0
    el = math.radians(9)
    tgt = Vector((CELL * (len(VIEWS) - 1) / 2, ROW_Y, 0.94))
    cam.location = tgt + Vector((0, -20 * math.cos(el), 20 * math.sin(el)))
    cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.clip_end = 200
    return inst


def place(inst, center):
    for i, (_, az) in enumerate(VIEWS):
        M = Matrix.Translation((CELL * i, ROW_Y, 0)) @ Matrix.Rotation(math.radians(az), 4, 'Z') @ Matrix.Translation((-center.x, -center.y, 0))
        inst[i].matrix_world = M
        g = bpy.data.objects[inst[i]["grid"]]
        g.matrix_world = Matrix.Translation((CELL * i, ROW_Y, 0)) @ Matrix.Rotation(math.radians(az), 4, 'Z')


def use_action(arm, act):
    arm.animation_data.action = act
    if arm.animation_data.action_slot is None and len(act.slots):
        arm.animation_data.action_slot = act.slots[0]


def path_center(arm, act):
    sc = bpy.context.scene
    pts = []
    for f in np.linspace(act.frame_start, act.frame_end, 7):
        sc.frame_set(int(f)); p = arm.pose.bones["pelvis"].head
        pts.append((p.x, p.y))
    p = np.array(pts); c = (p.min(0) + p.max(0)) / 2
    return Vector((c[0], c[1], 0))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    sc = bpy.context.scene
    arm = bpy.data.objects["FM_Rig"]
    acts = [a for a in bpy.data.actions if a.name.startswith("FM_")]
    only = arg("--only")
    if only:
        acts = [a for a in acts if any(w in a.name for w in only.split(","))]
    k, n = map(int, arg("--part", "0/1").split("/"))
    acts = sorted(acts, key=lambda a: a.name)[k::n]
    sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92
    if "--sheet" in argv:
        out, cnt, w = os.path.abspath(arg("--sheet")), int(arg("--n", 6)), int(arg("--w", 900))
        os.makedirs(out, exist_ok=True)
        inst = setup(w, int(w * 0.285))
        for a in acts:
            use_action(arm, a); place(inst, path_center(arm, a))
            rows = []
            mk = sorted(int(p.frame) for p in a.pose_markers)
            fr = [int(x) for x in arg("--frames").split(",")] if "--frames" in argv else [max(1, f + d) for f in mk for d in (-14, -6, 0, 6)] if "--hits" in argv and mk else np.linspace(a.frame_start, a.frame_end, cnt + 1)[: cnt if a.use_cyclic else cnt + 1]
            for f in fr:
                sc.frame_set(int(round(f)))
                sc.render.filepath = os.path.join(out, "_t.jpg")
                bpy.ops.render.render(write_still=True)
                im = bpy.data.images.load(sc.render.filepath); px = np.empty(im.size[0] * im.size[1] * 4, dtype=np.float32)
                im.pixels.foreach_get(px); rows.append(px.reshape(im.size[1], im.size[0], 4)); bpy.data.images.remove(im)
            A = np.concatenate(rows[::-1], 0)
            o = bpy.data.images.new("s", A.shape[1], A.shape[0]); o.pixels.foreach_set(A.ravel())
            o.file_format = 'JPEG'; o.filepath_raw = os.path.join(out, a.name + ".jpg"); o.save()
        if os.path.exists(os.path.join(out, "_t.jpg")):
            os.remove(os.path.join(out, "_t.jpg"))
        print("FM_SHEETS", len(acts))
        return
    out, ff = os.path.abspath(arg("--video")), arg("--ffmpeg")
    os.makedirs(out, exist_ok=True)
    W, H = 1600, 480
    inst = setup(W, H)
    font = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts", "BarlowCondensed-Bold.ttf").replace("\\", "/").replace(":", "\\:")
    for a in acts:
        dst = os.path.join(out, a.name + ".mp4")
        if os.path.exists(dst) and "--force" not in argv:
            continue
        tmp = os.path.join(out, "_" + a.name); os.makedirs(tmp, exist_ok=True)
        use_action(arm, a); place(inst, path_center(arm, a))
        last = int(a.frame_end) - (1 if a.use_cyclic else 0)
        sc.frame_start, sc.frame_end, sc.frame_step = 1, last, 1
        sc.render.filepath = os.path.join(tmp, "f_")
        bpy.ops.render.render(animation=True)
        txt = "drawtext=fontfile='%s':text='%s':x=16:y=12:fontsize=26:fontcolor=white" % (font, a.name)
        for i, (v, _) in enumerate(VIEWS):
            txt += ",drawtext=fontfile='%s':text='%s':x=%d:y=h-30:fontsize=20:fontcolor=white@0.7" % (font, v, 16 + i * W // 4)
        txt += ",drawtext=fontfile='%s':text='frame %%{eif\\:n+1\\:d} / %d   60 fps':x=w-190:y=14:fontsize=20:fontcolor=white@0.8" % (font, last)
        r = subprocess.run([ff, "-loglevel", "error", "-y", "-framerate", "60", "-i", os.path.join(tmp, "f_%04d.jpg"), "-vf", txt, "-c:v", "libx264",
                            "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst], capture_output=True, text=True)
        if r.returncode:
            print("FM_FFMPEG_ERROR", a.name, r.stderr[-400:]); continue
        for f in os.listdir(tmp):                # frames this script rendered a moment ago
            if f.startswith("f_") and f.endswith(".jpg"):
                os.remove(os.path.join(tmp, f))
        os.rmdir(tmp)
        print("FM_VIDEO", a.name, last, flush=True)


if __name__ == "__main__":
    main()
