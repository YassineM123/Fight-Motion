"""Fight Motion Combat - measures every action on the finished file (inside Blender), not on the solver's intentions.

  blender -b FILE --python validate.py -- --out report.json [--only A,B] [--part 0/3] [--mesh-step 6]

Joint checks run on every frame; mesh checks (floor, equipment intersections) on every n-th frame + impacts.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine as EN  # noqa: E402
import library as LB  # noqa: E402
import preview as PV  # noqa: E402
from bake import Baker, motion_of  # noqa: E402

FPS, SIDES = 60, ("l", "r")
LIMITS = {"elbow_flex": (0, 150), "knee_flex": (0, 152), "hip_flex": (-32, 132), "hip_abd": (-42, 62), "neck": (0, 72), "waist_twist": (0, 50), "wrist": (0, 78), "shoulder_ext": (0, 178)}


def ang(a, b):
    return math.degrees(a.angle(b, 0.0))


def parts_of(obs):
    """Vertex -> body part, from the skin weights."""
    out = {}
    for n in ("FM_Body", "FM_Shirt", "FM_Shorts", "FM_Gloves", "FM_Shin"):
        ob = obs[n]; g = {x.index: x.name for x in ob.vertex_groups}
        lab = []
        for v in ob.data.vertices:
            best = max((e for e in v.groups if g[e.group] != "fm_hidden"), key=lambda e: e.weight, default=None)
            b = g[best.group] if best else ""
            s = b[-1] if b.endswith(("_l", "_r")) else ""
            if n == "FM_Gloves":
                lab.append("glove_" + ("l" if v.co.x > 0 else "r"))
            elif n == "FM_Shin":
                lab.append("shin_" + ("l" if v.co.x > 0 else "r"))
            elif n == "FM_Shirt":
                lab.append("" if b.startswith(("upperarm", "clavicle")) else "torso")
            elif n == "FM_Shorts":
                lab.append("shorts_" + ("l" if v.co.x > 0 else "r"))
            else:
                lab.append("head" if b == "head" else "forearm_" + s if b.startswith("lowerarm") else "thigh_" + s if b.startswith("thigh") else "")
        out[n] = lab
    return out


PAIRS = [("glove_l", "head"), ("glove_r", "head"), ("glove_l", "glove_r"), ("glove_l", "torso"), ("glove_r", "torso"), ("shin_l", "shin_r"),
         ("forearm_l", "head"), ("forearm_r", "head"), ("forearm_l", "torso"), ("forearm_r", "torso"), ("forearm_l", "forearm_r"),
         ("glove_l", "forearm_r"), ("glove_r", "forearm_l"),
         ("glove_l", "shorts_l"), ("glove_r", "shorts_r"), ("glove_l", "shorts_r"), ("glove_r", "shorts_l"), ("shin_l", "thigh_r"), ("shin_r", "thigh_l")]


class MeshProbe:
    def __init__(self, obs):
        self.obs = obs
        self.lab = parts_of(obs)
        self.faces = {}
        for n, lab in self.lab.items():
            hid = set()
            if n == "FM_Body":
                gi = obs[n].vertex_groups["fm_hidden"].index
                hid = {v.index for v in obs[n].data.vertices if any(e.group == gi for e in v.groups)}
            for p in obs[n].data.polygons:
                vs = p.vertices
                k = lab[vs[0]]
                if k and all(lab[i] == k for i in vs) and not hid.intersection(vs):
                    self.faces.setdefault(k, (n, []))[1].append(tuple(vs))
        for o in obs.values():             # same vertex order as the rest mesh: no subdivision, no mask
            for m in o.modifiers:
                if m.type in ('SUBSURF', 'MASK'):
                    m.show_viewport = False

    def read(self):
        dg = bpy.context.evaluated_depsgraph_get()
        co, low = {}, 9.0
        for n, o in self.obs.items():
            e = o.evaluated_get(dg); me = e.data
            a = np.empty(len(me.vertices) * 3, dtype=np.float32); me.vertices.foreach_get("co", a)
            co[n] = a.reshape(-1, 3); low = min(low, float(co[n][:, 2].min()))
        tree, res = {}, {}
        for k, (n, f) in self.faces.items():
            used = sorted({i for p in f for i in p}) if (k, "map") not in self.__dict__.setdefault("cache", {}) else None
            if used is not None:
                mp = {v: i for i, v in enumerate(used)}
                self.cache[k, "map"] = (np.array(used), [tuple(mp[i] for i in p) for p in f])
            idx, ff = self.cache[k, "map"]
            v = co[n][idx]
            tree[k] = (BVHTree.FromPolygons([tuple(x) for x in v.tolist()], ff), v)
        for a, b in PAIRS:
            va, vb = tree[a][1], tree[b][1]
            if (va.min(0) > vb.max(0)).any() or (vb.min(0) > va.max(0)).any():
                continue
            pr = tree[a][0].overlap(tree[b][0])
            if not pr:
                continue
            # depth: how far vertices of a are behind the surface of b
            depth = 0.0
            fa = self.cache[a, "map"][1]
            for vi in list({i for p, _ in pr for i in fa[p]})[:160]:
                p = Vector(va[vi].tolist())
                loc, nrm, _, d = tree[b][0].find_nearest(p)
                if loc and (p - loc).dot(nrm) < 0:
                    depth = max(depth, d)
            if depth > 0.004:
                res[a + " x " + b] = round(depth * 1000, 1)
        return low, res


def check(arm, bk, a, probe, step):
    act = bpy.data.actions["FM_" + a["name"]]
    PV.use_action(arm, act)
    sc = bpy.context.scene
    mo = motion_of(bk.rig, a)
    want = mo.frames()
    n = int(act.frame_end)
    names = [b.name for b in arm.data.bones if b.use_deform]
    P = {b: np.zeros((n, 3)) for b in names}
    J = {k: [] for k in ("elbow_flex", "knee_flex", "hip_flex", "hip_abd", "neck", "waist_twist", "wrist")}
    Jat = {}
    err, sole = 0.0, {s: np.zeros((n, 3, 3)) for s in SIDES}
    err_at = ""
    lows, hits, com_out = [], {}, 0.0
    ev = {e["frame"] if "frame" in e else int(round(e["t"] * FPS)) + 1 for e in a["events"]}
    rest = {b.name: b.matrix_local.inverted() for b in arm.data.bones}
    for f in range(1, n + 1):
        sc.frame_set(f)
        pb = arm.pose.bones
        for b in names:
            P[b][f - 1] = pb[b].head
        Dw, Hd, _, info = want[f - 1]
        for b in ("hand_l", "hand_r", "lowerarm_l", "lowerarm_r", "calf_l", "calf_r", "foot_l", "foot_r", "head"):
            d = (pb[b].head - Hd[b]).length
            if d > err:
                err, err_at = d, "%s f%d" % (b, f)
        M = {b: pb[b].matrix @ rest[b] for b in ("pelvis", "spine_03", "head", "foot_l", "foot_r", "ball_l", "ball_r")}
        pel, che = M["pelvis"].to_3x3(), M["spine_03"].to_3x3()
        J["neck"].append(math.degrees((che.transposed() @ M["head"].to_3x3()).to_quaternion().angle))
        rel = (pel.transposed() @ che).to_quaternion()
        J["waist_twist"].append(abs(math.degrees(2 * math.atan2(rel.z, rel.w))) if rel.w >= 0 else abs(math.degrees(2 * math.atan2(-rel.z, -rel.w))))
        for s in SIDES:
            h = lambda b: pb[b + s].head
            J["elbow_flex"].append(ang(h("lowerarm_") - h("upperarm_"), h("hand_") - h("lowerarm_")))
            J["knee_flex"].append(ang(h("calf_") - h("thigh_"), h("foot_") - h("calf_")))
            t = pel.transposed() @ (h("calf_") - h("thigh_")).normalized()
            el = math.degrees(math.acos(max(-1, min(1, -t.z))))          # with the leg out to the side the sagittal angle is undefined:
            J["hip_flex"].append(math.degrees(math.atan2(-t.y, -t.z)) if abs(t.x) < 0.5 else math.copysign(el, -t.y) if t.y < 0 else 0.0)
            if J["hip_flex"][-1] > 125:
                Jat["hip_flex_" + s] = f
            J["hip_abd"].append(math.degrees(math.asin(max(-1, min(1, t.x * (1 if s == "l" else -1))))))
            J["wrist"].append(ang(pb["hand_" + s].matrix.to_3x3().col[1], pb["lowerarm_" + s].matrix.to_3x3().col[1]))
            for i, q in enumerate(bk.rig.sole[s]):
                sole[s][f - 1, i] = M[("foot_" if i < 2 else "ball_") + s] @ q
        if (f - 1) % step == 0 or f in ev or f == n:
            low, hit = probe.read()
            lows.append(low)
            for k, d in hit.items():
                if d > hits.get(k, (0, 0))[0]:
                    hits[k] = (d, f)
        if not mo.ground and a["opts"].get("balance", True):
            pts = [Vector((*(P["foot_" + s][f - 1] * .45 + P["ball_" + s][f - 1] * .55)[:2], 0)) for s in SIDES if sole[s][f - 1, :, 2].min() < 0.10]
            if pts:
                c = mo.com({b: Vector(P[b][f - 1]) for b in names}); c.z = 0
                if len(pts) == 1:
                    d = (c - pts[0]).length
                else:
                    ab = pts[1] - pts[0]; u = max(0, min(1, (c - pts[0]).dot(ab) / ab.length_squared)); d = (c - (pts[0] + ab * u)).length
                com_out = max(com_out, d)
    # foot sliding: the point of the sole that carries the weight must not travel
    slide, slide_at, total = 0.0, "", 0.0
    for s in SIDES:
        z = sole[s][:, :, 2]
        for f in range(1, n):
            i = int(z[f].argmin())
            if z[f, i] < 0.006 and z[f - 1, i] < 0.006:
                d = float(np.linalg.norm(sole[s][f, i, :2] - sole[s][f - 1, i, :2]))
                total += d
                if d > slide:
                    slide, slide_at = d, "%s f%d" % (s, f + 1)
    v = {b: np.linalg.norm(np.diff(P[b], axis=0), axis=1) * FPS for b in P}
    ac = {b: np.linalg.norm(np.diff(P[b], 2, axis=0), axis=1) * FPS * FPS for b in ("pelvis", "head", "hand_l", "hand_r", "foot_l", "foot_r")}
    jl = {}
    for k, x in J.items():
        lo, hi = LIMITS[k]
        jl[k] = [round(min(x)), round(max(x)), bool(min(x) >= lo - 1 and max(x) <= hi + 1)]
    strikes = []
    for e in a["events"]:
        limb = e["limb"]
        if limb not in v:
            continue
        f = int(round(e["t"] * FPS)); lo = max(0, f - 12)
        w = v[limb][lo:f + 6]
        pk = lo + int(w.argmax())
        on = pk
        while on > 0 and v[limb][on] > 0.2 * v[limb][pk]:
            on -= 1
        strikes.append({"strike": e["strike"], "limb": limb, "peak_ms": round(float(w.max()), 1), "accel_time": round((pk - on) / FPS, 3), "peak_before_impact": round((f - pk) / FPS, 3)})
    ends = None
    if mo.loop:
        ends = round(max(float(np.linalg.norm(P[b][0] - P[b][-1])) for b in names) * 1000, 2)
    r = {"action": act.name, "frames": n, "rig_error_mm": round(err * 1000, 2), "rig_error_at": err_at, "slide_mm_per_frame": round(slide * 1000, 2), "slide_at": slide_at, "slide_total_mm": round(total * 1000, 1),
         "lowest_point_mm": round(min(lows) * 1000, 1), "joints": jl, "joints_at": Jat, "intersections_mm": {k: list(d) for k, d in sorted(hits.items(), key=lambda x: -x[1][0])},
         "strikes": strikes, "loop_gap_mm": ends, "com_outside_support_cm": round(com_out * 100, 1),
         "max_acc_ms2": {b: int(x.max()) for b, x in ac.items()}, "max_pelvis_speed": round(float(v["pelvis"].max()), 2)}
    r["fail"] = [k for k, bad in (("rig", err > 0.003), ("slide", slide > 0.003), ("floor", min(lows) < -0.015), ("limits", not all(x[2] for x in jl.values())),
                                  ("intersect", any(d[0] > 15 for d in hits.values())), ("loop", ends is not None and ends > 0.5), ("balance", com_out > 0.16)) if bad]
    return r


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    arg = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
    arm = bpy.data.objects["FM_Rig"]
    obs = {o.name: o for o in bpy.data.collections["FM_Character"].all_objects if o.type == 'MESH' and not o.name.startswith("FM_Print")}
    probe = MeshProbe(obs)
    bk = Baker(arm)
    todo = [a for a in LB.ACTIONS if "FM_" + a["name"] in bpy.data.actions]
    if arg("--only"):
        todo = [a for a in todo if any(w in a["name"] for w in arg("--only").split(","))]
    k, n = map(int, arg("--part", "0/1").split("/"))
    out = []
    for a in todo[k::n]:
        r = check(arm, bk, a, probe, int(arg("--mesh-step", 6)))
        out.append(r)
        print("FM_V %-34s rig %.1f slide %.1f(%s) low %.0f com %.0f %s %s %s" % (r["action"][3:], r["rig_error_mm"], r["slide_mm_per_frame"], r["slide_at"], r["lowest_point_mm"], r["com_outside_support_cm"],
              " ".join("%s=%s" % (k_, v[:2]) for k_, v in r["joints"].items() if not v[2]), " ".join("%s:%.0f@%d" % (k_, *d) for k_, d in list(r["intersections_mm"].items())[:4]),
              " ".join("%s %.1fm/s" % (s["strike"], s["peak_ms"]) for s in r["strikes"])), "FAIL " + ",".join(r["fail"]) if r["fail"] else "ok", flush=True)
    with open(arg("--out"), "w") as fh:
        json.dump(out, fh, indent=1)


if __name__ == "__main__":
    main()
