"""Fight Motion Combat - plays the library on the control rig and stores named Blender Actions (inside Blender).

  blender -b assets/combat/rig_stage.blend --python combat/bake.py -- --out assets/combat/FightMotion_Combat.blend [--only A,B]
"""
import json
import math
import os
import sys
import time
import uuid

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine as EN  # noqa: E402
import library as LB  # noqa: E402
import rigdef as RD  # noqa: E402
from engine import FPS, SIDES  # noqa: E402

FK = ["spine_01", "spine_02", "spine_03", "neck_01", "head"] + [b + s for s in SIDES for b in (
    "clavicle_", "upperarm_", "lowerarm_", "hand_", "thigh_", "calf_", "foot_", "ball_")]


class Cloth:
    """Secondary motion of the shorts: one damped spring pendulum per cloth bone, kept outside the thigh."""

    def __init__(self, arm):
        b = arm.data.bones
        self.items = []
        for s in SIDES:
            for tag in RD.CLOTH_DIRS:
                n = "cloth_%s_%s" % (tag, s)
                self.items.append((n, s, b[n].head_local.copy(), b[n].tail_local.copy(), b[n].matrix_local.to_3x3()))
        self.H0 = {n: b[n].head_local.copy() for n in ("thigh_l", "thigh_r", "calf_l", "calf_r")}

    def run(self, frames, loop):
        n, sub, dt = len(frames), 6, 1.0 / FPS / 6
        w, z = 2 * math.pi * 3.4, 0.38
        out = {}
        for name, s, h0, t0, R0 in self.items:
            hip0, kn0 = self.H0["thigh_" + s], self.H0["calf_" + s]
            ln = (t0 - h0).length
            heads, tails, axes = [], [], []
            for Dw, Hd in frames:
                D, H = Dw["thigh_" + s], Hd["thigh_" + s]
                heads.append(H + D @ (h0 - hip0)); tails.append(H + D @ (t0 - hip0)); axes.append((H, (D @ (kn0 - hip0)).normalized()))
            ax0 = (kn0 - hip0).normalized()
            rmin = ((t0 - hip0) - ax0 * (t0 - hip0).dot(ax0)).length + 0.002
            order = list(range(n)) * 2 if loop else [0] * 40 + list(range(n))
            x, v, res, last = tails[0].copy(), Vector(), [None] * n, 0
            for f in order:
                for k in range(sub):
                    u = (k + 1) / sub
                    tgt = tails[last].lerp(tails[f], u); hd = heads[last].lerp(heads[f], u)
                    vt = (tails[f] - tails[last]) * FPS
                    # gravity pulls a hem that is held up by the thigh back towards vertical
                    a = (tgt - x) * (w * w) - (v - vt * 0.55) * (2 * z * w) + Vector((0, 0, -9.81 * 0.55))
                    v += a * dt; x += v * dt
                    hp, ax = axes[f]
                    r = x - hp; r -= ax * r.dot(ax)
                    if r.length < rmin:                      # cloth does not enter the leg
                        push = (r.normalized() if r.length > 1e-5 else (tgt - hp).normalized()) * (rmin - r.length)
                        x += push; nrm = push.normalized(); v -= nrm * min(0.0, v.dot(nrm))
                    d = x - hd
                    x = hd + d.normalized() * ln
                last = f
                res[f] = (heads[f], x.copy())
            q = []
            for f in range(n):
                D = frames[f][0]["thigh_" + s]
                rest_dir = (D @ (t0 - h0)).normalized(); now = (res[f][1] - res[f][0]).normalized()
                R = rest_dir.rotation_difference(now).to_matrix()
                loc = (R0.transposed() @ D.transposed() @ R @ D @ R0).to_quaternion()
                ang = 2 * math.acos(min(1.0, abs(loc.w)))
                if ang > math.radians(32):                   # the hem is stitched to the hip: limited swing
                    loc = Quaternion().slerp(loc, math.radians(32) / ang)
                q.append(loc)
            out[name] = q
        return out


class Baker:
    def __init__(self, arm):
        self.arm = arm
        self.rig = EN.make_rig(arm)
        self.B = arm.data.bones
        self.R0 = {b.name: b.matrix_local.to_3x3() for b in self.B}
        self.H0 = {b.name: b.head_local.copy() for b in self.B}
        self.fingers = [b.name for b in self.B if b.name.startswith(RD.FINGER_PREFIX)]
        self.cloth = Cloth(arm)

    def controls(self, mo):
        """Engine frames -> channel table {(bone, channel): [n, k]}"""
        fr = mo.frames()
        n = len(fr)
        C = {}
        R0, H0 = self.R0, self.H0
        par = self.rig.parent

        def local(b, Db, Dp):
            R = R0[b]
            return (R.transposed() @ Dp.transposed() @ Db @ R).to_quaternion()

        def put(b, ch, f, val):
            k = (b, ch)
            if k not in C:
                C[k] = np.zeros((n, len(val) if hasattr(val, "__len__") else 1))
            C[k][f] = val
        for f, (Dw, Hd, ctx, info) in enumerate(fr):
            put("CTRL_pelvis", "rotation_quaternion", f, local("pelvis", Dw["pelvis"], EN.fm_rig.I3))
            put("CTRL_pelvis", "location", f, R0["pelvis"].transposed() @ (Hd["pelvis"] - H0["pelvis"]))
            for b in FK:
                put("FK_" + b, "rotation_quaternion", f, local(b, Dw[b], Dw[par[b]]))
            for b in self.fingers:
                put(b, "rotation_quaternion", f, local(b, Dw[b], Dw[par[b]]))
            put("breath", "location", f, (0.0, 0.0065 * mo.rib[f], 0.0))
            for s in SIDES:
                h = "CTRL_ik_hand_" + s
                put(h, "rotation_quaternion", f, local(h, Dw["hand_" + s], EN.fm_rig.I3))
                put(h, "location", f, R0[h].transposed() @ (Hd["hand_" + s] - H0["hand_" + s]))
                for limb, a, b, c in (("arm", "upperarm_", "lowerarm_", "hand_"), ("leg", "thigh_", "calf_", "foot_")):
                    p = "CTRL_pole_%s_%s" % (limb, s)
                    put(p, "location", f, Hd[b + s] + RD.pole_offset(Hd[a + s], Hd[b + s], Hd[c + s]) - H0[p])
                lg, w, Df = info["foot_" + s]
                k = "CTRL_ik_foot_" + s
                planted = w <= 0.0 and lg["heel"] >= 0
                D = EN.rot(EN.Z, lg["yaw"]) if planted else Df
                ball0 = self.rig.side[s]["ball0"]
                pos = Hd["ball_" + s] - D @ (ball0 - H0[k])
                put(k, "rotation_quaternion", f, local(k, D, EN.fm_rig.I3))
                put(k, "location", f, R0[k].transposed() @ (pos - H0[k]))
                put(k, '["roll"]', f, lg["heel"] if planted else 0.0)
                put(k, '["toe"]', f, 0.0 if planted else info["toe_" + s])
        for b, q in self.cloth.run([(x[0], x[1]) for x in fr], mo.loop).items():
            C[(b, "rotation_quaternion")] = np.array([list(v) for v in q])
        for (b, ch), v in C.items():
            if ch == "rotation_quaternion":
                for f in range(1, n):
                    if v[f] @ v[f - 1] < 0:
                        v[f] *= -1
            if mo.loop:
                v[-1] = v[0] if ch != "rotation_quaternion" or v[0] @ v[-1] >= 0 else -v[0]
        return C, fr


TOL = {"rotation_quaternion": 0.00035, "location": 0.0002, '["roll"]': 0.05, '["toe"]': 0.05}


def reduce_keys(v, tol):
    """Fewest keys whose straight interpolation stays within tolerance: light curves that are still exact."""
    n = len(v)
    keep = np.zeros(n, bool); keep[0] = keep[-1] = True
    st = [(0, n - 1)]
    while st:
        a, b = st.pop()
        if b - a < 2:
            continue
        u = (np.arange(a + 1, b) - a)[:, None] / (b - a)
        e = np.abs(v[a + 1:b] - (v[a] + (v[b] - v[a]) * u)).max(1)
        i = int(e.argmax())
        if e[i] > tol:
            j = a + 1 + i
            keep[j] = True
            st += [(a, j), (j, b)]
    return np.nonzero(keep)[0]


def write_action(arm, name, C):
    old = bpy.data.actions.get(name)
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    if not arm.animation_data:
        arm.animation_data_create()
    arm.animation_data.action = act
    arm.pose.bones["CTRL_pelvis"].keyframe_insert("location", frame=1)      # creates layer, strip and slot
    for fc in list(act.fcurves):
        act.fcurves.remove(fc)
    total = 0
    for (b, ch), v in sorted(C.items()):
        idx = reduce_keys(v, TOL[ch])
        if len(idx) == 2 and np.abs(v[0] - v[-1]).max() < 1e-7:
            idx = idx[:1]
        path = 'pose.bones["%s"]%s%s' % (b, "" if ch[0] == "[" else ".", ch)
        for k in range(v.shape[1]):
            fc = act.fcurves.new(path, index=k, action_group=b) if v.shape[1] > 1 else act.fcurves.new(path, action_group=b)
            fc.keyframe_points.add(len(idx))
            co = np.empty(len(idx) * 2); co[0::2] = idx + 1; co[1::2] = v[idx, k]
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("interpolation", np.ones(len(idx), dtype=np.int32))    # LINEAR
            fc.update()
            total += len(idx)
    return act, total


def motion_of(rig, a):
    o = dict(a["opts"]); o.setdefault("seed", sum(map(ord, a["name"])))
    return EN.Motion(rig, a["keys"], **o)


def catalog_id(cat):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "fightmotion/combat/" + cat))


def write_catalogs(folder):
    """Asset Browser folders: one per category."""
    with open(os.path.join(folder, "blender_assets.cats.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("VERSION 1\n\n")
        for c in dict.fromkeys(a["cat"] for a in LB.ACTIONS):
            fh.write("%s:FightMotion/%s:FightMotion-%s\n" % (catalog_id(c), c, c))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    out, only = arg("--out"), arg("--only")
    arm = bpy.data.objects["FM_Rig"]
    bk = Baker(arm)
    todo = [a for a in LB.ACTIONS if not only or any(w in a["name"] for w in only.split(","))]
    man, t0 = [], time.time()
    for a in todo:
        mo = motion_of(bk.rig, a)
        C, fr = bk.controls(mo)
        act, nk = write_action(arm, "FM_" + a["name"], C)
        act.frame_start, act.frame_end, act.use_frame_range = 1, mo.n, True
        act.use_cyclic = mo.loop
        act["category"], act["note"] = a["cat"], a["note"]
        act.asset_mark(); act.asset_data.catalog_id = catalog_id(a["cat"]); act.asset_data.description = a["note"]
        for e in a["events"]:
            mk = act.pose_markers.new(e["strike"]); mk.frame = int(round(e["t"] * FPS)) + 1
        end = a["keys"][-1]["pose"]["pelvis"]["pos"]; st = a["keys"][0]["pose"]["pelvis"]["pos"]
        man.append({"action": act.name, "category": a["cat"], "note": a["note"], "loop": mo.loop, "frames": mo.n, "seconds": round((mo.n - 1) / FPS, 3),
                    "travel_forward_m": round(end[1] - st[1], 3), "travel_left_m": round(end[0] - st[0], 3),
                    "events": [dict(e, frame=int(round(e["t"] * FPS)) + 1) for e in a["events"]], "keys": nk})
    print("FM_BAKED %d actions, %d frames, %.0f s" % (len(man), sum(m["frames"] for m in man), time.time() - t0))
    idle = bpy.data.actions.get("FM_Idle_Fight") or bpy.data.actions[man[0]["action"]]
    arm.animation_data.action = idle
    if arm.animation_data.action_slot is None and len(idle.slots):
        arm.animation_data.action_slot = idle.slots[0]
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, int(idle.frame_end); sc.frame_set(1)
    if out:
        out = os.path.abspath(out)
        with open(os.path.join(os.path.dirname(out), arg("--manifest", "manifest.json")), "w", encoding="utf-8") as fh:
            json.dump({"fps": FPS, "character": "FM_Rig", "actions": man}, fh, indent=1)
        write_catalogs(os.path.dirname(out))
        bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
        print("FM_SAVED", out)


if __name__ == "__main__":
    main()
