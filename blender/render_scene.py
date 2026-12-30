"""Fight Motion - scene renderer (run inside Blender).

  blender -b assets/fm_base.blend --python render_scene.py -- --spec scene.json

The spec (written by fm.py) describes the motion plan, camera, output size
and quality.  The animation is baked from the shared motion planner through
the analytic rig solver, so a given spec + seed always renders the exact
same frames.  Frames are written as PNG; existing frames are skipped, which
makes interrupted renders resumable.
"""
import json
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from fm_core import motion  # noqa: E402
import fm_rig  # noqa: E402
from build_base import args_after_dashes, hex_rgb  # noqa: E402


def try_set(obj, **kw):
    for k, v in kw.items():
        try:
            setattr(obj, k, v)
        except Exception as exc:  # property renamed between Blender versions
            print("FM_WARN could not set %s.%s: %s" % (type(obj).__name__, k, exc))


TIMELINE = {}


def build_timeline(spec):
    tl = motion.timeline_from_spec(spec)
    # the events travel with the frames (motion.json), so the graphics always match what was rendered
    TIMELINE.update({"events": tl.events, "repeat_start": getattr(tl, "repeat_start", None),
                     "order": getattr(tl, "order", None)})
    return tl.pose_at


TRACKED = ("pelvis", "head", "thigh_l", "thigh_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
           "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r")
CORE = ("pelvis", "head", "calf_l", "calf_r", "foot_l", "foot_r")

RECONSTRUCTED_BONES = (
    ("Hips", "pelvis"), ("Spine", "spine_01"), ("Spine1", "spine_02"),
    ("Spine2", "spine_03"), ("Neck", "neck_01"), ("Head", "head"),
    ("LeftShoulder", "clavicle_l"), ("LeftArm", "upperarm_l"),
    ("LeftForeArm", "lowerarm_l"), ("LeftHand", "hand_l"),
    ("RightShoulder", "clavicle_r"), ("RightArm", "upperarm_r"),
    ("RightForeArm", "lowerarm_r"), ("RightHand", "hand_r"),
    ("LeftUpLeg", "thigh_l"), ("LeftLeg", "calf_l"),
    ("LeftFoot", "foot_l"), ("LeftToeBase", "ball_l"),
    ("RightUpLeg", "thigh_r"), ("RightLeg", "calf_r"),
    ("RightFoot", "foot_r"), ("RightToeBase", "ball_r"),
)


def attach_reconstructed_character(scene, asset):
    """Append the packed user character; keep FM_Rig as the motion source."""
    names = {"FightMotion_Rig", "FightMotion | multi-view reconstructed character"}
    with bpy.data.libraries.load(asset, link=False) as (source, target):
        missing = names.difference(source.objects)
        if missing:
            raise RuntimeError("Character asset is missing objects: %s" % sorted(missing))
        target.objects = [n for n in source.objects if n in names]
    for ob in target.objects:
        scene.collection.objects.link(ob)
    new_arm = bpy.data.objects["FightMotion_Rig"]
    new_mesh = bpy.data.objects["FightMotion | multi-view reconstructed character"]
    if new_mesh.parent != new_arm or not any(m.type == 'ARMATURE' and m.object == new_arm for m in new_mesh.modifiers):
        raise RuntimeError("Reconstructed character is not bound to its rig")
    for mod in new_mesh.modifiers:
        if mod.type == 'ARMATURE':
            mod.use_deform_preserve_volume = True
    for ob in bpy.data.collections["FM_Character"].all_objects:
        if ob.type == 'MESH':
            ob.hide_render = True
    for ob in scene.objects:
        if ob.name.startswith("FM_Print_"):
            ob.hide_render = True
    new_arm.hide_render = True
    return new_arm


def retarget_reconstructed(scene, source_arm, target_arm, n_frames):
    """Transfer rest-relative pose transforms, accounting for different T poses."""
    target_arm.matrix_world = source_arm.matrix_world.copy()
    if target_arm.animation_data:
        target_arm.animation_data_clear()
    for target_name, source_name in RECONSTRUCTED_BONES:
        if source_name not in source_arm.pose.bones or target_name not in target_arm.pose.bones:
            raise RuntimeError("Missing retarget bone %s -> %s" % (source_name, target_name))
        target_arm.pose.bones[target_name].rotation_mode = 'QUATERNION'
    source_rest_inverse = {s: source_arm.data.bones[s].matrix_local.inverted()
                           for _, s in RECONSTRUCTED_BONES}
    target_rest = {t: target_arm.data.bones[t].matrix_local.copy()
                   for t, _ in RECONSTRUCTED_BONES}
    for frame_no in range(1, n_frames + 1):
        scene.frame_set(frame_no)
        poses = {t: source_arm.pose.bones[s].matrix.copy() @ source_rest_inverse[s] @ target_rest[t]
                 for t, s in RECONSTRUCTED_BONES}
        for target_name, _ in RECONSTRUCTED_BONES:
            pb = target_arm.pose.bones[target_name]
            pb.matrix = poses[target_name]
            if target_name != "Hips":
                # Rest joint centres differ between the two skeletons. Keep
                # the target joints attached to their own parent bones.
                pb.location = (0.0, 0.0, 0.0)
            bpy.context.view_layer.update()
            pb.keyframe_insert("location", frame=frame_no)
            pb.keyframe_insert("rotation_quaternion", frame=frame_no)
            pb.keyframe_insert("scale", frame=frame_no)
    print("FM_RETARGETED %d frames to reconstructed character" % n_frames)


def joints_world(rig, Hd, M, head_top):
    """Key joint positions in world space for one solved pose."""
    Dw = rig.last_Dw
    out = {n: M @ Hd[n] for n in TRACKED}
    out["head_top"] = M @ (Hd["head"] + Dw["head"] @ Vector((0.0, 0.0, head_top)))
    out["nose"] = M @ (Hd["head"] + Dw["head"] @ Vector((0.0, -0.095, head_top * 0.48)))
    for s in ("l", "r"):
        out["fist_" + s] = M @ (Hd["hand_" + s] + Dw["hand_" + s] @ (rig.side[s]["k0"] * 0.11))
        out["toe_" + s] = M @ (Hd["ball_" + s] + Dw["ball_" + s] @ Vector((0.0, -0.08, 0.0)))
    return out


def interior_angle(a, b, c):
    u, v = a - b, c - b
    return math.degrees(u.angle(v)) if u.length > 1e-6 and v.length > 1e-6 else 180.0


def motion_report(rig, track, cams, fps, aspect, spec):
    """Biomechanics + framing facts for the QC stage (fm_core/qc.py)."""
    rep = {"scene": spec.get("scene_id", "scene"), "frames": len(track), "fps": fps}
    ball0 = {s: rig.side[s]["ball0"].z for s in ("l", "r")}
    ankle0 = {s: rig.H0["foot_" + s].z for s in ("l", "r")}
    min_foot, slide, hand_speed, core_jump, jump_at = 1e9, 0.0, 0.0, 0.0, None
    elbows, knees = [], []
    us, vs = [], []
    per_frame, joints_uv = [], []
    for i, J in enumerate(track):
        for s in ("l", "r"):
            min_foot = min(min_foot, J["ball_" + s].z - ball0[s], J["foot_" + s].z - ankle0[s] + 0.0)
            elbows.append(interior_angle(J["upperarm_" + s], J["lowerarm_" + s], J["hand_" + s]))
            knees.append(interior_angle(J["thigh_" + s], J["calf_" + s], J["foot_" + s]))
        if i:
            P = track[i - 1]
            for s in ("l", "r"):
                hand_speed = max(hand_speed, (J["hand_" + s] - P["hand_" + s]).length * fps)
                planted = (J["ball_" + s].z - ball0[s] < 0.003) and (P["ball_" + s].z - ball0[s] < 0.003)
                if planted:
                    d = J["ball_" + s] - P["ball_" + s]
                    slide = max(slide, math.hypot(d.x, d.y))
            for n in CORE:
                if (J[n] - P[n]).length > core_jump:
                    core_jump, jump_at = (J[n] - P[n]).length, [n, i + 1]
        loc, quat, lens, shift_x, shift_y = cams[i]
        qi = quat.inverted()
        k = lens / 36.0
        ku, kv = (k, k * aspect) if aspect >= 1.0 else (k / aspect, k)
        su, sv = (shift_x, shift_y * aspect) if aspect >= 1.0 else (shift_x / aspect, shift_y)
        fu, fv, uv = [], [], {}
        for n, p in J.items():
            pc = qi @ (p - loc)
            if pc.z > -1e-3:
                continue
            fu.append(0.5 + (pc.x / -pc.z) * ku - su)
            fv.append(0.5 - (pc.y / -pc.z) * kv + sv)
            uv[n] = [round(fu[-1], 4), round(fv[-1], 4), round(-pc.z, 3)]
        joints_uv.append(uv)
        us += [min(fu), max(fu)]
        vs += [min(fv), max(fv)]
        per_frame.append([round(min(fu), 4), round(min(fv), 4), round(max(fu), 4), round(max(fv), 4)])
    rep.update({
        "min_foot_z": min_foot, "max_planted_slide": slide, "peak_hand_speed": hand_speed,
        "max_joint_jump": core_jump, "max_joint_jump_at": jump_at, "min_elbow_deg": min(elbows), "max_elbow_deg": max(elbows),
        "min_knee_deg": min(knees), "max_knee_deg": max(knees),
        "framing": {"min_u": min(us), "max_u": max(us), "min_v": min(vs), "max_v": max(vs)},
        "has_strikes": spec.get("motion", {}).get("builder", "drill") != "track" or hand_speed > 2.0,
        "bbox_per_frame": per_frame, "joints_uv": joints_uv,
    })
    return rep


def verify_against_blender(scene, arm, rig, track_arm, step):
    """Evaluate the baked animation in Blender on sampled frames and compare
    with the analytic solver: proves the keyed result is what was planned and
    that no bone is stretched (constant proportions = no morphing)."""
    worst_pos, worst_len = 0.0, 0.0
    bones = arm.data.bones
    for f in range(1, len(track_arm) + 1, max(1, step)):
        scene.frame_set(f)
        Hd = track_arm[f - 1]
        for n in TRACKED:
            pb = arm.pose.bones[n]
            worst_pos = max(worst_pos, (pb.head - Hd[n]).length)
            worst_len = max(worst_len, abs((pb.tail - pb.head).length - bones[n].length))
    return worst_pos, worst_len


def apply_character_colours(char):
    """Per-project recolouring of the fixed character asset (e.g. a palette
    taken from the user's reference image).  Shape and rig never change."""
    if char.get("skin"):
        m = bpy.data.materials.get("FM_Skin")
        if m:
            m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = hex_rgb(char["skin"])
            mix = next((n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeMix"), None)
            if mix:                                  # skin with muscle shading: the colour lives in the mix node
                mix.inputs["A"].default_value = hex_rgb(char["skin"])
    for name in ("FM_GloveMat", "FM_StrapMat", "FM_InstepMat", "FM_ShinMat"):
        m = bpy.data.materials.get(name)
        if not m:
            continue
        mix = next((n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeMix"), None)
        if mix and char.get("gear_primary"):
            mix.inputs["A"].default_value = hex_rgb(char["gear_primary"])
        if mix and char.get("gear_accent"):
            mix.inputs["B"].default_value = hex_rgb(char["gear_accent"])


def camera_state(cam_spec, t, duration, aspect):
    """Returns the camera parameter dict at time t."""
    portrait = aspect < 1.0
    # Portrait: a head-high camera looking slightly down, close with a wide lens - the feet then sit at different
    # heights in the picture and the stance reads in depth (a hip-high long shot flattens it into a squat).
    # shift_x re-centres the athlete: punches reach forward, so the action is not symmetric about the hips.
    base = {"azimuth": 0.0, "orbit": 0.0, "distance": 3.0 if portrait else 3.3, "height": 1.75 if portrait else 1.65,
            "target_z": 1.15 if portrait else 0.95, "lens": 26.0, "push": 0.0,
            "shift_x": 0.075 if portrait else -0.075, "shift_y": 0.0}
    shots = cam_spec.get("shots")
    cur, t0, t1 = dict(base, **{k: v for k, v in cam_spec.items() if k != "shots"}), 0.0, duration
    if shots:
        for sh in shots:
            if sh.get("t0", 0.0) <= t:
                cur = dict(base, **{k: v for k, v in cam_spec.items() if k != "shots"})
                cur.update(sh)
                t0 = sh.get("t0", 0.0)
                t1 = sh.get("t1", duration)
    u = min(1.0, max(0.0, (t - t0) / max(t1 - t0, 1e-6)))
    u = u * u * (3 - 2 * u)
    out = dict(cur)
    out["azimuth"] = cur["azimuth"] + cur["orbit"] * (u - 0.5)
    out["distance"] = cur["distance"] * (1.0 - cur["push"] * u)
    return out


def setup_render(scene, spec):
    q = spec.get("quality", {})
    r = scene.render
    r.engine = 'BLENDER_EEVEE_NEXT'
    r.resolution_x, r.resolution_y = int(spec["width"]), int(spec["height"])
    r.resolution_percentage = int(q.get("render_scale", 100))
    r.fps, r.fps_base = int(spec.get("fps", 30)), 1.0
    r.film_transparent = False
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.compression = 12
    r.use_overwrite = bool(spec.get("force", False))
    r.use_placeholder = False
    r.use_motion_blur = bool(q.get("motion_blur", False))
    try_set(r, motion_blur_shutter=float(q.get("shutter", 0.3)))
    ee = scene.eevee
    try_set(ee, taa_render_samples=int(q.get("samples", 32)))
    try_set(ee, use_raytracing=bool(q.get("raytracing", True)))
    try_set(ee, ray_tracing_method='SCREEN')
    try:
        opt = ee.ray_tracing_options
        try_set(opt, resolution_scale=str(q.get("raytrace_scale", 2)), use_denoise=True,
                screen_trace_quality=float(q.get("trace_quality", 0.5)), screen_trace_thickness=0.25)
    except Exception as exc:
        print("FM_WARN ray tracing options:", exc)
    try_set(ee, use_shadows=True, shadow_ray_count=int(q.get("shadow_rays", 1)),
            shadow_step_count=int(q.get("shadow_steps", 6)))
    try_set(ee, motion_blur_steps=int(q.get("motion_blur_steps", 2)))
    vs = scene.view_settings
    try_set(vs, view_transform='AgX')
    try_set(vs, look='AgX - Medium High Contrast')
    try_set(vs, exposure=float(q.get("exposure", 0.0)), gamma=1.0)
    # per-light power multipliers, e.g. {"FM_Key": 0.3}: tunes the lighting without rebuilding the asset
    for name, k in (q.get("lights") or {}).items():
        ob = bpy.data.objects.get(name)
        if ob is not None and ob.type == 'LIGHT':
            ob.data.energy *= float(k)

    # bloom in the compositor (neon + sign glow)
    if q.get("bloom", True):
        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        gl = nt.nodes.new("CompositorNodeGlare")
        out = nt.nodes.new("CompositorNodeComposite")
        try_set(gl, glare_type='BLOOM', quality='MEDIUM')
        vals = {"Threshold": 2.2, "Smoothness": 0.3, "Strength": float(q.get("bloom_strength", 0.22)),
                "Saturation": 1.0, "Size": float(q.get("bloom_size", 0.3))}
        for name, v in vals.items():
            if name in gl.inputs:
                try:
                    gl.inputs[name].default_value = v
                except Exception:
                    pass
        if "Threshold" not in gl.inputs:   # Blender < 4.4 property style
            try_set(gl, threshold=1.4, size=7, mix=-0.4)
        nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
        nt.links.new(gl.outputs["Image"], out.inputs["Image"])
        try_set(r, compositor_device='GPU')
    else:
        scene.use_nodes = False


def main():
    args = args_after_dashes()
    with open(args["spec"], "r", encoding="utf-8-sig") as fh:
        spec = json.load(fh)
    scene = bpy.context.scene
    arm = bpy.data.objects["FM_Rig"]
    rig = fm_rig.Rig(arm)
    reconstructed_arm = attach_reconstructed_character(scene, spec["character_asset"]) if spec.get("character_asset") else None
    fps = int(spec.get("fps", 30))
    duration = float(spec["duration"])
    n_frames = int(round(duration * fps))
    setup_render(scene, spec)
    scene.frame_start, scene.frame_end = 1, n_frames

    # which gear is worn / environment toggles
    worn = spec.get("character", {})
    for name, key in (("FM_Shirt", "shirt"), ("FM_Shorts", "shorts"), ("FM_Gloves", "gloves"),
                      ("FM_Shin", "shin_guards"), ("FM_Strap", "shin_guards"), ("FM_Instep", "shin_guards")):
        ob = bpy.data.objects.get(name)
        if ob and key in worn:
            ob.hide_render = not worn[key]
    body = bpy.data.objects.get("FM_Body")
    if body and body.modifiers.get("FM_Hide") and not all(worn.get(k, True) for k in ("shirt", "shorts", "gloves", "shin_guards")):
        body.modifiers["FM_Hide"].show_render = body.modifiers["FM_Hide"].show_viewport = False   # skin under the kit is masked
    for ob in bpy.data.objects:          # a logo print goes with its garment
        for prefix, key in (("FM_Print_Shin", "shin_guards"), ("FM_Print_Glove", "gloves"),
                            ("FM_Print_Sleeve", "shirt"), ("FM_Print_Shorts", "shorts")):
            if ob.name.startswith(prefix) and key in worn:
                ob.hide_render = not worn[key]

    apply_character_colours(spec.get("character", {}))
    pose_at = build_timeline(spec)
    facing = float(spec.get("facing", 55.0))
    arm.rotation_euler = (0.0, 0.0, math.radians(facing))
    if reconstructed_arm:
        reconstructed_arm.rotation_euler = arm.rotation_euler
    if arm.animation_data:
        arm.animation_data_clear()
    keyed = rig.animated_bones()
    prev = {}
    t_bake = time.time()
    M = Matrix.Rotation(math.radians(facing), 4, 'Z')
    body = bpy.data.objects.get("FM_Body")
    head_top = (max(v.co.z for v in body.data.vertices) - rig.H0["head"].z) if body else 0.22
    track, track_arm = [], []
    rig.apply(pose_at(0.0))                      # static pose incl. fists
    for f in range(1, n_frames + 1):
        Hd = rig.apply(pose_at((f - 1) / fps), frame_no=f, prev=prev, keyed=keyed)
        track.append(joints_world(rig, Hd, M, head_top))
        track_arm.append({n: Hd[n].copy() for n in TRACKED})
    print("FM_BAKED %d frames in %.1fs" % (n_frames, time.time() - t_bake))
    if reconstructed_arm:
        retarget_reconstructed(scene, arm, reconstructed_arm, n_frames)

    cam = scene.camera
    aspect = spec["width"] / spec["height"]
    cam.data.sensor_fit = 'AUTO'
    cam.data.clip_start, cam.data.clip_end = 0.1, 200.0
    cam_spec = spec.get("camera", {})
    cams = []
    # camera operator: follow the athlete's (smoothed) position when the motion travels
    follow = cam_spec.get("follow", spec["motion"].get("builder") == "track")
    centre = [Vector((0.0, 0.0, 0.0))] * n_frames
    if follow:
        r = int(fps * float(cam_spec.get("follow_smooth", 1.2)))
        w = [math.exp(-0.5 * (k / (r / 2.5)) ** 2) for k in range(-r, r + 1)]
        px = [track[min(n_frames - 1, max(0, i))]["pelvis"] for i in range(-r, n_frames + r)]
        centre = []
        for i in range(n_frames):
            acc = Vector((0.0, 0.0, 0.0))
            for k, wk in enumerate(w):
                acc += Vector((px[i + k].x, px[i + k].y, 0.0)) * wk
            centre.append(acc / sum(w))
    for f in range(1, n_frames + 1):
        c = camera_state(cam_spec, (f - 1) / fps, duration, aspect)
        a = math.radians(c["azimuth"])
        loc = Vector((c["distance"] * math.sin(a), -c["distance"] * math.cos(a), c["height"])) + centre[f - 1]
        quat = (Vector((0, 0, c["target_z"])) + centre[f - 1] - loc).to_track_quat('-Z', 'Y')
        cam.location = loc
        cam.rotation_euler = quat.to_euler()
        cam.data.lens = c["lens"]
        cam.data.shift_x, cam.data.shift_y = c["shift_x"], c["shift_y"]
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
        cam.data.keyframe_insert("shift_x", frame=f)
        cam.data.keyframe_insert("shift_y", frame=f)
        cams.append((loc, quat, c["lens"], c["shift_x"], c["shift_y"]))

    frames_dir = spec["frames_dir"]
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.filepath = os.path.join(frames_dir, "f_")
    if spec.get("report"):
        rep = motion_report(rig, track, cams, fps, aspect, spec)
        pos_err, len_err = verify_against_blender(scene, arm, rig, track_arm, int(spec.get("verify_step", 15)))
        rep["max_solver_error"], rep["max_bone_length_error"] = pos_err, len_err
        rep["timeline"] = TIMELINE
        with open(spec["report"], "w", encoding="utf-8") as fh:
            json.dump(rep, fh)
        print("FM_REPORT feet>=%.4f slide<=%.5f hand<=%.2fm/s solver_err=%.2e bone_err=%.2e" % (
            rep["min_foot_z"], rep["max_planted_slide"], rep["peak_hand_speed"], pos_err, len_err))
    if spec.get("save_blend"):
        bpy.ops.wm.save_as_mainfile(filepath=spec["save_blend"], copy=True)
    if spec.get("bake_only"):
        return
    only = spec.get("frames")           # optional explicit frame list (stills / QC)
    t0 = time.time()
    if only:
        for f in only:
            scene.frame_set(int(f))
            scene.render.filepath = os.path.join(frames_dir, "f_%04d.png" % int(f))
            bpy.ops.render.render(write_still=True)
    else:
        rng = spec.get("frame_range")       # optional [first, last]: one restartable chunk of the animation
        if rng:
            scene.frame_start, scene.frame_end = max(1, int(rng[0])), min(n_frames, int(rng[1]))
        bpy.ops.render.render(animation=True)
    dt = time.time() - t0
    count = len(only) if only else (scene.frame_end - scene.frame_start + 1)
    print("FM_RENDERED %d frames in %.1fs (%.2f s/frame)" % (count, dt, dt / max(count, 1)))


if __name__ == "__main__":
    main()
