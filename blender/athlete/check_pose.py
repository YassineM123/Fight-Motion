"""Deformation test: fighting poses, skin showing through the kit, IK/FK switch.
    blender -b build/s6.blend --python check_pose.py -- out_dir [pose,pose]"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import posing
import studio

a = sys.argv[sys.argv.index("--") + 1:]; out = a[0]; want = a[1].split(",") if len(a) > 1 else None
rig = bpy.data.objects["FM_Rig"]
GUARD = {"clavicle_l": ((.18, -.03, -.03), 0), "clavicle_r": ((-.18, -.03, -.03), 0), "upperarm_l": ((.22, -.50, -.84), 20), "lowerarm_l": ((-.18, -.42, .89), 0),
         "upperarm_r": ((-.30, -.22, -.93), -20), "lowerarm_r": ((.30, -.48, .82), 0), "hand_l": ((-.10, -.40, .91), 0), "hand_r": ((.22, -.46, .86), 0)}
LEGS = {"thigh_l": ((.12, -.30, -.95), 0), "calf_l": ((.05, .14, -.99), 0), "foot_l": ((.15, -.88, -.45), 0), "thigh_r": ((-.14, .02, -.99), 0), "calf_r": ((-.06, .36, -.93), 0), "foot_r": ((-.55, -.72, -.42), 0)}
POSES = {
    "guard": {**GUARD, **LEGS, "spine_01": ((0, -.12, 1), 0), "spine_02": ((0, -.16, 1), 0), "spine_03": ((0, -.06, 1), 0)},
    "cross": {**GUARD, **LEGS, "spine_02": ((0, -.12, 1), 18), "spine_03": ((0, .0, 1), 36), "clavicle_r": ((-.10, -.16, .0), 0), "upperarm_r": ((.12, -.98, .02), -30), "lowerarm_r": ((.10, -.99, .02), -20), "hand_r": ((.08, -1, .0), 0)},
    "highkick": {**GUARD, "spine_01": ((-.25, .10, .96), 0), "spine_02": ((-.32, .12, .94), 0), "spine_03": ((-.36, .20, .90), 0), "thigh_l": ((.42, -.80, .42), 0), "calf_l": ((.36, -.80, .48), 0), "foot_l": ((.30, -.55, .78), 0),
                 "thigh_r": ((-.05, .03, -1), 0), "calf_r": ((-.02, .06, -1), 0), "foot_r": ((-.6, -.7, -.42), 0)},
    "knee": {**GUARD, "spine_02": ((0, .10, 1), 0), "thigh_l": ((.05, -.92, .38), 0), "calf_l": ((.02, .42, -.90), 0), "foot_l": ((.05, -.30, -.95), 0), "thigh_r": ((-.05, .10, -1), 0), "calf_r": ((-.02, .10, -1), 0), "foot_r": ((-.3, -.85, -.42), 0)},
    "sprawl": {"spine_01": ((0, -.62, .78), 0), "spine_02": ((0, -.72, .69), 0), "spine_03": ((0, -.70, .70), 0), "neck_01": ((0, -.55, .83), 0), "head": ((0, -.25, .97), 0),
               "upperarm_l": ((.42, -.72, -.55), 0), "lowerarm_l": ((-.12, -.95, -.30), 0), "upperarm_r": ((-.42, -.72, -.55), 0), "lowerarm_r": ((.12, -.95, -.30), 0),
               "thigh_l": ((.45, -.72, -.53), 0), "calf_l": ((.05, .55, -.83), 0), "foot_l": ((.3, -.85, -.42), 0), "thigh_r": ((-.45, -.72, -.53), 0), "calf_r": ((-.05, .55, -.83), 0), "foot_r": ((-.3, -.85, -.42), 0)},
}
OB = {k: bpy.data.objects["FM_" + k] for k in ("Body", "Shirt", "Shorts", "Gloves", "ShinGuards")}
sm = OB["Body"].modifiers.get("Render smooth")


def posed(ob, normals=False):
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = ev.to_mesh(); n = len(me.vertices)
    c = np.empty(n * 3); me.vertices.foreach_get("co", c); nr = np.empty(n * 3); me.vertices.foreach_get("normal", nr); f = [p.vertices[:] for p in me.polygons]; ev.to_mesh_clear()
    return c.reshape(-1, 3), nr.reshape(-1, 3), f


gi = OB["Body"].vertex_groups["fm_hidden"].index
hidden = np.array([v.index for v in OB["Body"].data.vertices if any(g.group == gi for g in v.groups)])


def exposed():
    """Hidden skin vertices with no cloth in front of them (3 cm along the normal)."""
    trees = []
    for k in OB:
        if k != "Body":
            c, _, f = posed(OB[k]); trees.append(BVHTree.FromPolygons([Vector(p) for p in c], f))
    c, n, _ = posed(OB["Body"]); bad = []
    for i in hidden:
        o, d = Vector(c[i]), Vector(n[i])
        if not any(t.ray_cast(o - d * 0.0005, d, 0.09)[0] is not None for t in trees):
            bad.append(i)
    return bad, c


def ik_test():
    """FK pose -> controls placed on the same wrists/ankles, switch to IK: the limbs must stay where they are."""
    res = {}
    bones = [b + "_" + s for s in "lr" for b in ("upperarm", "lowerarm", "hand", "thigh", "calf", "foot")]
    vl = bpy.context.view_layer; posing.clear(rig); vl.update()
    P0 = {b: rig.pose.bones[b].matrix.copy() for b in bones}
    for p in ("IK_arm_l", "IK_arm_r", "IK_leg_l", "IK_leg_r"):
        rig[p] = 1.0
    rig.update_tag(); vl.update()
    res["rest"] = max((rig.pose.bones[b].matrix.translation - P0[b].translation).length for b in bones) * 1000, max(math.degrees(rig.pose.bones[b].matrix.to_quaternion().rotation_difference(P0[b].to_quaternion()).angle) for b in bones)
    for s, sx in (("l", 1), ("r", -1)):                                  # reach forwards, step up
        rig.pose.bones["IK_hand_" + s].matrix = rig.pose.bones["IK_hand_" + s].matrix.copy(); m = rig.pose.bones["IK_hand_" + s].matrix.copy(); m.translation = Vector((sx * .18, -.52, 1.42)); rig.pose.bones["IK_hand_" + s].matrix = m
        m = rig.pose.bones["IK_foot_" + s].matrix.copy(); m.translation = m.translation + Vector((0, -.10, .22 if s == "l" else .03)); rig.pose.bones["IK_foot_" + s].matrix = m
    vl.update()
    res["reach"] = max((rig.pose.bones[c + "_" + s].matrix.translation - rig.pose.bones["IK_" + c + "_" + s].matrix.translation).length for c in ("hand", "foot") for s in "lr") * 1000
    kn = rig.pose.bones["calf_l"].matrix.translation; hp = rig.pose.bones["thigh_l"].matrix.translation; an = rig.pose.bones["foot_l"].matrix.translation
    res["knee_forward_cm"] = -100 * (kn.y - 0.5 * (hp.y + an.y))
    el = rig.pose.bones["lowerarm_l"].matrix.translation; sh = rig.pose.bones["upperarm_l"].matrix.translation; wr = rig.pose.bones["hand_l"].matrix.translation
    res["elbow_below_line_cm"] = 100 * (0.5 * (sh.z + wr.z) - el.z)
    for p in ("IK_arm_l", "IK_arm_r", "IK_leg_l", "IK_leg_r"):
        rig[p] = 0.0
    for b in rig.pose.bones:
        b.matrix_basis.identity()
    rig.update_tag(); vl.update()
    c0 = rig.pose.bones["index_03_l"].tail.copy(); q = rig.pose.bones["CTRL_fist_l"]; q.rotation_euler = (math.radians(50), 0, 0); vl.update()
    res["fist_moves_fingertip_cm"] = 100 * (rig.pose.bones["index_03_l"].tail - c0).length; q.rotation_euler = (0, 0, 0); vl.update()
    return res


if want is None or "ik" in want:
    print("FM_IK", ik_test())
if want != ["ik"]:
    cam, piv = studio.setup(620, 760, 24); sc = bpy.context.scene
    for name in [p for p in (want or POSES) if p != "ik"]:
        posing.apply(rig, POSES[name]); posing.fist(rig, 1.0); bpy.context.view_layer.update()
        c = posed(OB["Body"])[0]; dz = -float(c[:, 2].min()); posing.apply(rig, POSES[name], offset=(0, 0, dz)); posing.fist(rig, 1.0); bpy.context.view_layer.update()
        bad, c = exposed()
        print("FM_POSE %-9s exposed %d of %d covered skin vertices" % (name, len(bad), len(hidden)), [tuple(np.round(c[i], 2)) for i in bad[:6]], flush=True)
        for v in ("front_left", "back_left", "front"):
            studio.aim(cam, piv, v, (0.05, -0.12, 0.92), 2.15); sc.render.filepath = os.path.join(out, "pose_%s_%s.png" % (name, v)); sc.render.image_settings.file_format = 'PNG'; bpy.ops.render.render(write_still=True)
