"""Fight Motion - two-athlete comparison scene (run inside Blender).

  blender -b assets/fm_base.blend --python render_duo.py -- --spec spec.json

The arena, rig solver and render settings are those of render_scene.py; the
character is assets/character/FM_Athlete.blend (athlete_rig.py) or, with
"character": "classic", the old one in fm_base.blend.  The athlete is duplicated, an open octagon is built around
both of them, and the choreography comes from fm_core/duo.py.  No text or logo
is placed in the arena; titles are added afterwards (fm_core/duo_overlay.py).
Frames are PNG files; existing frames are skipped, so a render can be resumed.
"""
import json
import math
import os
import sys
import time

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from fm_core import duo, motion  # noqa: E402
import athlete_rig  # noqa: E402
import fm_rig  # noqa: E402
from build_base import add_area, add_box, add_cyl, add_quad, args_after_dashes, hex_rgb, new_mat  # noqa: E402
from render_scene import joints_world, motion_report, setup_render, verify_against_blender, TRACKED  # noqa: E402

RED = (1.0, 0.045, 0.05)
CAMERA = {"distance": 6.35, "height": 1.42, "target_z": 1.03, "lens": 41.0, "shift_y": -0.006}


def duplicate_athlete(suffix):
    """A second, identical athlete: same mesh data, own rig object."""
    src = bpy.data.objects["FM_Rig"]
    rig = src.copy()
    rig.name = "FM_Rig" + suffix
    coll = bpy.data.collections.new("FM_Character" + suffix)
    bpy.context.scene.collection.children.link(coll)
    coll.objects.link(rig)
    for ob in list(bpy.data.collections["FM_Character"].all_objects) + [o for o in bpy.data.objects if o.name.startswith("FM_Print_")]:
        if ob is src or ob.type != 'MESH' or ob.name + suffix in bpy.data.objects:
            continue
        c = ob.copy()
        c.name = ob.name + suffix
        coll.objects.link(c)
        if c.parent is src:
            c.parent = rig
        for m in c.modifiers:
            if m.type == 'ARMATURE' and m.object is src:
                m.object = rig
    return rig


def bake(arm, script, place, facing, n, fps, solver=fm_rig.Rig, only=None):
    """Keys the whole choreography, or just the frames in `only` (stills: track and local are then dicts by frame index)."""
    rig = solver(arm)
    arm.rotation_mode = 'XYZ'
    arm.location = (place[0], place[1], 0.0)
    arm.rotation_euler = (0.0, 0.0, math.radians(facing))
    if arm.animation_data:
        arm.animation_data_clear()
    M = Matrix.Translation((place[0], place[1], 0.0)) @ Matrix.Rotation(math.radians(facing), 4, 'Z')
    body = bpy.data.objects["FM_Body"]
    head_top = max(v.co.z for v in body.data.vertices) - rig.H0["head"].z
    keyed, prev, track, local = rig.animated_bones(), {}, {}, {}
    rig.apply(script.pose_at(0.0))
    for f in (only or range(1, n + 1)):
        Hd = rig.apply(script.pose_at((f - 1) / fps), frame_no=f, prev=prev, keyed=keyed)
        track[f - 1] = joints_world(rig, Hd, M, head_top)
        local[f - 1] = {k: Hd[k].copy() for k in TRACKED}
    return (rig, track, local) if only else (rig, list(track.values()), list(local.values()))


# --------------------------------------------------------------------------- arena
def build_octagon():
    """Open black octagon around the athletes (the panels between camera and athletes are left out)."""
    for ob in [o for o in bpy.data.collections["FM_Arena"].all_objects[:] if o]:
        if ob.name.startswith(("FM_Post", "FM_Rail", "FM_Fence", "FM_Banner", "FM_Platform", "FM_WallSign", "FM_PostPad")):
            ob.hide_render = True
        if ob.name in ("FM_Key", "FM_Fill", "FM_RimL", "FM_RimR", "FM_Top", "FM_CageGlow", "FM_FloorWash"):
            ob.hide_render = True
    pad, fence, neon = (bpy.data.materials[n] for n in ("FM_Pad", "FM_Fence", "FM_Neon"))
    led = new_mat("FM_Led", (1, 0.05, 0.05, 1), emission=(1.0, 0.03, 0.04, 1), strength=5.0)
    skirt = new_mat("FM_Skirt", (0.012, 0.012, 0.014, 1), rough=0.42, coat=0.15)
    cy, R, top = 0.55, 5.6, 1.95
    pts = [(R * math.cos(math.radians(22.5 + 45 * i)), cy + R * math.sin(math.radians(22.5 + 45 * i))) for i in range(8)]
    for i in range(8):
        (x, y), (x2, y2) = pts[i], pts[(i + 1) % 8]
        if y > cy - 0.5 * R:
            add_cyl("FM_DuoPost%d" % i, (x, y, 0.0), (x, y, top + 0.05), 0.12, pad)
        if 0.5 * (y + y2) < cy - 0.1 * R:            # camera side stays open
            continue
        add_cyl("FM_DuoRailT%d" % i, (x, y, top), (x2, y2, top), 0.085, pad, verts=16)
        mx, my = 0.5 * (x + x2), 0.5 * (y + y2)
        a = math.atan2(y2 - y, x2 - x)
        L = math.hypot(x2 - x, y2 - y)
        nx, ny = -(mx) / math.hypot(mx, my - cy), -(my - cy) / math.hypot(mx, my - cy)      # towards the athletes
        add_box("FM_DuoSkirt%d" % i, (L, 0.10, 0.34), (mx, my, 0.17), skirt, rot_z=a)
        add_box("FM_DuoLedB%d" % i, (L - 0.24, 0.018, 0.022), (mx + nx * 0.06, my + ny * 0.06, 0.352), led, rot_z=a)
        add_box("FM_DuoLedT%d" % i, (L - 0.24, 0.018, 0.018), (mx + nx * 0.088, my + ny * 0.088, top - 0.02), led, rot_z=a)
        add_quad("FM_DuoFence%d" % i, (x, y), (x2, y2), 0.34, top - 0.03, fence)
    # light panels on the back wall behind the cage: depth without any lettering
    for i, x in enumerate((-6.6, -3.3, 3.3, 6.6)):
        foot = 2.39 if abs(x) > 4 else 1.5   # the outer bars end behind the rail, not in the mesh below it
        add_box("FM_DuoWallBar%d" % i, (0.055, 0.05, 4.4 - foot), (x, 11.95, (4.4 + foot) / 2), neon)
    # thin floor line between the two halves of the picture
    add_box("FM_DuoDivider", (0.022, 5.0, 0.004), (0.0, 2.2, 0.002), led)


def light_athletes(quality):
    k = quality.get("duo_lights", {})
    xs = [duo.LAYOUT[w][0] + 0.45 for w in ("beginner", "pro")]
    for i, x in enumerate(xs):
        add_area("DUO_Key%d" % i, (x - 1.9, -3.7, 3.7), (x, 0, 1.15), 330 * k.get("key", 1.0), (1.0, 0.97, 0.94), 2.2)
        rl = add_area("DUO_RimL%d" % i, (x - 1.7, 2.3, 2.6), (x, 0, 1.3), 190 * k.get("rim", 1.0), RED, 1.2)
        rr = add_area("DUO_RimR%d" % i, (x + 1.8, 2.2, 2.4), (x, 0, 1.3), 190 * k.get("rim", 1.0), RED, 1.2)
        rl.data.specular_factor = rr.data.specular_factor = 0.25
        sp = bpy.data.lights.new("DUO_Top%d" % i, 'SPOT')
        sp.energy, sp.spot_size, sp.spot_blend, sp.color = 640 * k.get("top", 1.0), math.radians(46), 0.8, (1.0, 0.97, 0.94)
        sp.shadow_soft_size = 0.3
        so = bpy.data.objects.new("DUO_Top%d" % i, sp)
        bpy.context.scene.collection.objects.link(so)
        so.location = (x + 0.15, 0.9, 4.6)
        so.rotation_euler = (Vector((x, 0, 0.9)) - so.location).to_track_quat('-Z', 'Y').to_euler()
    fill = add_area("DUO_Fill", (0, -5.2, 1.5), (0, 0, 1.0), 60 * k.get("fill", 1.0), (0.84, 0.9, 1.0), 4.5)
    fill.data.specular_factor = 0.3
    back = add_area("DUO_Back", (0, 5.0, 4.4), (0, 4.0, 0), 210 * k.get("back", 1.0), RED, 6.0)
    back.data.specular_factor = 0.1
    # every light is large and soft: finer shadow texels than this only overflow the shadow memory (missing shadows, flicker)
    for li in bpy.data.lights:
        li.shadow_maximum_resolution = max(li.shadow_maximum_resolution, float(quality.get("duo_shadow_res", 0.004)))


# --------------------------------------------------------------------------- props
def lathe(name, rings, mat, bands=(), band_mat=None, seg=40):
    """Closed surface through elliptical rings (z, radius sideways, radius forward, forward offset)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    loops = []
    for z, rx, ry, off in rings:
        loops.append([bm.verts.new((rx * math.cos(2 * math.pi * i / seg), -off + ry * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)])
    for a, b in zip(loops, loops[1:]):
        for i in range(seg):
            f = bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i]))
            zc = 0.25 * sum(v.co.z for v in f.verts)
            f.material_index = 1 if any(lo < zc < hi for lo, hi in bands) else 0
            f.smooth = True
    bm.faces.new(list(reversed(loops[0]))); bm.faces.new(loops[-1])
    bm.normal_update(); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    if band_mat:
        me.materials.append(band_mat)
    s = ob.modifiers.new("Smooth", 'SUBSURF'); s.levels = s.render_levels = 1
    return ob


def smooth_rings(ctrl, n=6):
    """Catmull-Rom through the control rings."""
    out = []
    for i in range(len(ctrl) - 1):
        p0, p1, p2, p3 = ctrl[max(0, i - 1)], ctrl[i], ctrl[i + 1], ctrl[min(len(ctrl) - 1, i + 2)]
        for j in range(n):
            u = j / n
            out.append(tuple(0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u ** 3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    return out + [ctrl[-1]]


def build_dummy(name, xy, facing, hz):
    """Freestanding training dummy: weighted base, spring post, padded torso and head (hz = height of the head centre)."""
    leather = bpy.data.materials.get("DUO_Leather") or new_mat("DUO_Leather", (0.030, 0.030, 0.034, 1), rough=0.42, coat=0.25, sheen=0.05)
    red = bpy.data.materials.get("DUO_RedPad") or new_mat("DUO_RedPad", hex_rgb("#B30F18"), rough=0.45, coat=0.2)
    base_mat = bpy.data.materials.get("DUO_Base") or new_mat("DUO_Base", (0.012, 0.012, 0.014, 1), rough=0.35, coat=0.3)
    root = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(root)
    root.location = (xy[0], xy[1], 0.0); root.rotation_euler = (0, 0, math.radians(facing + 180.0))
    tilt = bpy.data.objects.new(name + "_Tilt", None); bpy.context.scene.collection.objects.link(tilt)
    tilt.parent = root; tilt.location = (0, 0, 0.30)
    base = lathe(name + "_Base", smooth_rings([(0.0, 0.235, 0.235, 0), (0.04, 0.25, 0.25, 0), (0.12, 0.237, 0.237, 0), (0.21, 0.17, 0.17, 0),
                                               (0.30, 0.09, 0.09, 0)], 4), base_mat, ((0.07, 0.092),), red)
    base.parent = root
    s = hz - 1.56
    post = lathe(name + "_Post", [(z, 0.045, 0.045, 0) for z in (-0.06, -0.055, 0.0, 0.15, 0.30, 0.45, 0.58 + s)], base_mat)
    body = lathe(name + "_Body", smooth_rings([
        (0.50, 0.060, 0.060, 0), (0.515, 0.130, 0.100, 0), (0.60, 0.152, 0.112, 0), (0.74, 0.150, 0.108, 0.004), (0.90, 0.176, 0.122, 0.010),
        (1.00, 0.192, 0.124, 0.010), (1.07, 0.190, 0.106, 0.004), (1.115, 0.140, 0.082, 0), (1.145, 0.074, 0.066, 0), (1.175, 0.058, 0.060, 0),
        (1.205, 0.066, 0.074, 0.006), (1.25, 0.080, 0.096, 0.010), (1.31, 0.086, 0.103, 0.010), (1.365, 0.076, 0.090, 0.006),
        (1.40, 0.046, 0.054, 0.002), (1.412, 0.012, 0.014, 0)], 5), leather, ((0.66, 0.695), (1.155, 1.19)), red)
    for ob in (post, body):
        ob.parent = tilt
    body.location.z = s + (1.56 - 0.30 - 1.30)          # head centre of the profile (1.30) at hz
    post.location.z = 0.0
    return root, tilt


def build_ball(name):
    leather = bpy.data.materials.get("DUO_Leather") or new_mat("DUO_Leather", (0.030, 0.030, 0.034, 1), rough=0.42, coat=0.25, sheen=0.05)
    red = bpy.data.materials.get("DUO_RedPad") or new_mat("DUO_RedPad", hex_rgb("#B30F18"), rough=0.45, coat=0.2)
    rope_mat = new_mat("DUO_Rope", (0.10, 0.10, 0.105, 1), rough=0.7)
    pivot = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(pivot)
    r = 0.088
    prof = [(-r * math.cos(math.pi * i / 14), max(0.002, r * math.sin(math.pi * i / 14)), max(0.002, r * math.sin(math.pi * i / 14)), 0.0) for i in range(15)]
    ball = lathe(name + "_Ball", prof, leather, ((-0.020, 0.020),), red)
    rope = lathe(name + "_Rope", [(r * 0.9, 0.007, 0.007, 0), (r + 0.05, 0.007, 0.007, 0), (3.0, 0.007, 0.007, 0)], rope_mat, seg=10)
    cap = lathe(name + "_Cap", [(r * 0.86, 0.022, 0.022, 0), (r + 0.02, 0.016, 0.016, 0)], red, seg=16)
    for ob in (ball, rope, cap):
        ob.parent = pivot
    return pivot


def forward(facing):
    a = math.radians(facing)
    return Vector((math.sin(a), -math.cos(a), 0.0))


def animate_props(scripts, reach, n, fps, facing, only=None, knuckles={}):
    fwd = forward(facing)
    info = {}
    for who in ("beginner", "pro"):
        p = Vector((*duo.LAYOUT[who], 0.0))
        # the face of the dummy sits exactly where the knuckles of the first jab arrive
        d = reach[who]["fwd"] + 0.103 - 0.012 + knuckles.get(who, 0.0)
        side = Vector((-fwd.y, fwd.x, 0.0)) * reach["pro"]["left"]
        c = p + fwd * d + side
        root, tilt = build_dummy("DUO_Dummy_" + who, (c.x, c.y), facing, duo.DUMMY["head_z"])
        pivot = build_ball("DUO_Slip_" + who)
        info[who] = {"dummy": [c.x, c.y], "ball": []}
        parts = [o for o in bpy.data.objects if o.name.startswith("DUO_Dummy_" + who) and o.type == 'MESH']
        ball_parts = [o for o in bpy.data.objects if o.name.startswith("DUO_Slip_" + who) and o.type == 'MESH']
        last_hide = last_vis = None
        for f in (only or range(1, n + 1)):
            t = (f - 1) / fps
            h = duo.dummy_height(t)
            root.location.z = -2.05 * h
            root.keyframe_insert("location", index=2, frame=f)
            b, s = duo.dummy_tilt(t, scripts[who].events)
            tilt.rotation_euler = (math.radians(-b), math.radians(s), 0.0)      # (it faces the athlete: minus = away from the punch)
            tilt.keyframe_insert("rotation_euler", frame=f)
            hide = h > 0.9995
            if hide != last_hide:
                for o in parts:
                    o.hide_render = hide; o.keyframe_insert("hide_render", frame=f)
            last_hide = hide
            x, up, vis = duo.ball_state(t)
            q = p + fwd * x
            pivot.location = (q.x, q.y, duo.BALL["z"] + 0.10 * ((x - 0.67) / 0.51) ** 2 + up)
            lean = math.atan2(x - 0.67, 2.3)                                    # the rope points at its fixing in the ceiling
            pivot.rotation_mode = 'QUATERNION'
            pivot.rotation_quaternion = Vector((0, 0, 1)).rotation_difference((Vector((0, 0, 1)) - fwd * math.tan(lean)).normalized())
            pivot.keyframe_insert("location", frame=f); pivot.keyframe_insert("rotation_quaternion", frame=f)
            if vis != last_vis:
                for o in ball_parts:
                    o.hide_render = not vis; o.keyframe_insert("hide_render", frame=f)
            last_vis = vis
            info[who]["ball"].append(list(pivot.location) + [vis])
    return info


def fast_frames(baked, n, fps, limit):
    """Frames in which a hand, foot or head moves faster than `limit` m/s: only these get motion blur (it costs 50 % more time)."""
    fast = set()
    for _, track, _ in baked.values():
        for i in range(1, n):
            if max((track[i][k] - track[i - 1][k]).length for k in ("fist_l", "fist_r", "toe_l", "toe_r", "head_top")) * fps > limit:
                fast.update(range(i - 1, i + 4))          # frame numbers (from 1) around the step i-1 -> i
    return {f for f in fast if 1 <= f <= n}


def render_range(scene, first, last, blurred):
    """Renders first..last in runs of equal motion blur setting; existing files are kept."""
    f = first
    while f <= last:
        e, on = f, f in blurred
        while e < last and ((e + 1) in blurred) == on:
            e += 1
        scene.render.use_motion_blur = on
        scene.frame_start, scene.frame_end = f, e
        bpy.ops.render.render(animation=True)
        f = e + 1


def main():
    args = args_after_dashes()
    with open(args["spec"], "r", encoding="utf-8-sig") as fh:
        spec = json.load(fh)
    scene = bpy.context.scene
    fps, n = int(spec.get("fps", 30)), int(round(duo.DURATION * spec.get("fps", 30)))
    quality = spec["quality"]
    scripts = duo.scripts()
    facing = duo.LAYOUT["facing"]
    new = spec.get("character", "athlete") == "athlete"
    if new:
        athlete_rig.load(spec.get("textures"))
    rigs = {"beginner": bpy.data.objects["FM_Rig"]}
    rigs["pro"] = duplicate_athlete("_Pro")
    setup_render(scene, spec)
    if spec.get("exposure") is not None:
        scene.view_settings.exposure = float(spec["exposure"])
    scene.frame_start, scene.frame_end = 1, n
    if int(quality.get("duo_subdivide", 0)) == 0:        # the athletes are ~650 px tall: the second subdivision is invisible
        for ob in bpy.data.objects:
            if ob.type == 'MESH' and ob.name.startswith("FM_") and ob.modifiers.get("Smooth"):
                ob.modifiers["Smooth"].show_render = ob.modifiers["Smooth"].show_viewport = False
    build_octagon()
    light_athletes(quality)
    if "trace_max_roughness" in quality:
        scene.eevee.ray_tracing_options.trace_max_roughness = float(quality["trace_max_roughness"])
    if not quality.get("fill_shadows", True):            # the wide, weak lights cast no visible shadow
        for li in bpy.data.lights:
            if li.name.startswith(("DUO_Fill", "DUO_Back", "FM_Ambient")):
                li.use_shadow = False

    baked, reach, fwd, stills = {}, {}, forward(facing), None
    if spec.get("quick"):                                # stills without baking the whole clip
        stills = sorted({int(f) for f in spec["frames"]} | {int(round(s.events[0]["t"] * fps)) + 1 for s in scripts.values()})
    for who, arm in rigs.items():
        rig, track, local = bake(arm, scripts[who], duo.LAYOUT[who], facing, n, fps, 
                                 athlete_rig.AthleteRig if new else fm_rig.Rig, stills)
        baked[who] = (rig, track, local)
        p = Vector((*duo.LAYOUT[who], 0.0))
        e = scripts[who].events[0]
        J = track[int(round(e["t"] * fps))]
        v = J["fist_l"] - p
        reach[who] = {"fwd": v.dot(fwd), "left": v.dot(Vector((-fwd.y, fwd.x, 0))), "up": v.z}
    print("FM_REACH", json.dumps(reach))
    # the new gloves are thicker in front of the tracked fist point: this leaves about 1 cm of pressed-in padding
    props = animate_props(scripts, reach, n, fps, facing, stills, {"beginner": 0.012, "pro": 0.036} if new else {})

    cam = scene.camera
    c = dict(CAMERA, **spec.get("camera", {}))
    cam.animation_data_clear(); cam.data.animation_data_clear()
    cam.data.sensor_fit = 'AUTO'; cam.data.clip_start, cam.data.clip_end = 0.1, 200.0
    cam.location = (0.0, -c["distance"], c["height"])
    quat = (Vector((0, 0, c["target_z"])) - cam.location).to_track_quat('-Z', 'Y')
    cam.rotation_euler = quat.to_euler()
    cam.data.lens, cam.data.shift_x, cam.data.shift_y = c["lens"], 0.0, c["shift_y"]
    cams = [(cam.location.copy(), quat, c["lens"], 0.0, c["shift_y"])] * n

    report = {"reach": reach, "fighters": {}}
    aspect = spec["width"] / spec["height"]
    for who, (rig, track, local) in ({} if stills else baked).items():
        rep = motion_report(rig, track, cams, fps, aspect, {"scene_id": who, "motion": {}})
        rep["max_solver_error"], rep["max_bone_length_error"] = verify_against_blender(scene, rigs[who], rig, local, 40)
        gap = [(math.dist(((J["head"] + J["head_top"]) * 0.5)[:], b[:3]), i) for i, (J, b) in enumerate(zip(track, props[who]["ball"])) if b[3]]
        rep["min_ball_to_head"], at = min(gap)
        rep["min_ball_at"] = at / fps
        a, b = track[0], track[-1]
        rep["loop_gap"] = max((a[k] - b[k]).length for k in TRACKED)
        report["fighters"][who] = rep
        print("FM_REPORT %s feet>=%.4f slide<=%.4f hand<=%.2f jump<=%.3f %s loop=%.4f ball-head>=%.3f at %.2f s  frame u %.3f-%.3f v %.3f-%.3f" % (
            who, rep["min_foot_z"], rep["max_planted_slide"], rep["peak_hand_speed"], rep["max_joint_jump"], rep["max_joint_jump_at"],
            rep["loop_gap"], rep["min_ball_to_head"], rep["min_ball_at"], *[rep["framing"][k] for k in ("min_u", "max_u", "min_v", "max_v")]))
    if spec.get("report") and not stills:
        with open(spec["report"], "w", encoding="utf-8") as fh:
            json.dump(report, fh)
    if spec.get("bake_only"):
        return
    os.makedirs(spec["frames_dir"], exist_ok=True)
    t0, only = time.time(), spec.get("frames")
    if only:
        for f in only:
            scene.frame_set(int(f))
            scene.render.filepath = os.path.join(spec["frames_dir"], "f_%04d.png" % int(f))
            bpy.ops.render.render(write_still=True)
    else:
        scene.render.filepath = os.path.join(spec["frames_dir"], "f_")
        if quality.get("blur_speed"):
            blurred = fast_frames(baked, n, fps, float(quality["blur_speed"]))
            print("FM_BLUR %d of %d frames" % (len(blurred), n))
            render_range(scene, 1, n, blurred)
        else:
            bpy.ops.render.render(animation=True)
    cnt = len(only) if only else n
    print("FM_RENDERED %d frames in %.1fs (%.2f s/frame)" % (cnt, time.time() - t0, (time.time() - t0) / max(cnt, 1)))


if __name__ == "__main__":
    main()
