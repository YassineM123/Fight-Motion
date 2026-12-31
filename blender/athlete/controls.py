"""Animator controls on top of the deform skeleton: IK/FK arms and legs, finger curls.

The deform bones keep their names and stay the FK controls. Every IK chain has a 0..1 switch on the rig object
(IK_arm_l, IK_arm_r, IK_leg_l, IK_leg_r, 0 = FK). With all switches at 0 the rig behaves like the bare skeleton."""
import math

import bpy
from mathutils import Matrix, Vector

import posing

LIMBS = {"arm": ("upperarm", "lowerarm", "hand", "elbow"), "leg": ("thigh", "calf", "foot", "knee")}
FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def signed(u, v, n):
    a = u.angle(v); return -a if u.cross(v).dot(n) > 0 else a


def pole_angle(base, tip, pole):
    n = (tip.tail_local - base.head_local).cross(pole - base.head_local)
    axis = base.tail_local - base.head_local
    return signed(base.matrix_local.col[0].to_3d(), n.cross(axis), axis)


def drive(con, rig, prop):
    d = con.driver_add("influence").driver; d.type = 'AVERAGE'; v = d.variables.new(); v.name = "k"; v.type = 'SINGLE_PROP'
    v.targets[0].id = rig; v.targets[0].data_path = '["%s"]' % prop


def widget(name, kind, coll):
    pts, ed = [], []
    if kind == "circle":
        n = 32; pts = [(math.cos(2 * math.pi * i / n), 0, math.sin(2 * math.pi * i / n)) for i in range(n)]; ed = [(i, (i + 1) % n) for i in range(n)]
    elif kind == "box":
        pts = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]; ed = [(a, b) for a in range(8) for b in range(a + 1, 8) if bin(a ^ b).count("1") == 1]
    else:
        pts = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]; ed = [(a, b) for a in range(6) for b in range(a + 1, 6) if a // 2 != b // 2]
    me = bpy.data.meshes.new(name); me.from_pydata(pts, ed, []); o = bpy.data.objects.new(name, me); coll.objects.link(o); return o


def build(rig):
    arm = rig.data; rest = {b.name: b.matrix_local.copy() for b in arm.bones}
    poles = {}
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT'); eb = arm.edit_bones

    def new(name, mat, length, parent):
        b = eb.new(name); b.head = (0, 0, 0); b.tail = (0, length, 0); b.matrix = mat; b.length = length; b.use_deform = False
        b.parent = eb.get(parent) if parent else None; return b
    for s in "lr":
        for limb, (a, b, c, j) in LIMBS.items():
            new("IK_%s_%s" % (c, s), rest["%s_%s" % (c, s)], 0.12, "Root")
            A, B, C = (rest["%s_%s" % (q, s)].translation for q in (a, b, c)); ax = (C - A).normalized(); d = (B - A) - ax * (B - A).dot(ax); d.normalize()
            poles[(limb, s)] = B + d * 0.45
            new("IK_%s_%s" % (j, s), Matrix.Translation(poles[(limb, s)]), 0.06, "Root")
        for f in FINGERS:
            m = rest["%s_01_%s" % (f, s)].copy(); new("CTRL_%s_%s" % (f, s), m, 0.035, "hand_" + s)
        new("CTRL_fist_%s" % s, rest["middle_01_%s" % s].copy(), 0.07, "hand_" + s)
    bpy.ops.object.mode_set(mode='OBJECT')
    wc = bpy.data.collections.new("FM_Widgets"); bpy.context.scene.collection.children.link(wc); wc.hide_render = True
    W = {k: widget("WGT_" + k, k, wc) for k in ("circle", "box", "diamond")}
    for limb in LIMBS:
        for s in "lr":
            p = "IK_%s_%s" % (limb, s); rig[p] = 0.0; rig.id_properties_ui(p).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, description="0 = FK, 1 = IK")
    pb = rig.pose.bones
    for s in "lr":
        for limb, (a, b, c, j) in LIMBS.items():
            prop = "IK_%s_%s" % (limb, s)
            k = pb["%s_%s" % (b, s)].constraints.new('IK'); k.name = "IK"; k.target = rig; k.subtarget = "IK_%s_%s" % (c, s); k.pole_target = rig; k.pole_subtarget = "IK_%s_%s" % (j, s)
            k.chain_count = 2; k.use_stretch = False; k.pole_angle = pole_angle(arm.bones["%s_%s" % (a, s)], arm.bones["%s_%s" % (b, s)], poles[(limb, s)]); drive(k, rig, prop)
            k = pb["%s_%s" % (c, s)].constraints.new('COPY_ROTATION'); k.name = "IK rotation"; k.target = rig; k.subtarget = "IK_%s_%s" % (c, s); drive(k, rig, prop)
            q = pb["IK_%s_%s" % (c, s)]; q.custom_shape = W["box"]; q.custom_shape_scale_xyz = (0.45, 0.45, 0.45); q.use_custom_shape_bone_size = True
            q = pb["IK_%s_%s" % (j, s)]; q.custom_shape = W["diamond"]; q.custom_shape_scale_xyz = (0.5, 0.5, 0.5)
        for f in FINGERS:
            q = pb["CTRL_%s_%s" % (f, s)]; q.custom_shape = W["circle"]; q.custom_shape_scale_xyz = (0.45, 0.45, 0.45); q.rotation_mode = 'XYZ'; q.lock_location = (True,) * 3
            for n in (1, 2, 3):
                for ctl in ["CTRL_%s_%s" % (f, s)] + (["CTRL_fist_%s" % s] if f != "thumb" else []):
                    k = pb["%s_0%d_%s" % (f, n, s)].constraints.new('COPY_ROTATION'); k.name = ctl; k.target = rig; k.subtarget = ctl
                    k.use_x = True; k.use_y = False; k.use_z = n == 1 and "fist" not in ctl; k.mix_mode = 'ADD'; k.owner_space = 'LOCAL'; k.target_space = 'LOCAL'
        for n, e in posing.THUMB.items():                                 # the fist control closes the thumb last: 40 to 70 degrees
            k = pb["thumb_0%d_%s" % (n, s)].constraints.new('TRANSFORM'); k.name = "CTRL_fist_" + s; k.target = rig; k.subtarget = "CTRL_fist_" + s; k.owner_space = 'LOCAL'; k.target_space = 'LOCAL'
            k.map_from = 'ROTATION'; k.map_to = 'ROTATION'; k.mix_mode_rot = 'BEFORE'; k.map_to_x_from = k.map_to_y_from = k.map_to_z_from = 'X'; k.from_min_x_rot, k.from_max_x_rot = math.radians(40), math.radians(70)
            k.to_max_x_rot, k.to_max_y_rot, k.to_max_z_rot = posing.thumb_euler(e, s)
        q = pb["CTRL_fist_%s" % s]; q.custom_shape = W["circle"]; q.custom_shape_scale_xyz = (0.9, 0.9, 0.9); q.rotation_mode = 'XYZ'; q.lock_location = (True,) * 3
    # bone collections and colours
    for c in list(arm.collections):
        arm.collections.remove(c)
    C = {n: arm.collections.new(n) for n in ("FK and deform", "IK controls", "Finger controls")}
    for b in arm.bones:
        g = "IK controls" if b.name.startswith("IK_") else "Finger controls" if b.name.startswith("CTRL_") else "FK and deform"
        C[g].assign(b); b.color.palette = {"IK controls": 'THEME01', "Finger controls": 'THEME09'}.get(g, 'DEFAULT')
    for o in W.values():
        o.hide_render = True
    lc = bpy.context.view_layer.layer_collection.children.get("FM_Widgets")
    if lc:
        lc.exclude = True
    arm.display_type = 'STICK'; rig.show_in_front = True
