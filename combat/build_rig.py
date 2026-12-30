"""Fight Motion Combat - builds the production rig (run inside Blender).

  blender -b assets/fm_base.blend --python combat/build_rig.py -- --out assets/combat/rig_stage.blend

Input : the existing athlete (FM_Rig + body + kit) exactly as `fm build` made it. It is only read.
Output: the same meshes and materials on an extended skeleton:
  deform   the 53 original bones (names unchanged) + twist, breathing and cloth bones
  control  FK chain, IK hands / feet with poles, reverse foot (roll), per-limb IK/FK switch
  shapes   corrective, muscle and cloth-fold shape keys, driven by the joint angles
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rigdef as RD  # noqa: E402

SIDES = ("l", "r")


def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# =========================================================================== meshes
def get_co(me):
    a = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def get_weights(ob, names):
    idx = {n: i for i, n in enumerate(names)}
    lut = {g.index: idx.get(g.name) for g in ob.vertex_groups}
    W = np.zeros((len(ob.data.vertices), len(names)), dtype=np.float64)
    for v in ob.data.vertices:
        for g in v.groups:
            j = lut[g.group]
            if j is not None:
                W[v.index, j] = g.weight
    return W


def set_weights(ob, names, W, keep=("fm_hidden",)):
    """Rewrites the bone groups: at most 4 influences, normalised (what game engines read)."""
    kept = {}
    for k in keep:
        g = ob.vertex_groups.get(k)
        if g:
            kept[k] = [v.index for v in ob.data.vertices if any(e.group == g.index for e in v.groups)]
    ob.vertex_groups.clear()
    order = np.argsort(-W, axis=1)[:, 4:]
    np.put_along_axis(W, order, 0.0, axis=1)
    W[W < 0.004] = 0.0
    W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-9)
    for j, n in enumerate(names):
        nz = np.nonzero(W[:, j])[0]
        if len(nz):
            g = ob.vertex_groups.new(name=n)
            for i in nz:
                g.add((int(i),), float(W[i, j]), 'REPLACE')
    for k, ids in kept.items():
        ob.vertex_groups.new(name=k).add(ids, 1.0, 'REPLACE')
    return W


def freeze_generated(ob):
    """The kit artwork is projected through 'Generated' coordinates, which change when geometry is applied.
    Store them on the vertices and let the shader read the stored copy: the look stays identical."""
    me = ob.data
    co = get_co(me)
    lo, hi = co.min(0), co.max(0)
    gen = (co - lo) / np.maximum(hi - lo, 1e-9)
    at = me.attributes.new("fm_rest", 'FLOAT_VECTOR', 'POINT')
    at.data.foreach_set("vector", gen.astype(np.float32).ravel())
    t = me.materials[0].node_tree
    tc = next((n for n in t.nodes if n.type == 'TEX_COORD'), None)
    if tc:
        a = t.nodes.new("ShaderNodeAttribute"); a.attribute_name = "fm_rest"
        for l in list(t.links):
            if l.from_node == tc and l.from_socket.name == "Generated":
                t.links.new(a.outputs["Vector"], l.to_socket)


def apply_solidify(ob):
    others = [m for m in ob.modifiers if m.type != 'SOLIDIFY']
    if len(others) == len(ob.modifiers):
        return
    state = [(m, m.show_viewport) for m in others]
    for m in others:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    old, name = ob.data, ob.data.name
    ob.data = new
    bpy.data.meshes.remove(old)
    new.name = name
    for m in list(ob.modifiers):
        if m.type == 'SOLIDIFY':
            ob.modifiers.remove(m)
    for m, s in state:
        m.show_viewport = s


def np_image(name, arr):
    h, w = arr.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=False)
    out = np.ones((h, w, 4), dtype=np.float32)
    out[:, :, :3] = arr
    im.pixels.foreach_set(out.ravel())
    im.update(); im.pack()
    return im


def srgb(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)


def add_export_uv(ob, uvs_per_vertex=None, uvs_per_loop=None):
    me = ob.data
    layer = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    vi = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("vertex_index", vi)
    uv = uvs_per_vertex[vi] if uvs_per_loop is None else uvs_per_loop
    layer.uv.foreach_set("vector", uv.astype(np.float32).ravel())
    me.uv_layers.active = layer
    layer.active_render = True


def set_canvas(mat, image):
    """Registers the flat texture used by the FBX / GLB export and by the solid-view previews.
    It is not connected: the render material is untouched."""
    t = mat.node_tree
    n = t.nodes.new("ShaderNodeTexImage")
    n.name = n.label = "FM_ExportTexture"
    n.image = image
    n.location = (-900, -600)
    t.nodes.active = n
    mat["fm_export_texture"] = image.name


def make_textures(obs):
    for name, front, back in (("FM_Shirt", "apparel_front.png", "apparel_back.png"),
                              ("FM_Shorts", "shorts.png", "shorts_back.png")):
        ob = obs[name]; me = ob.data
        fi, bi = bpy.data.images[front], bpy.data.images[back]
        w, h = fi.size
        px = []
        for im in (fi, bi):
            a = np.empty(w * h * 4, dtype=np.float32); im.pixels.foreach_get(a)
            px.append(a.reshape(h, w, 4)[::2, ::2, :3])
        atlas = np_image("fm_tex_" + name[3:].lower(), np.concatenate(px, axis=1))
        gen = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.attributes["fm_rest"].data.foreach_get("vector", gen)
        gen = gen.reshape(-1, 3)
        uv = np.empty((len(me.loops), 2))
        for p in me.polygons:
            vs = list(p.vertices)
            is_back = gen[vs, 1].mean() > 0.5
            for li, v in zip(p.loop_indices, vs):
                x, _, z = gen[v]
                uv[li] = (0.5 + 0.5 * np.clip(1 - x, 0.002, 0.998), z) if is_back else (0.5 * np.clip(x, 0.002, 0.998), z)
        add_export_uv(ob, uvs_per_loop=uv)
        set_canvas(me.materials[0], atlas)
    u = np.linspace(0, 1, 256)
    for name in ("FM_Gloves", "FM_Strap", "FM_Instep", "FM_Shin"):
        ob = obs[name]; me = ob.data
        mix = next(n for n in me.materials[0].node_tree.nodes if n.type == 'MIX')
        cols = [np.array(s.default_value[:3]) for s in mix.inputs if s.type == 'RGBA'][:2]
        k = sm(0.62, 0.86, u)[:, None]
        ramp = srgb(cols[0] * (1 - k) + cols[1] * k)
        im = np_image("fm_tex_" + name[3:].lower(), np.repeat(ramp[None], 8, axis=0))
        c = np.empty(len(me.vertices) * 4, dtype=np.float32)
        me.attributes["fm_accent"].data.foreach_get("color", c)
        a = c.reshape(-1, 4)[:, 0]
        add_export_uv(ob, np.stack([0.002 + 0.996 * a, np.full_like(a, 0.5)], 1))
        set_canvas(me.materials[0], im)
    body = obs["FM_Body"]; me = body.data
    t = me.materials[0].node_tree
    ramp_n = next((n for n in t.nodes if n.type == 'VALTORGB'), None)
    base = np.array(next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED').inputs["Base Color"].default_value[:3])
    at = me.attributes.get("fm_relief")
    if ramp_n and at:
        mix = next(n for n in t.nodes if n.type == 'MIX')
        base = np.array([s for s in mix.inputs if s.type == 'RGBA'][0].default_value[:3])
        cols = np.array([ramp_n.color_ramp.evaluate(x)[:3] for x in u]) * base
        if at.data_type == 'FLOAT':
            a = np.empty(len(me.vertices), dtype=np.float32); at.data.foreach_get("value", a)
        else:
            c = np.empty(len(me.vertices) * 4, dtype=np.float32); at.data.foreach_get("color", c); a = c.reshape(-1, 4)[:, 0]
    else:
        cols, a = np.repeat(base[None], 256, 0), np.zeros(len(me.vertices))
    im = np_image("fm_tex_skin", np.repeat(srgb(cols)[None], 8, axis=0))
    add_export_uv(body, np.stack([0.002 + 0.996 * np.clip(a, 0, 1), np.full(len(a), 0.5)], 1))
    set_canvas(me.materials[0], im)
    for ob in obs.values():
        if ob.name.startswith("FM_Print_"):
            m = ob.data.materials[0]
            if "fm_export_texture" not in m:
                img = next(n for n in m.node_tree.nodes if n.type == 'TEX_IMAGE')
                m.node_tree.nodes.active = img
                m["fm_export_texture"] = img.image.name


# =========================================================================== skeleton
def aim(head, tail, x_axis):
    """Rest matrix of a bone from head to tail whose local X is as close as possible to x_axis."""
    y = (tail - head).normalized()
    x = (x_axis - y * x_axis.dot(y)).normalized()
    z = x.cross(y)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = head
    return m


def build_skeleton(arm):
    rest = {b.name: (b.matrix_local.copy(), b.length, b.parent.name if b.parent else None) for b in arm.data.bones}
    H = {n: r[0].translation.copy() for n, r in rest.items()}
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones

    def new(name, m, length, parent, deform=False):
        b = eb.new(name)
        b.head, b.tail = (0, 0, 0), (0, length, 0)
        b.matrix = m
        b.length = length
        b.parent = eb[parent] if parent else None
        b.use_connect = False
        b.use_deform = deform
        return b

    def at(name, pos):
        m = rest[name][0].copy(); m.translation = pos
        return m

    for b in eb:
        b.use_connect = False
        b.use_deform = b.name != "Root"
    # ---- extra deform bones
    for s in SIDES:
        sg = 1 if s == "l" else -1
        for main, child, tw in RD.TWIST_SEGMENTS:
            a, c = H[main + "_" + s], H[child + "_" + s]
            for bone, t in tw:
                new("%s_%s" % (bone, s), at(main + "_" + s, a.lerp(c, t)), (c - a).length * 0.22, main + "_" + s, True)
        hip, kn = H["thigh_" + s], H["calf_" + s]
        for tag, d in RD.CLOTH_DIRS.items():
            d = Vector((d[0] * sg, d[1], 0.0))
            top = hip.lerp(kn, 0.10) + d * 0.095
            bot = hip.lerp(kn, 0.46) + d * 0.105
            new("cloth_%s_%s" % (tag, s), aim(top, bot, d.cross(Vector((0, 0, 1)))), (bot - top).length, "thigh_" + s, True)
    rib = Vector((0.0, H["spine_03"].y - 0.07, 1.30))
    new("breath", aim(rib, rib + Vector((0, -0.08, 0.02)), Vector((1, 0, 0))), 0.08, "spine_03", True)

    # ---- controls
    def fk(name, parent):
        new("FK_" + name, rest[name][0], rest[name][1], parent)
    new("CTRL_pelvis", rest["pelvis"][0], 0.16, "Root")
    parent = "CTRL_pelvis"
    for n in ("spine_01", "spine_02", "spine_03", "neck_01", "head"):
        fk(n, parent); parent = "FK_" + n
    X = Vector((1, 0, 0))
    for s in SIDES:
        fk("clavicle_" + s, "FK_spine_03")
        fk("upperarm_" + s, "FK_clavicle_" + s)
        fk("lowerarm_" + s, "FK_upperarm_" + s)
        fk("hand_" + s, "FK_lowerarm_" + s)
        fk("thigh_" + s, "CTRL_pelvis")
        fk("calf_" + s, "FK_thigh_" + s)
        fk("foot_" + s, "FK_calf_" + s)
        fk("ball_" + s, "FK_foot_" + s)
        new("MCH_noroll_arm_" + s, rest["upperarm_" + s][0], 0.1, "FK_clavicle_" + s)
        new("MCH_noroll_leg_" + s, rest["thigh_" + s][0], 0.1, "CTRL_pelvis")
        # IK chains (the IK bones point exactly at the next joint, the copies carry the deform orientation)
        for up, lo, end, par, limb in (("upperarm_", "lowerarm_", "hand_", "FK_clavicle_" + s, "arm"),
                                       ("thigh_", "calf_", "foot_", "CTRL_pelvis", "leg")):
            a, b, c = H[up + s], H[lo + s], H[end + s]
            hinge = (b - a).cross(c - b)
            hinge = hinge.normalized() if hinge.length > 1e-4 else X.copy()
            new("MCH_ik1_%s_%s" % (limb, s), aim(a, b, hinge), (b - a).length, par)
            new("MCH_ik2_%s_%s" % (limb, s), aim(b, c, hinge), (c - b).length, "MCH_ik1_%s_%s" % (limb, s))
            new("MCH_ikd1_%s_%s" % (limb, s), rest[up + s][0], 0.06, "MCH_ik1_%s_%s" % (limb, s))
            new("MCH_ikd2_%s_%s" % (limb, s), rest[lo + s][0], 0.06, "MCH_ik2_%s_%s" % (limb, s))
            pole = b + RD.pole_offset(a, b, c)
            new("CTRL_pole_%s_%s" % (limb, s), Matrix.Translation(pole), 0.05, "Root")
        new("CTRL_ik_hand_" + s, rest["hand_" + s][0], 0.12, "Root")
        # reverse foot: control on the floor -> heel -> toe tip -> ball -> ankle target
        ank, ball = H["foot_" + s], H["ball_" + s]
        fwd = Vector((ball.x - ank.x, ball.y - ank.y, 0)).normalized()

        def floor_bone(name, p, par, ln=0.05):
            new(name, aim(p, p + Vector((0, -1, 0)), Vector((-1, 0, 0))), ln, par)
        floor_bone("CTRL_ik_foot_" + s, Vector((ball.x, ball.y, 0.0)), "Root", 0.16)
        floor_bone("MCH_heel_" + s, Vector((ank.x, ank.y + 0.055, 0.0)), "CTRL_ik_foot_" + s)
        floor_bone("MCH_tip_" + s, Vector((ball.x, ball.y - 0.075, 0.0)), "MCH_heel_" + s)
        floor_bone("MCH_roll_" + s, ball.copy(), "MCH_tip_" + s)
        new("MCH_ik_foot_" + s, rest["foot_" + s][0], 0.06, "MCH_roll_" + s)
        floor_bone("MCH_toe_" + s, ball.copy(), "MCH_tip_" + s, 0.03)
        new("MCH_ik_ball_" + s, rest["ball_" + s][0], 0.04, "MCH_toe_" + s)
        new("MCH_ikt_" + s, Matrix.Translation(ank), 0.03, "MCH_ik_foot_" + s)
    bpy.ops.object.mode_set(mode='OBJECT')
    return H


def add_controls(arm):
    pb = arm.pose.bones
    for b in pb:
        b.rotation_mode = 'QUATERNION'

    def con(bone, kind, target, **kw):
        c = pb[bone].constraints.new(kind)
        c.target = arm
        c.subtarget = target
        for k, v in kw.items():
            setattr(c, k, v)
        return c

    def prop(bone, name, default, lo, hi, text):
        b = pb[bone]
        b[name] = default
        b.id_properties_ui(name).update(min=lo, max=hi, soft_min=lo, soft_max=hi, default=default, description=text)

    def drive(owner, path, idx, expr, vars_):
        f = owner.driver_add(path, idx) if idx is not None else owner.driver_add(path)
        f.driver.type = 'SCRIPTED'
        for vn, bone, pn in vars_:
            v = f.driver.variables.new(); v.name = vn; v.type = 'SINGLE_PROP'
            v.targets[0].id = arm
            v.targets[0].data_path = 'pose.bones["%s"]["%s"]' % (bone, pn)
        f.driver.expression = expr

    con("pelvis", 'COPY_TRANSFORMS', "CTRL_pelvis")
    for n in ("spine_01", "spine_02", "spine_03", "neck_01", "head"):
        con(n, 'COPY_TRANSFORMS', "FK_" + n)
    for s in SIDES:
        con("clavicle_" + s, 'COPY_TRANSFORMS', "FK_clavicle_" + s)
        for limb, ctrl, target, bones, ikb, dflt in (
                ("arm", "CTRL_ik_hand_" + s, "CTRL_ik_hand_" + s, ("upperarm_", "lowerarm_", "hand_"),
                 ("MCH_ikd1_arm_", "MCH_ikd2_arm_", "CTRL_ik_hand_"), 0.0),
                ("leg", "CTRL_ik_foot_" + s, "MCH_ikt_" + s, ("thigh_", "calf_", "foot_", "ball_"),
                 ("MCH_ikd1_leg_", "MCH_ikd2_leg_", "MCH_ik_foot_", "MCH_ik_ball_"), 1.0)):
            prop(ctrl, "ik_fk", dflt, 0.0, 1.0, "0 = FK, 1 = IK")
            c = con("MCH_ik2_%s_%s" % (limb, s), 'IK', target, chain_count=2, use_stretch=False, iterations=500)
            c.pole_target = arm; c.pole_subtarget = "CTRL_pole_%s_%s" % (limb, s)
            c.pole_angle = RD.pole_angle(arm.data.bones, limb, s)
            for k in (1, 2):
                pb["MCH_ik%d_%s_%s" % (k, limb, s)].ik_stretch = 0.0
            for b, k in zip(bones, ikb):
                con(b + s, 'COPY_TRANSFORMS', "FK_" + b + s)
                c = con(b + s, 'COPY_TRANSFORMS', k + s); c.name = "IK"
                if k.startswith("CTRL_ik_hand") or k.startswith("MCH_ik_foot"):
                    # orientation only: the limb keeps its length when the control is pulled out of reach
                    pb[b + s].constraints.remove(c)
                    c = con(b + s, 'COPY_ROTATION', k + s); c.name = "IK"
                elif k.startswith("MCH_ik_ball"):
                    pb[b + s].constraints.remove(c)
                    c = con(b + s, 'COPY_ROTATION', k + s); c.name = "IK"
                drive(c, "influence", None, "k", [("k", ctrl, "ik_fk")])
        foot = "CTRL_ik_foot_" + s
        prop(foot, "roll", 0.0, -40.0, 90.0, "Foot roll in degrees: + lifts the heel over the ball, - rocks back on the heel")
        prop(foot, "toe", 0.0, -60.0, 60.0, "Toe bend in degrees: + pulls the toes back (front kick with the ball of the foot)")
        for b in ("MCH_roll_", "MCH_heel_", "MCH_toe_"):
            pb[b + s].rotation_mode = 'XYZ'
        drive(pb["MCH_roll_" + s], "rotation_euler", 0, "%s * max(k, 0) * 0.017453293" % RD.ROLL_SIGN, [("k", foot, "roll")])
        drive(pb["MCH_heel_" + s], "rotation_euler", 0, "%s * min(k, 0) * 0.017453293" % RD.ROLL_SIGN, [("k", foot, "roll")])
        drive(pb["MCH_toe_" + s], "rotation_euler", 0, "k * 0.017453293", [("k", foot, "toe")])
        # twist: the proximal end of the upper arm / thigh does not twist, the forearm / lower leg follows the hand / foot
        con("MCH_noroll_arm_" + s, 'DAMPED_TRACK', "lowerarm_" + s, track_axis='TRACK_Y')
        con("MCH_noroll_leg_" + s, 'DAMPED_TRACK', "calf_" + s, track_axis='TRACK_Y')
        con("upperarm_twist_01_" + s, 'COPY_ROTATION', "MCH_noroll_arm_" + s, influence=0.72)
        con("thigh_twist_01_" + s, 'COPY_ROTATION', "MCH_noroll_leg_" + s, influence=0.72)
        for b, src, infl in (("lowerarm_twist_01_", "hand_", 0.38), ("lowerarm_twist_02_", "hand_", 0.8),
                             ("calf_twist_01_", "foot_", 0.45)):
            con(b + s, 'COPY_ROTATION', src + s, use_x=False, use_z=False, use_y=True, euler_order='YXZ',
                owner_space='LOCAL', target_space='LOCAL', influence=infl)


def widgets_and_collections(arm):
    coll = bpy.data.collections.new("FM_Widgets")
    bpy.context.scene.collection.children.link(coll)

    def wgt(name, verts, edges):
        me = bpy.data.meshes.new(name); me.from_pydata(verts, edges, [])
        ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
        ob.hide_render = True
        return ob
    n = 32
    ring = [(math.cos(2 * math.pi * i / n), 0.0, math.sin(2 * math.pi * i / n)) for i in range(n)]
    circ = wgt("WGT_ring", ring, [(i, (i + 1) % n) for i in range(n)])
    cv = [(x, y, z) for x in (-1, 1) for y in (0, 1) for z in (-1, 1)]
    box = wgt("WGT_box", cv, [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)])
    foot = wgt("WGT_foot", [(-.4, -.95, 0), (.4, -.95, 0), (.5, .3, 0), (.3, .75, 0), (-.3, .75, 0), (-.5, .3, 0)],
               [(i, (i + 1) % 6) for i in range(6)])
    dia = wgt("WGT_pole", [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)],
              [(0, 2), (2, 1), (1, 3), (3, 0), (0, 4), (4, 1), (1, 5), (5, 0)])
    root = wgt("WGT_root", [(x * 1.0, y, 0) for x, y, _ in [(r[0], r[2], 0) for r in ring]], [(i, (i + 1) % n) for i in range(n)])
    pb = arm.pose.bones

    def shape(b, ob, size, scale_len=False):
        pb[b].custom_shape = ob
        pb[b].use_custom_shape_bone_size = False
        pb[b].custom_shape_scale_xyz = (size, size, size) if not isinstance(size, tuple) else size
    shape("Root", root, 0.45); shape("CTRL_pelvis", circ, 0.26)
    for b, r in (("spine_01", .2), ("spine_02", .2), ("spine_03", .24), ("neck_01", .1), ("head", .15)):
        shape("FK_" + b, circ, r)
    for s in SIDES:
        for b, r in (("clavicle_", .08), ("upperarm_", .11), ("lowerarm_", .085), ("hand_", .07), ("thigh_", .14), ("calf_", .1),
                     ("foot_", .07), ("ball_", .05)):
            shape("FK_" + b + s, circ, r)
        shape("CTRL_ik_hand_" + s, box, (0.055, 0.11, 0.055)); shape("CTRL_ik_foot_" + s, foot, 0.15)
        shape("CTRL_pole_arm_" + s, dia, 0.03); shape("CTRL_pole_leg_" + s, dia, 0.035)
    layer = bpy.context.view_layer.layer_collection.children.get("FM_Widgets")
    if layer:
        layer.exclude = True
    bc = arm.data.collections
    for c in list(bc):
        bc.remove(c)
    groups = {"Main controls": [], "FK": [], "IK": [], "Fingers": [], "Cloth + breath": [], "Deform": [], "Mechanism": []}
    pal = {"Main controls": 'THEME09', "FK": 'THEME04', "IK": 'THEME01', "Fingers": 'THEME03', "Cloth + breath": 'THEME07'}
    for b in arm.data.bones:
        n_ = b.name
        if n_.startswith("MCH_"):
            k = "Mechanism"
        elif n_ in ("Root", "CTRL_pelvis"):
            k = "Main controls"
        elif n_.startswith("CTRL_"):
            k = "IK"
        elif n_.startswith("FK_"):
            k = "FK"
        elif n_.startswith(RD.FINGER_PREFIX):
            k = "Fingers"
        elif n_ == "breath" or n_.startswith("cloth_"):
            k = "Cloth + breath"
        else:
            k = "Deform"
        groups[k].append(b)
    for k, bs in groups.items():
        c = bc.new(k)
        for b in bs:
            c.assign(b)
            if k in pal:
                b.color.palette = pal[k]
        c.is_visible = k not in ("Deform", "Mechanism")


# =========================================================================== skinning
def split_weights(ob, W, names, H, co):
    ix = {n: i for i, n in enumerate(names)}
    for s in SIDES:
        sg = 1 if s == "l" else -1

        def t_of(a, b):
            a, b = np.array(H[a + s]), np.array(H[b + s])
            d = b - a
            return (co - a) @ d / (d @ d)
        for main, tw, child in (("upperarm_", "upperarm_twist_01_", "lowerarm_"), ("thigh_", "thigh_twist_01_", "calf_")):
            w = W[:, ix[main + s]].copy()
            k = 1.0 - sm(0.12, 0.72, t_of(main, child))
            W[:, ix[tw + s]] = w * k
            W[:, ix[main + s]] = w * (1 - k)
        w = W[:, ix["lowerarm_" + s]].copy()
        t = t_of("lowerarm_", "hand_")
        a, b = sm(0.12, 0.5, t), sm(0.5, 0.92, t)
        W[:, ix["lowerarm_" + s]] = w * (1 - a)
        W[:, ix["lowerarm_twist_01_" + s]] = w * a * (1 - b)
        W[:, ix["lowerarm_twist_02_" + s]] = w * a * b
        t = t_of("calf_", "foot_")
        if ob.name in ("FM_Shin", "FM_Print_Shin_" + s) or ob.name == "FM_Strap":
            # hard pads and their straps are rigid on the lower leg: they do not bend with the knee
            sel = (co[:, 0] * sg > 0) & (t < 0.9) & (co[:, 2] > 0.12)
            W[sel] = 0.0
            W[sel, ix["calf_" + s]] = 1.0
        else:
            w = W[:, ix["calf_" + s]].copy()
            k = sm(0.45, 0.95, t)
            W[:, ix["calf_twist_01_" + s]] = w * k
            W[:, ix["calf_" + s]] = w * (1 - k)
        if ob.name in ("FM_Shorts", "FM_Print_ShortsLeg", "FM_Print_ShortsSide_" + s):
            hip, kn = np.array(H["thigh_" + s]), np.array(H["calf_" + s])
            tt = t_of("thigh_", "calf_")
            axis = hip + np.outer(tt, kn - hip)
            d = co - axis; d[:, 2] = 0
            d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
            leg = W[:, ix["thigh_" + s]] + W[:, ix["thigh_twist_01_" + s]]
            total = 0.75 * sm(0.14, 0.40, tt) * leg * (co[:, 0] * sg > 0)
            pw = {tag: np.maximum(0.0, d[:, 0] * v[0] * sg + d[:, 1] * v[1]) ** 2 for tag, v in RD.CLOTH_DIRS.items()}
            norm = sum(pw.values()) + 0.35
            for tag in RD.CLOTH_DIRS:
                x = total * pw[tag] / norm
                W[:, ix["cloth_%s_%s" % (tag, s)]] = x
                for g in ("thigh_", "thigh_twist_01_"):
                    W[:, ix[g + s]] -= x * W[:, ix[g + s]] / np.maximum(leg, 1e-6)
    # rib cage: a share of the front of the chest follows the breathing bone
    front = sm(0.03, -0.09, co[:, 1]) * sm(1.12, 1.24, co[:, 2]) * sm(1.44, 1.34, co[:, 2])
    k = 0.75 * front
    for n in ("spine_02", "spine_03"):
        x = W[:, ix[n]] * k
        W[:, ix["breath"]] += x
        W[:, ix[n]] -= x
    return np.maximum(W, 0.0)


# =========================================================================== shape keys
class Skin:
    """Numpy copy of a skinned mesh: linear blend skinning, its inverse, and surface relaxation."""

    def __init__(self, ob, W, arm, names):
        self.ob, self.W, self.names = ob, W, names
        self.co = get_co(ob.data)
        e = np.empty(len(ob.data.edges) * 2, dtype=np.int64)
        ob.data.edges.foreach_get("vertices", e)
        self.e = e.reshape(-1, 2)
        n = len(self.co)
        self.deg = np.maximum(np.bincount(self.e.ravel(), minlength=n), 1)[:, None]
        self.rest = [np.array(arm.data.bones[b].matrix_local) for b in names]
        tri = []
        ob.data.calc_loop_triangles()
        t = np.empty(len(ob.data.loop_triangles) * 3, dtype=np.int32)
        ob.data.loop_triangles.foreach_get("vertices", t)
        self.tri = t.reshape(-1, 3)
        # twin vertices of thickened cloth share edges only at the rim, so relaxation keeps the two walls apart

    def nb_mean(self, x):
        out = np.empty_like(x); n = len(x); a, b = self.e[:, 0], self.e[:, 1]
        for k in range(x.shape[1]):
            out[:, k] = np.bincount(a, x[b, k], n) + np.bincount(b, x[a, k], n)
        return out / self.deg

    def smooth(self, x, it, f=0.5):
        for _ in range(it):
            x = x + (self.nb_mean(x) - x) * f
        return x

    def normals(self, co):
        t = self.tri
        fn = np.cross(co[t[:, 1]] - co[t[:, 0]], co[t[:, 2]] - co[t[:, 0]])
        out = np.zeros_like(co)
        for k in range(3):
            for j in range(3):
                out[:, k] += np.bincount(t[:, j], fn[:, k], len(co))
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)

    def mats(self, arm):
        M = np.stack([np.array(arm.pose.bones[b].matrix) @ np.linalg.inv(r) for b, r in zip(self.names, self.rest)])
        return np.einsum('vb,bij->vij', self.W, M)

    def frames(self, co):
        """Per-vertex tangent frame (normal + a stable tangent from the first edges)."""
        nrm = self.normals(co)
        if not hasattr(self, "ref"):
            self.ref = np.zeros(len(co), dtype=np.int64)
            self.ref[self.e[:, 0]] = self.e[:, 1]
            self.ref[self.e[:, 1]] = self.e[:, 0]
        t = co[self.ref] - co
        t -= nrm * (t * nrm).sum(1, keepdims=True)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
        return np.stack([t, np.cross(nrm, t), nrm], axis=2)

    def corrective(self, arm, mask, iters):
        """Rest-space delta that turns the skinned shape of the current pose into a relaxed, detail-preserving one."""
        T = self.mats(arm)
        R, t = T[:, :3, :3], T[:, :3, 3]
        posed = np.einsum('vij,vj->vi', R, self.co) + t
        sr = self.smooth(self.co, iters)
        Fr = self.frames(sr)
        local = np.einsum('vji,vj->vi', Fr, self.co - sr)
        sp = self.smooth(posed, iters)
        target = sp + np.einsum('vij,vj->vi', self.frames(sp), local)
        d = np.linalg.solve(R + np.eye(3) * 1e-6, (target - posed)[:, :, None])[:, :, 0]
        ln = np.linalg.norm(d, axis=1, keepdims=True)
        d *= np.minimum(1.0, 0.045 / np.maximum(ln, 1e-9))
        return self.smooth(d * mask[:, None], 2)


def add_key(ob, name, delta, thr=2e-5):
    if np.abs(delta).max() < 2e-4:
        return None
    if not ob.data.shape_keys:
        ob.shape_key_add(name="Basis", from_mix=False)
    delta = np.where(np.linalg.norm(delta, axis=1, keepdims=True) < thr, 0.0, delta)
    k = ob.shape_key_add(name=name, from_mix=False)
    k.data.foreach_set("co", (get_co(ob.data) + delta).astype(np.float32).ravel())
    k.value = 0.0
    return k


def drive_key(key_id, kname, arm, reader, ramp):
    RD.add_reader_driver(key_id.key_blocks[kname], arm, reader, ramp)


def build_shapes(obs, skins, arm, H):
    from mathutils import Quaternion
    pb = arm.pose.bones
    names = skins["FM_Body"].names
    RD.init_readers(arm)

    def reset():
        for b in pb:
            b.rotation_quaternion = (1, 0, 0, 0); b.location = (0, 0, 0)
        for s in SIDES:
            pb["CTRL_ik_foot_" + s]["ik_fk"] = 0.0

    def rotate(bone, axis_world, deg):
        """Rotate an FK control about an armature-space axis."""
        R0 = arm.data.bones[bone].matrix_local.to_3x3()
        q = (R0.transposed() @ Matrix.Rotation(math.radians(deg), 3, axis_world) @ R0).to_quaternion()
        pb[bone].rotation_quaternion = q @ pb[bone].rotation_quaternion
    prints = {o: ob for o, ob in obs.items() if o.startswith("FM_Print_")}

    host = {}
    for o, ob in prints.items():      # prints ride on their garment: same deltas as the cloth below them
        g = ("FM_Shin" if "Shin" in o else "FM_Gloves" if "Glove" in o else "FM_Shirt" if "Sleeve" in o else "FM_Shorts")
        co, gc = get_co(ob.data), skins[g].co
        host[o] = (g, np.array([np.argmin(((gc - p) ** 2).sum(1)) for p in co]))
    count = 0

    def add_everywhere(kname, fn, reader, ramp, meshes):
        nonlocal count
        got = {}
        for m in meshes:
            d = fn(m, skins[m])
            if d is None:
                continue
            got[m] = d
            if add_key(obs[m], kname, d):
                drive_key(obs[m].data.shape_keys, kname, arm, reader, ramp); count += 1
        for o, (g, idx) in host.items():
            if g in got and np.abs(got[g][idx]).max() > 2e-4:
                if add_key(obs[o], kname, got[g][idx]):
                    drive_key(obs[o].data.shape_keys, kname, arm, reader, ramp); count += 1

    def near(sk, bones):
        ix = [names.index(b) for b in bones]
        return np.clip(sk.W[:, ix].sum(1) * 1.15, 0, 1)

    def limb_t(sk, a, b):
        a, b = np.array(H[a]), np.array(H[b]); d = b - a
        return (sk.co - a) @ d / (d @ d)
    soft = ["FM_Body", "FM_Shirt", "FM_Shorts", "FM_Gloves", "FM_Strap", "FM_Instep"]
    X, Y = Vector((1, 0, 0)), Vector((0, 1, 0))
    for s in SIDES:
        sg = 1 if s == "l" else -1
        ua, fa = H["lowerarm_" + s] - H["upperarm_" + s], H["hand_" + s] - H["lowerarm_" + s]
        el_axis = ua.cross(fa).normalized()
        th, sh = H["calf_" + s] - H["thigh_" + s], H["foot_" + s] - H["calf_" + s]
        kn_axis = th.cross(sh).normalized()
        if kn_axis.x < 0:
            kn_axis = -kn_axis
        # ---- correctives: (name, pose, joint reader, ramp in degrees of the reader, bones around the joint, iterations)
        jobs = [
            ("corr_elbow_%s" % s, [("FK_lowerarm_" + s, el_axis, 80)], "elbow", ("lowerarm_", "upperarm_", "lowerarm_twist_01_"), 10),
            ("corr_knee_%s" % s, [("FK_calf_" + s, kn_axis, 110)], "knee", ("calf_", "thigh_"), 12),
            ("corr_hip_%s" % s, [("FK_thigh_" + s, X, -95)], "hip",
             ("thigh_", "thigh_twist_01_", "pelvis", "spine_01", "cloth_f_", "cloth_o_", "cloth_b_"), 14),
            ("corr_shoulder_up_%s" % s, [("FK_clavicle_" + s, Y, -sg * 14), ("FK_upperarm_" + s, Y, -sg * 60)], "shoulder_up",
             ("upperarm_", "upperarm_twist_01_", "clavicle_", "spine_03"), 14),
            ("corr_shoulder_fwd_%s" % s, [("FK_clavicle_" + s, Vector((0, 0, 1)), -sg * 14),
                                          ("FK_upperarm_" + s, Vector((0, 0, 1)), -sg * 80)], "shoulder_across",
             ("upperarm_", "upperarm_twist_01_", "clavicle_", "spine_03", "breath"), 14),
        ]
        for kname, pose, reader, bones, iters in jobs:
            reset()
            angle0 = RD.read_angle(arm, reader, s)
            for b, ax, deg in pose:
                rotate(b, ax, deg)
            bpy.context.view_layer.update()
            angle1 = RD.read_angle(arm, reader, s)
            bl = [b if b in names else b + s for b in bones]
            lo = angle0 + (angle1 - angle0) * 0.12
            print("FM_CORR %s reader %.0f -> %.0f" % (kname, angle0, angle1))

            def fn(m, sk):
                mask = near(sk, bl) * (sk.co[:, 0] * sg > -0.03)
                mask = np.clip(sk.smooth(mask[:, None], 6)[:, 0], 0, 1)
                return sk.corrective(arm, mask, iters) if mask.max() > 0.2 else None
            add_everywhere(kname, fn, (reader, s), (lo, angle1), soft)
        reset(); bpy.context.view_layer.update()

        # ---- muscles: bellies swell as they shorten (amplitudes in mm, kept subtle)
        def belly(a, b, side_vec, t0, wt, spread, amp, bones):
            va, vb = np.array(H[a]), np.array(H[b])
            ax = (vb - va) / np.linalg.norm(vb - va)
            sv = np.array(side_vec, dtype=float); sv -= ax * (sv @ ax); sv /= np.linalg.norm(sv)

            def fn(m, sk):
                t = limb_t(sk, a, b)
                r = sk.co - (va + np.outer(t, vb - va))
                r /= np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-9)
                c = np.degrees(np.arccos(np.clip(r @ sv, -1, 1)))
                k = np.exp(-((t - t0) / wt) ** 2) * np.exp(-(c / spread) ** 2) * near(sk, bones)
                return r * (k * amp * 0.001)[:, None] if k.max() > 0.05 else None
            return fn
        front_arm = np.array(fa)                       # the biceps faces the side the forearm folds to
        arm_b, fore_b = ["upperarm_" + s, "upperarm_twist_01_" + s], ["lowerarm_" + s, "lowerarm_twist_01_" + s]
        leg_b, calf_b = ["thigh_" + s, "thigh_twist_01_" + s], ["calf_" + s, "calf_twist_01_" + s]
        kit = ["FM_Body", "FM_Shirt"]
        add_everywhere("musc_biceps_" + s, belly("upperarm_" + s, "lowerarm_" + s, front_arm, 0.60, 0.20, 48, 7.0, arm_b),
                       ("elbow", s), (95, 35), kit)
        add_everywhere("musc_triceps_" + s, belly("upperarm_" + s, "lowerarm_" + s, -front_arm, 0.50, 0.22, 48, 5.0, arm_b),
                       ("elbow", s), (120, 172), kit)
        add_everywhere("musc_forearm_" + s, belly("lowerarm_" + s, "hand_" + s, front_arm * 0 + np.array(el_axis), 0.24, 0.20, 80, 3.5, fore_b),
                       ("elbow", s), (110, 40), ["FM_Body"])
        add_everywhere("musc_quad_" + s, belly("thigh_" + s, "calf_" + s, (0.25 * sg, -1, 0), 0.62, 0.22, 55, 6.0, leg_b),
                       ("knee", s), (135, 172), ["FM_Body", "FM_Shorts"])
        add_everywhere("musc_ham_" + s, belly("thigh_" + s, "calf_" + s, (0, 1, 0), 0.55, 0.22, 50, 7.0, leg_b),
                       ("knee", s), (150, 75), ["FM_Body", "FM_Shorts"])
        add_everywhere("musc_calf_" + s, belly("calf_" + s, "foot_" + s, (0, 1, 0), 0.24, 0.16, 60, 6.0, calf_b),
                       ("ankle", s), (120, 150), ["FM_Body"])

        # ---- cloth folds: compression creases on the inside of a bend, tension lines across a stretch
        def folds(center, axis_vec, fold_dir, radius, wave, amp, only_front=None, seed=0.0):
            c0, fd = np.array(center), np.array(fold_dir, dtype=float)
            fd /= np.linalg.norm(fd)

            def fn(m, sk):
                r = sk.co - c0
                nrm = sk.smooth(sk.normals(sk.co), 4)
                g = np.exp(-(np.linalg.norm(r * np.array(axis_vec), axis=1) / radius) ** 2)
                if only_front is not None:
                    g = g * sm(-0.1, 0.5, nrm @ np.array(only_front, dtype=float))
                x = r @ fd
                side = np.cross(fd, [0, 1, 0]); y = r @ side
                ph = 2 * np.pi * (x + 0.018 * np.sin(y * 21 + seed)) / wave + seed
                h = np.sign(np.sin(ph)) * np.abs(np.sin(ph)) ** 0.8 * (0.75 + 0.25 * np.sin(y * 34 + 2 * seed))
                rim = sk.smooth((np.abs(h) * 0 + 1.0)[:, None], 1)[:, 0]
                return nrm * (g * h * rim * amp * 0.001)[:, None] if g.max() > 0.1 else None
            return fn
        hip = H["thigh_" + s]
        add_everywhere("fold_hip_" + s, folds((hip.x, hip.y - 0.09, hip.z - 0.04), (1, 0.6, 1.2), (0.45 * sg, 0, 1), 0.12, 0.042, 3.2,
                                              (0, -1, 0), 0.7), ("hip", s), (150, 85), ["FM_Shorts"])
        add_everywhere("fold_seat_" + s, folds((hip.x, hip.y + 0.08, hip.z - 0.07), (1, 0.6, 1.0), (0.8 * sg, 0, 0.6), 0.12, 0.05, 2.2,
                                               (0, 1, 0), 1.9), ("hip", s), (140, 80), ["FM_Shorts"])
        shp = H["upperarm_" + s]
        add_everywhere("fold_armpit_" + s, folds((shp.x - 0.035 * sg, -0.05, shp.z - 0.10), (1, 0.7, 0.9), (0.8 * sg, 0, 0.6), 0.10, 0.034, 1.8,
                                                 (0, -1, 0), 0.3), ("shoulder_across", s), (120, 70), ["FM_Shirt"])
        add_everywhere("fold_waist_" + s, folds((0.12 * sg, 0.0, 1.13), (1, 0.4, 1.0), (0.35 * sg, 0, 1), 0.11, 0.036, 2.2, None, 1.1),
                       ("side_bend", s), (RD.SIDE_REST - 4, RD.SIDE_REST - 24), ["FM_Shirt"])
    add_everywhere("fold_belly", folds((0, -0.12, 1.11), (0.6, 0.5, 1), (0, 0, 1), 0.10, 0.036, 2.4, (0, -1, 0), 0.2),
                   ("trunk", "l"), (RD.TRUNK_REST - 8, RD.TRUNK_REST - 38), ["FM_Shirt"])
    reset()
    for s in SIDES:
        pb["CTRL_ik_foot_" + s]["ik_fk"] = 1.0
    bpy.context.view_layer.update()
    print("FM_SHAPES %d shape keys on %d meshes" % (count, sum(1 for o in obs.values() if o.data.shape_keys)))


# =========================================================================== stage
def studio():
    for coll in [c for c in bpy.data.collections if c.name.startswith("FM_Arena")]:
        for o in list(coll.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(coll)
    st = bpy.data.collections.new("FM_Studio")
    bpy.context.scene.collection.children.link(st)
    m = bpy.data.materials.new("FM_StudioFloor"); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.05, 0.05, 0.055, 1); b.inputs["Roughness"].default_value = 0.6
    m.diffuse_color = (0.05, 0.05, 0.055, 1)
    me = bpy.data.meshes.new("FM_StudioFloor")
    me.from_pydata([(-12, -12, 0), (12, -12, 0), (12, 12, 0), (-12, 12, 0)], [], [(0, 1, 2, 3)]); me.materials.append(m)
    st.objects.link(bpy.data.objects.new("FM_StudioFloor", me))
    for name, loc, energy, col, size in (("Key", (-2.6, -3.6, 3.6), 420, (1, .97, .94), 2.4), ("Fill", (3.2, -3.0, 1.8), 130, (.9, .94, 1), 3.0),
                                         ("RimL", (-2.6, 2.8, 2.8), 260, (1, .25, .25), 1.4), ("RimR", (2.8, 2.8, 2.6), 300, (1, 1, 1), 1.4)):
        li = bpy.data.lights.new("FM_Studio" + name, 'AREA'); li.energy, li.color, li.size = energy, col, size
        o = bpy.data.objects.new(li.name, li); st.objects.link(o)
        o.location = loc; o.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cam = bpy.context.scene.camera
    cam.data.lens = 50; cam.location = (-2.4, -4.2, 1.45)
    cam.rotation_euler = (Vector((0, 0, 0.98)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.shift_x = cam.data.shift_y = 0


def tuck_skin(obs):
    """Skin covered by the open legs of the shorts goes 9 mm deeper (invisible at rest), so it cannot
    come through the hem in a deep stance. Everything below the hem is untouched."""
    body = obs["FM_Body"].data
    co, sh = get_co(body), get_co(obs["FM_Shorts"].data)
    hem = sh[:, 2].min()
    nrm = np.empty(len(co) * 3); body.vertices.foreach_get("normal", nrm); nrm = nrm.reshape(-1, 3)
    k = sm(hem + 0.004, hem + 0.030, co[:, 2]) * (co[:, 2] < sh[:, 2].max()) * (np.abs(co[:, 0]) < np.abs(sh[:, 0]).max() + 0.01)
    body.vertices.foreach_set("co", (co - nrm * (0.009 * k)[:, None]).astype(np.float32).ravel())
    body.update()
    print("FM_TUCK %d skin vertices under the shorts, hem at %.3f m" % ((k > 0).sum(), hem))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    out = os.path.abspath(argv[argv.index("--out") + 1])
    arm = bpy.data.objects["FM_Rig"]
    char = bpy.data.collections["FM_Character"]
    obs = {o.name: o for o in char.all_objects if o.type == 'MESH'}
    studio()
    for n in ("FM_Shirt", "FM_Shorts"):
        freeze_generated(obs[n])
    before = {n: len(o.data.vertices) for n, o in obs.items()}
    for o in obs.values():
        apply_solidify(o)
    print("FM_THICKNESS applied", {n: (before[n], len(o.data.vertices)) for n, o in obs.items() if before[n] != len(o.data.vertices)})
    make_textures(obs)
    old_names = [b.name for b in arm.data.bones]
    tuck_skin(obs)
    H = build_skeleton(arm)
    add_controls(arm)
    names = [b.name for b in arm.data.bones if b.use_deform]
    skins = {}
    for n, o in obs.items():
        W = get_weights(o, names)
        W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
        W = split_weights(o, W, names, H, get_co(o.data))
        W = set_weights(o, names, W)
        skins[n] = Skin(o, W, arm, names)
    bpy.context.view_layer.update()
    build_shapes(obs, skins, arm, H)
    widgets_and_collections(arm)
    arm.show_in_front = True
    sc = bpy.context.scene
    sc.render.fps = 60; sc.render.fps_base = 1.0
    missing = [n for n in old_names if n not in arm.data.bones]
    print("FM_RIG bones %d (deform %d), original bones missing: %s" % (len(arm.data.bones), len(names), missing))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("FM_RIG_SAVED", out)


if __name__ == "__main__":
    main()
