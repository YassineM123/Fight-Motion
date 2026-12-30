"""Stage 1: the anatomical base body.

    blender -b --factory-startup --python s1_body.py

MakeHuman CC0 base mesh (all quads, edge loops around every joint) through MPFB. A set of its anatomical
morph targets is solved so that the body matches the brief's tape measurements; then the game_engine
skeleton (the bone names used by the motion library) is fitted. Saves build/s1.blend."""
import glob
import gzip
import importlib
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa


def enable_mpfb():
    import addon_utils
    mods = [m.__name__ for m in addon_utils.modules() if m.__name__.endswith(".mpfb") or m.__name__ == "mpfb"]
    bpy.ops.preferences.addon_enable(module=mods[0])
    return mods[0]


def load_target(root, name, n):
    """MakeHuman target file -> dense delta array in Blender axes (decimetres -> 0.1 m units applied by caller)."""
    cache = os.path.join(WORK, "targets", name + ".npy")
    if os.path.exists(cache):
        return np.load(cache)
    f = glob.glob(os.path.join(root, "**", name + ".target.gz"), recursive=True)
    if not f:
        raise RuntimeError("target not found: " + name)
    d = np.zeros((n, 3))
    with gzip.open(f[0], "rt", encoding="utf-8") as fh:
        for ln in fh:
            p = ln.split()
            if len(p) == 4 and not ln.startswith("#"):
                x, y, z = float(p[1]), float(p[2]), float(p[3])
                d[int(p[0])] = (x, -z, y)          # MakeHuman is Y-up, facing +Z
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    np.save(cache, d)
    return d


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    pkg = enable_mpfb()
    HumanService = importlib.import_module(pkg + ".services.humanservice").HumanService
    TargetService = importlib.import_module(pkg + ".services.targetservice").TargetService
    data = os.path.join(os.path.dirname(importlib.import_module(pkg).__file__), "data", "targets")

    def human(muscle, weight):
        macro = TargetService.get_default_macro_info_dict()
        macro.update({"gender": 1.0, "age": 0.5, "muscle": muscle, "weight": weight, "proportions": 1.0, "height": 0.62})
        ob = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                                       feet_on_ground=False, scale=0.1, macro_detail_dict=macro)
        bpy.context.view_layer.objects.active = ob
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        bpy.context.view_layer.update()
        ob.data.transform(ob.matrix_world); ob.matrix_world = Matrix.Identity(4)
        return ob

    body = human(1.0, 0.5)
    n = len(body.data.vertices)
    co0 = np.empty(n * 3); body.data.vertices.foreach_get("co", co0); co0 = co0.reshape(-1, 3)
    gi = {g.name: g.index for g in body.vertex_groups}
    is_body = np.zeros(n, bool)
    for v in body.data.vertices:
        is_body[v.index] = any(g.group == gi["body"] for g in v.groups)
    ed_all = np.array([e.vertices[:] for e in body.data.edges])
    ed = ed_all[is_body[ed_all].all(1)]

    # ---- symmetric controls: name -> dense delta (targets are in decimetres: x 0.1)
    def T(*names):
        return sum(load_target(data, nm, n) for nm in names) * 0.1

    def pair(stem):
        return T("l-" + stem, "r-" + stem)

    ctl = {
        "vshape": T("torso-vshape-incr"), "dorsi": T("torso-muscle-dorsi-incr"), "pec": T("torso-muscle-pectoral-incr"),
        "delt": pair("upperarm-shoulder-muscle-incr"), "uarm": pair("upperarm-muscle-incr"), "larm": pair("lowerarm-muscle-incr"),
        "uleg": pair("upperleg-muscle-incr"), "lleg": pair("lowerleg-muscle-incr"),
        "bust": T("measure-bust-circ-incr"), "waist": T("measure-waist-circ-incr"), "waist_": T("measure-waist-circ-decr"),
        "hips": T("measure-hips-circ-incr"), "hips_": T("measure-hips-circ-decr"),
        "sh": T("measure-shoulder-dist-incr"), "sh_": T("measure-shoulder-dist-decr"),
        "ual": T("measure-upperarm-length-incr"), "ual_": T("measure-upperarm-length-decr"),
        "lal": T("measure-lowerarm-length-incr"), "lal_": T("measure-lowerarm-length-decr"),
        "ulh": T("measure-upperleg-height-incr"), "ulh_": T("measure-upperleg-height-decr"),
        "llh": T("measure-lowerleg-height-incr"), "llh_": T("measure-lowerleg-height-decr"),
        "uac": T("measure-upperarm-circ-incr"), "uac_": T("measure-upperarm-circ-decr"),
        "foot": pair("foot-scale-incr"), "foot_": pair("foot-scale-decr"),
        "tone": T("stomach-tone-incr"), "ptone": T("pelvis-tone-incr"), "bulge": T("bulge-decr"),
        "neckc": T("measure-neck-circ-incr"), "hand_": pair("hand-scale-decr"), "butt": T("buttocks-volume-decr"),
        "thz": T("torso-scale-horiz-incr"), "thz_": T("torso-scale-horiz-decr"),
        "nap": T("measure-napetowaist-dist-incr"), "nap_": T("measure-napetowaist-dist-decr"),
    }
    # ---- fixed artistic choices, then the solved ones: (positive control, negative control or None)
    w = {k: 0.0 for k in ctl}
    w.update(vshape=0.10, dorsi=0.30, pec=0.25, delt=0.35, uarm=0.45, larm=0.75, uleg=0.45, lleg=0.6, tone=0.6, ptone=0.6,
             bulge=1.0, neckc=0.35, hand_=0.42, lal_=0.25, butt=0.10)
    idx = {k: np.where(np.abs(ctl[k]).sum(1) > 0)[0] for k in ctl}

    def shape(w):
        co = co0.copy()
        for k, v in w.items():
            if v:
                co[idx[k]] += ctl[k][idx[k]] * v
        z0, z1 = co[is_body, 2].min(), co[is_body, 2].max()
        s = SPEC["height"] / 100.0 / (z1 - z0)
        co[:, 2] -= z0
        return co * s

    groups = {}
    for g in body.vertex_groups:
        groups[g.name] = np.array([v.index for v in body.data.vertices if any(e.group == g.index and e.weight > 0 for e in v.groups)], int)
    jnt = lambda co, nm: co[groups["joint-" + nm]].mean(0)   # noqa: E731  (joint cubes of the helper mesh)
    print("FM_JOINTS", sorted(k for k in groups if k.startswith("joint-"))[:80])

    def measure(co):
        c = co[is_body]
        m = {}
        sh, el, wr = jnt(co, "l-shoulder"), jnt(co, "l-elbow"), jnt(co, "l-hand")
        hip, kn, an = jnt(co, "l-upper-leg"), jnt(co, "l-knee"), jnt(co, "l-ankle")
        tip = c[(c - wr) @ unit(wr - el) > 0]
        tip = tip[(tip[:, 0] > 0.3)]
        hand_len = ((tip - wr) @ unit(jnt(co, "l-finger-3-4") - wr)).max() if len(tip) else 0.19
        m["span"] = 200.0 * (sh[0] + np.linalg.norm(el - sh) + np.linalg.norm(wr - el) + hand_len)
        # torso slices: only edges whose ends are nearer to the trunk than to the arm
        arm_ax = unit(el - sh)
        ax = np.abs(co[:, 0]); rel = np.stack([ax, co[:, 1], co[:, 2]], 1) - sh
        in_arm = (rel @ arm_ax > 0.035) & (ax > sh[0] - 0.005)
        ted = ed[~in_arm[ed].any(1)]
        zs = np.linspace(hip[2] + 0.02, sh[2] - 0.02, 34)
        per = np.array([100 * tape(co, ted, (0, 0, z), (0, 0, 1)) for z in zs])
        chest_zone = zs > sh[2] - 0.20
        m["chest"] = per[chest_zone].max(); m["chest_z"] = zs[chest_zone][per[chest_zone].argmax()]
        wz = (zs > hip[2] + 0.08) & (zs < sh[2] - 0.2)
        m["waist"] = per[wz].min(); m["waist_z"] = zs[wz][per[wz].argmin()]
        def limb(a, b, rad):          # edges that belong to the limb a-b only
            ax_ = unit(b - a); r_ = co - a; t_ = r_ @ ax_
            ok = np.linalg.norm(r_ - np.outer(t_, ax_), axis=1) < rad
            return ed[ok[ed].all(1)]
        aed, fed = limb(sh, el, 0.10), limb(el, wr, 0.09)
        m["biceps"] = max(100 * tape(co, aed, sh + (el - sh) * t, el - sh) for t in np.linspace(0.45, 0.75, 7))
        m["forearm"] = max(100 * tape(co, fed, el + (wr - el) * t, wr - el) for t in np.linspace(0.15, 0.5, 7))
        led = ed[(co[ed][:, :, 0] > 0.004).all(1)]
        m["thigh"] = max(100 * tape(co, led, hip + (kn - hip) * t, kn - hip) for t in np.linspace(0.3, 0.5, 5))
        m["calf"] = max(100 * tape(co, led, kn + (an - kn) * t, an - kn) for t in np.linspace(0.15, 0.45, 7))
        mid = c[np.abs(c[:, 0]) < 0.006]
        m["inseam"] = 100 * mid[(mid[:, 2] > 0.5) & (mid[:, 2] < 1.1)][:, 2].min()
        f = c[(c[:, 2] < 0.08) & (c[:, 0] > 0)]
        fd = unit((jnt(co, "l-foot-1") - an) * [1, 1, 0]) if "joint-l-foot-1" in groups else np.array([0, -1, 0])
        m["foot"] = 100 * np.ptp(f @ fd)
        # deltoid to deltoid (straight) and shoulder point to shoulder point over the back (tape)
        dz = np.abs(c[:, 2] - (sh[2] - 0.045)) < 0.03
        m["bideltoid"] = 200 * c[dz & (np.abs(c[:, 0]) < sh[0] + 0.09)][:, 0].max()
        m["joint_w"] = 200 * sh[0]
        m["neck"] = 100 * tape(co, ted, jnt(co, "neck"), (0, 0, 1))
        return m

    m0 = measure(shape(w)); print("FM_START", {k: round(float(v), 1) for k, v in m0.items()})
    # solved controls. joint_w: distance between the shoulder joints that gives a 53 cm tailor's shoulder width
    solve = [(("uac",), ("uac_",), "biceps", SPEC["biceps"] - 1.0), (("ulh", "llh"), ("ulh_", "llh_"), "inseam", SPEC["inseam"] - 0.4),
             (("ual", "lal"), ("ual_", "lal_"), "span", SPEC["span"]), (("foot",), ("foot_",), "foot", SPEC["foot"] + 0.25),
             (("sh",), ("sh_",), "joint_w", 41.6)]
    val = np.zeros(len(solve))

    def with_val(val):
        q = dict(w)
        for (pos, neg, _, _), v in zip(solve, val):
            if v >= 0 or neg is None:
                for k in pos:
                    q[k] = w[k] + v
            else:
                for k in neg:
                    q[k] = w[k] - v
        return q

    for it in range(7):
        m = measure(shape(with_val(val)))
        r = np.array([m[s[2]] - s[3] for s in solve])
        print("FM_SOLVE", it, np.round(val, 2), "err", np.round(r, 2))
        if np.abs(r).max() < 0.1:
            break
        J = np.zeros((len(solve), len(solve)))
        for j in range(len(solve)):
            v2 = val.copy(); h = 0.15 if val[j] >= 0 else -0.15; v2[j] += h
            m2 = measure(shape(with_val(v2)))
            J[:, j] = [(m2[s[2]] - m[s[2]]) / h for s in solve]
        step = np.linalg.lstsq(J.T @ J + 0.02 * np.eye(len(solve)), -J.T @ r, rcond=None)[0]
        val = np.clip(val + np.clip(step, -0.8, 0.8), -1.6, 1.6)
    co = shape(with_val(val))
    # ---- trunk: half-widths (m) and girths (cm) by height, read from the reference sheet at 185 cm
    Z_ = np.array([0.90, 0.96, 1.03, 1.10, 1.16, 1.21, 1.26, 1.31, 1.36, 1.41, 1.46])
    X_ = np.array([.177, .176, .161, .149, .1465, .149, .163, .182, .192, .196, .200])
    G_ = np.array([101., 101., 92., 83.5, 81.3, 83.0, 92.0, 103.5, 110.8, 110.0, 108.0])
    sh, el = jnt(co, "l-shoulder"), jnt(co, "l-elbow")
    arm_ax = unit(el - sh)
    ax = np.abs(co[:, 0]); t_arm = (np.stack([ax, co[:, 1], co[:, 2]], 1) - sh) @ arm_ax
    legs = smooth01(0.90, 1.04, co[:, 2])
    mask = legs * (1 - smooth01(1.36, 1.52, co[:, 2])) * (1 - smooth01(0.0, 0.05, t_arm) * (ax > sh[0] - 0.03))
    ted = ed[~((t_arm > 0.03) & (ax > sh[0] - 0.02))[ed].any(1)]
    for _ in range(6):
        zs = np.linspace(0.98, 1.36, 30)
        sx, sy, yc = [], [], []
        for z in zs:
            P = slice_points(co, ted, (0, 0, z), (0, 0, 1))
            wx = np.abs(P[:, 0]).max(); per = 100 * tape(co, ted, (0, 0, z), (0, 0, 1))
            fx = np.interp(z, Z_, X_) / wx
            P2 = P[:, :2].copy(); P2[:, 0] *= fx
            c_ = 0.5 * (P2[:, 1].max() + P2[:, 1].min())
            fy = 1.0
            for _k in range(8):
                Q = P2.copy(); Q[:, 1] = c_ + (Q[:, 1] - c_) * fy
                fy *= 1 + 1.6 * (np.interp(z, Z_, G_) / (100 * hull_perimeter(Q)) - 1)
            sx.append(np.clip(fx, .85, 1.15)); sy.append(np.clip(fy, .85, 1.15)); yc.append(c_)
        ker = np.exp(-0.5 * (np.arange(-5, 6) / 2.4) ** 2); ker /= ker.sum()
        sm = lambda a_: np.convolve(np.pad(a_, 5, mode="edge"), ker, "valid")   # noqa: E731
        fx, fy, cy = (np.interp(co[:, 2], zs, sm(np.array(q))) for q in (sx, sy, yc))
        co[:, 0] *= 1 + (fx - 1) * mask * 0.7
        co[:, 1] = co[:, 1] + (co[:, 1] - cy) * (fy - 1) * mask * 0.7
    print("FM_BASE", {k: round(float(v), 2) for k, v in measure(co).items()})
    body.data.vertices.foreach_set("co", co.ravel()); body.data.update()

    HumanService.add_builtin_rig(body, "game_engine", import_weights=True)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    bpy.context.view_layer.update()
    print("FM_MW", arm.matrix_world, body.matrix_world)
    body.name = "FM_Body"; arm.name = "FM_Rig"
    for md in list(body.modifiers):
        if md.type != 'ARMATURE':
            body.modifiers.remove(md)
    for o in list(bpy.data.objects):
        if o not in (body, arm):
            bpy.data.objects.remove(o, do_unlink=True)
    # joint positions are fitted now: the helper geometry (joint cubes, skirt, hair ...) can go
    import bmesh
    bm = bmesh.new(); bm.from_mesh(body.data); dl = bm.verts.layers.deform.verify()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if gi["body"] not in v[dl]], context='VERTS')
    bm.to_mesh(body.data); bm.free()
    os.makedirs(WORK, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "s1.blend"))
    print("FM_S1_SAVED")


main()
