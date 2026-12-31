"""Fight Motion - plays sampled shots (episodes/*/shots.py) with the red and the blue athlete.

  blender -b assets/fm_base.blend --python blender/render_episode.py -- --spec spec.json

spec: width, height, fps, quality, textures (2K maps), textures_blue, shots [{file, dir, frames?}]
Each shot file holds per-frame poses, facings and cameras. Existing frames are skipped (resumable).
Writes <dir>/track.json: joints in world space and cameras, used to pin the graphics to the body, and the motion checks.
"""
import json, math, os, sys, time
import bpy
from mathutils import Matrix, Vector
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]
from fm_core import duo  # noqa: E402
import athlete_rig, render_duo  # noqa: E402
from build_base import args_after_dashes  # noqa: E402
from render_scene import joints_world, motion_report, setup_render  # noqa: E402
SOLO, PAIR = "solo", "pair"


class BoxerRig(athlete_rig.AthleteRig):
    """Boxing fist: fingers fully rolled in, thumb folded across the outside of the index and middle finger."""
    CURL = ((1, 74), (2, 92), (3, 52))
    THUMB = {1: (28.5, 7.1, -43.3), 2: (31.4, -8.4, 35.2), 3: (76.4, 4.1, -6.1)}

    STRAIGHT = 0.985                                          # normal leg limit; poses lifted above z = 0 lock the knees

    def _two_bone(self, S, W, L1, L2, hint):
        if self.STRAIGHT > .985 and L1 + L2 > .6:             # leg: allow it to lock
            d = W - S; k = d.length / ((L1 + L2) * .992)
            if k > 1:                                         # solve the shortened leg, then stretch the result onto the ankle
                L = min(d.length, (L1 + L2) * .9985); n = d.normalized(); a = (L1 * L1 - L2 * L2 + L * L) / (2 * L); e = (hint - n * hint.dot(n)).normalized()
                return S + n * a + e * math.sqrt(max(L1 * L1 - a * a, 1e-9)), S + n * L
        return athlete_rig.AthleteRig._two_bone(S, W, L1, L2, hint)

    def solve(self, pose):
        self.STRAIGHT = .985 + .0125 * min(1, max(0, (pose["pelvis"]["pos"][2] - .004) / .014)); full = self.leg_len
        self.leg_len = full * self.STRAIGHT / .985
        try: Dw, offset, Hd = super().solve(pose)
        finally: self.leg_len = full
        for s in ("l", "r"):
            for f, k in athlete_rig.CURL.items():
                for j, deg in self.CURL: self._local("%s_0%d_%s" % (f, j, s), Matrix.Rotation(math.radians(deg * k), 3, 'X'), Dw, Hd)
            for j, e in self.THUMB.items(): self._local("thumb_0%d_%s" % (j, s), athlete_rig.posing.thumb_euler(e, s).to_matrix(), Dw, Hd)
        return Dw, offset, Hd


def paint_blue(folder):
    for n in athlete_rig.PARTS:
        o = bpy.data.objects[n + "_Blue"]; o.data = o.data.copy()
        for i, m in enumerate(o.data.materials):
            m = m.copy(); o.data.materials[i] = m
            for nd in m.node_tree.nodes:
                if nd.type == 'TEX_IMAGE' and nd.image and "BaseColor" in nd.image.filepath:
                    nd.image = bpy.data.images.load(os.path.join(folder, nd.image.filepath.replace("\\", "/").split("/")[-1]), check_existing=True)


def lights(quality):
    """One light set for a single athlete in the middle, one for two athletes. Returns {set: [objects]}."""
    out, keep = {}, duo.LAYOUT
    for name, xs in ((SOLO, (-.45,)), (PAIR, (-1.45, .55))):
        before = set(bpy.data.objects)
        duo.LAYOUT = {"facing": 0, "beginner": [xs[0], 0], "pro": [xs[-1], 0]}
        render_duo.light_athletes(quality)
        new = [o for o in bpy.data.objects if o not in before]
        if name == SOLO:                                      # both sets were placed on the same spot: keep one
            for o in [o for o in new if o.name.split(".")[0].endswith("1")]: bpy.data.objects.remove(o); new.remove(o)
        out[name] = new
    duo.LAYOUT = keep
    if not quality.get("fill_shadows", True):
        for li in bpy.data.lights:
            if li.name.startswith(("DUO_Fill", "DUO_Back", "FM_Ambient")): li.use_shadow = False
    return out


def main():
    with open(args_after_dashes()["spec"], encoding="utf-8") as fh: spec = json.load(fh)
    sc = bpy.context.scene; q = spec["quality"]; fps = spec["fps"]
    athlete_rig.load(spec["textures"])
    arms = {"red": bpy.data.objects["FM_Rig"], "blue": render_duo.duplicate_athlete("_Blue")}
    paint_blue(spec["textures_blue"])
    setup_render(sc, spec)
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and ob.name.startswith("FM_") and ob.modifiers.get("Smooth"):
            ob.modifiers["Smooth"].show_render = ob.modifiers["Smooth"].show_viewport = bool(q.get("subdivide"))
    render_duo.build_octagon(); sets = lights(q)
    for ob in bpy.data.objects:                               # wall bars start above the cage rail for low cameras too (no dashes through the mesh)
        if ob.name.startswith("FM_DuoWallBar"): ob.location.z += .45; ob.scale.z *= .62
    if "trace_max_roughness" in q: sc.eevee.ray_tracing_options.trace_max_roughness = float(q["trace_max_roughness"])
    parts = {"red": [bpy.data.objects[n] for n in athlete_rig.PARTS], "blue": [bpy.data.objects[n + "_Blue"] for n in athlete_rig.PARTS]}
    solver = {w: BoxerRig(a) for w, a in arms.items()}
    head_top = max(v.co.z for v in bpy.data.objects["FM_Body"].data.vertices) - solver["red"].H0["head"].z
    cam = sc.camera; cam.data.sensor_fit = 'AUTO'; cam.data.clip_start, cam.data.clip_end = .1, 200; cam.data.shift_x = cam.data.shift_y = 0
    cam.rotation_mode = 'QUATERNION'
    divider = bpy.data.objects.get("FM_DuoDivider")
    for item in spec["shots"]:
        with open(item["file"], encoding="utf-8") as fh: s = json.load(fh)
        t_start, n = time.time(), s["n"]
        only = item.get("frames"); todo = only or list(range(1, n + 1))
        os.makedirs(item["dir"], exist_ok=True)
        names = [a["who"] for a in s["actors"]]
        for w in arms:
            for o in parts[w]: o.hide_render = w not in names
        for k, obs in sets.items():
            for o in obs: o.hide_render = k != (PAIR if len(names) > 1 else SOLO)
        if divider: divider.hide_render = not s["divider"]
        for a in list(arms.values()) + [cam]: a.animation_data_clear()
        cam.data.animation_data_clear()
        out, reps, tracks = {"actors": {}, "cams": []}, {}, {}
        cams, last = [], None
        for i, c in enumerate(s["cams"]):
            loc = Vector(c["pos"]); quat = (Vector(c["target"]) - loc).to_track_quat('-Z', 'Y')
            if last and last.dot(quat) < 0: quat.negate()
            last = quat; cams.append((loc, quat, c["lens"], 0.0, 0.0))
            cam.location, cam.rotation_quaternion, cam.data.lens = loc, quat, c["lens"]
            if i + 1 in todo or not only:
                cam.keyframe_insert("location", frame=i + 1); cam.keyframe_insert("rotation_quaternion", frame=i + 1); cam.data.keyframe_insert("lens", frame=i + 1)
            out["cams"].append([list(loc), list(quat), c["lens"]])
        for a in s["actors"]:
            arm, rig = arms[a["who"]], solver[a["who"]]; keyed, prev, track = rig.animated_bones(), {}, []
            arm.rotation_mode = 'XYZ'; arm.location = (*a["place"], 0.0); rig.apply(a["poses"][0])
            for i in range(n):
                f = math.radians(a["facing"][i]); arm.rotation_euler = (0, 0, f)
                key = not only or i + 1 in todo
                Hd = rig.apply(a["poses"][i], frame_no=i + 1 if key else None, prev=prev, keyed=keyed)
                if key: arm.keyframe_insert("rotation_euler", frame=i + 1)
                M = Matrix.Translation((*a["place"], 0.0)) @ Matrix.Rotation(f, 4, 'Z')
                track.append(joints_world(rig, Hd, M, head_top))
            tracks[a["who"]] = track
            out["actors"][a["who"]] = [{k: [round(x, 4) for x in v] for k, v in J.items()} for J in track]
            rep = motion_report(rig, track, cams, fps, spec["width"] / spec["height"], {"scene_id": s["id"] + ":" + a["who"], "motion": {}})
            rep.pop("joints_uv"); rep.pop("bbox_per_frame"); reps[a["who"]] = rep
        out["report"] = reps
        with open(os.path.join(item["dir"], "track.json"), "w") as fh: json.dump(out, fh)
        d = cam.data.dof; d.use_dof = s["dof"] and q.get("dof", True)
        if d.use_dof: d.aperture_fstop = 4.5; d.focus_distance = (Vector(s["cams"][n // 2]["pos"]) - Vector(s["cams"][n // 2]["target"])).length
        if not spec.get("bake_only"):
            for f in (only or ()):
                sc.render.use_motion_blur = False; sc.frame_set(f); sc.render.filepath = os.path.join(item["dir"], "f_%04d.png" % f)
                if not os.path.exists(sc.render.filepath): bpy.ops.render.render(write_still=True)
            if not only:
                fast = render_duo.fast_frames({w: (None, t, None) for w, t in tracks.items()}, n, fps, float(q["blur_speed"]))
                sc.render.filepath = os.path.join(item["dir"], "f_")
                render_duo.render_range(sc, 1, n, fast)
        print("FM_SHOT %s %d frames %.1fs" % (s["id"], len(todo), time.time() - t_start), flush=True)


if __name__ == "__main__": main()
