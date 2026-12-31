"""Editable Blender project of an episode: every shot is one named action per athlete and camera, laid out as NLA strips
on the episode timeline, with a marker at every cut.

  blender -b assets/fm_base.blend --python blender/episode_project.py -- --spec spec.json --out file.blend
"""
import json, math, os, sys, time
import bpy
from mathutils import Matrix, Vector
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import render_episode as ep  # noqa: E402
from render_episode import athlete_rig, duo, render_duo, setup_render, BoxerRig, SOLO, PAIR  # noqa: E402
from build_base import args_after_dashes  # noqa: E402


def key_hide(obs, states):
    """states: [(frame, hidden)]"""
    for o in obs:
        last = None
        for f, h in states:
            if h != last: o.hide_render = o.hide_viewport = h; o.keyframe_insert("hide_render", frame=f); o.keyframe_insert("hide_viewport", frame=f); last = h


def main():
    a = args_after_dashes(); spec = json.load(open(a["spec"], encoding="utf-8")); sc = bpy.context.scene; q = spec["quality"]; fps = spec["fps"]; t0 = time.time()
    athlete_rig.load(spec["textures"]); arms = {"red": bpy.data.objects["FM_Rig"], "blue": render_duo.duplicate_athlete("_Blue")}; ep.paint_blue(spec["textures_blue"])
    setup_render(sc, spec); render_duo.build_octagon(); sets = ep.lights(q)
    for ob in bpy.data.objects:
        if ob.name.startswith("FM_DuoWallBar"): ob.location.z += .45; ob.scale.z *= .62
    parts = {"red": [bpy.data.objects[n] for n in athlete_rig.PARTS], "blue": [bpy.data.objects[n + "_Blue"] for n in athlete_rig.PARTS]}
    solver = {w: BoxerRig(x) for w, x in arms.items()}; cam = sc.camera; cam.rotation_mode = 'QUATERNION'; cam.data.sensor_fit = 'AUTO'; cam.data.clip_start, cam.data.clip_end = .1, 200
    owners = {**arms, "camera": cam, "lens": cam.data}; strips = []; vis = {k: [] for k in ("red", "blue", SOLO, PAIR, "div")}
    for o in owners.values(): o.animation_data_clear()
    for s in spec["shots"]:
        d = json.load(open(s["file"], encoding="utf-8")); n, start = d["n"], int(round(s["t0"] * fps)) + 1; names = [x["who"] for x in d["actors"]]
        for k, o in owners.items():
            if k in arms and k not in names: continue
            o.animation_data_create(); o.animation_data.action = act = bpy.data.actions.new("EP01_%s_%s" % (s["id"], k)); act.use_fake_user = True; strips.append((k, act, start, n))
        last = None
        for i, c in enumerate(d["cams"]):
            loc = Vector(c["pos"]); qt = (Vector(c["target"]) - loc).to_track_quat('-Z', 'Y')
            if last and last.dot(qt) < 0: qt.negate()
            last = qt; cam.location, cam.rotation_quaternion, cam.data.lens = loc, qt, c["lens"]
            cam.keyframe_insert("location", frame=i + 1); cam.keyframe_insert("rotation_quaternion", frame=i + 1); cam.data.keyframe_insert("lens", frame=i + 1)
        foc = cam.data.dof; m = d["cams"][n // 2]; foc.focus_distance = (Vector(m["pos"]) - Vector(m["target"])).length; foc.aperture_fstop = 4.5 if d["dof"] else 128; foc.use_dof = True
        foc.keyframe_insert("focus_distance", frame=1); foc.keyframe_insert("aperture_fstop", frame=1)
        for x in d["actors"]:
            arm, rig = arms[x["who"]], solver[x["who"]]; keyed, prev = rig.animated_bones(), {}; arm.rotation_mode = 'XYZ'; arm.location = (*x["place"], 0.0); arm.keyframe_insert("location", frame=1)
            for i in range(n): arm.rotation_euler = (0, 0, math.radians(x["facing"][i])); rig.apply(x["poses"][i], frame_no=i + 1, prev=prev, keyed=keyed); arm.keyframe_insert("rotation_euler", frame=i + 1)
        for w in arms: vis[w].append((start, w not in names))
        for k in (SOLO, PAIR): vis[k].append((start, k != (PAIR if len(names) > 1 else SOLO)))
        vis["div"].append((start, not d["divider"])); mk = sc.timeline_markers.new(s["id"], frame=start)
    for o in owners.values(): o.animation_data.action = None
    for o in owners.values(): o.animation_data.nla_tracks.new().name = "Episode"
    for k, act, start, n in strips:
        st = owners[k].animation_data.nla_tracks["Episode"].strips.new(act.name, start, act); st.action_frame_start, st.action_frame_end = 1, n; st.frame_start, st.frame_end = start, start + n - 1; st.extrapolation = 'HOLD_FORWARD'
        if not st.action_slot: st.action_slot = act.slots[0]
    for w in arms: key_hide(parts[w], vis[w])
    for k in (SOLO, PAIR): key_hide(sets[k], vis[k])
    if bpy.data.objects.get("FM_DuoDivider"): key_hide([bpy.data.objects["FM_DuoDivider"]], vis["div"])
    # check: the strips give the same picture geometry as the rendered shots
    sc.frame_start, sc.frame_end = 1, 9000; worst = wc = 0.0
    for s in spec["shots"]:
        T = json.load(open(s["track"])); n = len(T["cams"]); k = n // 2; f = int(round(s["t0"] * fps)) + 1 + k; sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        wc = max(wc, (cam.evaluated_get(dg).matrix_world.translation - Vector(T["cams"][k][0])).length)
        for w, J in T["actors"].items(): e = arms[w].evaluated_get(dg); worst = max(worst, (e.matrix_world @ e.pose.bones["pelvis"].head - Vector(J[k]["pelvis"])).length, (e.matrix_world @ e.pose.bones["lowerarm_l"].head - Vector(J[k]["lowerarm_l"])).length)
    print("FM_PROJECT difference: joints %.4f m, camera %.4f m" % (worst, wc))
    sc.frame_set(1); os.makedirs(os.path.dirname(a["out"]), exist_ok=True); bpy.context.preferences.filepaths.use_file_compression = True
    bpy.ops.wm.save_as_mainfile(filepath=a["out"], compress=True, relative_remap=True); bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile(compress=True)
    bak = a["out"] + "1"
    if os.path.exists(bak): os.remove(bak)
    print("FM_PROJECT saved %.0f MB, %d actions, %.0f s" % (os.path.getsize(a["out"]) / 1e6, len(bpy.data.actions), time.time() - t0))


if __name__ == "__main__": main()
