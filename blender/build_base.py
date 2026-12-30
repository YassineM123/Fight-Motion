"""Fight Motion - builds the reusable 3D base scene (run inside Blender).

  blender -b --python build_base.py -- --out assets/fm_base.blend --brand <brand.json dump>

Creates:
  * the athlete: muscular white faceless humanoid (MPFB / MakeHuman CC0 base
    mesh), rigged, with black/red Fight Motion kit (shirt, shorts, MMA
    gloves, shin guards, ankle supports) that deforms with the body
  * the arena: glossy black floor, octagon cage with red canvas, branded
    banner, wall neon sign, red neon strips, studio + rim lighting
The result is saved once and reused by every render, which is what keeps the
character and the set 100 % identical from scene to scene.
"""
import importlib
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


def args_after_dashes():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            out[argv[i][2:]] = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else True
            i += 2 if out[argv[i][2:]] is not True else 1
        else:
            i += 1
    return out


def hex_rgb(h, alpha=1.0):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (lin[0], lin[1], lin[2], alpha)


# =========================================================================== materials
def new_mat(name, color, rough=0.5, metal=0.0, emission=None, strength=0.0, coat=0.0, sheen=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.15
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
    if emission is not None:
        b.inputs["Emission Color"].default_value = emission
        b.inputs["Emission Strength"].default_value = strength
    return m


def image_node(tree, path, extension='CLIP', colorspace='sRGB'):
    n = tree.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=True)
    n.image.colorspace_settings.name = colorspace
    n.extension = extension
    return n


def mat_image(name, path, rough=0.5, emission=0.0, alpha=False, coat=0.0):
    m = new_mat(name, (1, 1, 1, 1), rough=rough, coat=coat)
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    img = image_node(t, path)
    t.links.new(img.outputs["Color"], b.inputs["Base Color"])
    if emission:
        t.links.new(img.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emission
    if alpha:
        t.links.new(img.outputs["Alpha"], b.inputs["Alpha"])
        m.surface_render_method = 'DITHERED'
    return m


def mat_projected_apparel(name, front_png, back_png, rough=0.5, sheen=0.3, weave=0.0, wrinkle=0.0):
    """Front/back artwork projected through the garment's rest shape
    (Generated coordinates), so prints stay locked to the cloth while it moves.
    weave = fine fabric grain, wrinkle = soft vertical folds (both as a bump, locked to the cloth as well)."""
    m = new_mat(name, (0.01, 0.01, 0.012, 1), rough=rough, sheen=sheen, spec=0.2)
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    tc = t.nodes.new("ShaderNodeTexCoord")
    sep = t.nodes.new("ShaderNodeSeparateXYZ")
    t.links.new(tc.outputs["Generated"], sep.inputs[0])
    inv = t.nodes.new("ShaderNodeMath"); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0
    t.links.new(sep.outputs["X"], inv.inputs[1])
    cf = t.nodes.new("ShaderNodeCombineXYZ")
    t.links.new(sep.outputs["X"], cf.inputs["X"]); t.links.new(sep.outputs["Z"], cf.inputs["Y"])
    cb = t.nodes.new("ShaderNodeCombineXYZ")
    t.links.new(inv.outputs[0], cb.inputs["X"]); t.links.new(sep.outputs["Z"], cb.inputs["Y"])
    f_img = image_node(t, front_png, 'EXTEND'); b_img = image_node(t, back_png, 'EXTEND')
    t.links.new(cf.outputs[0], f_img.inputs["Vector"]); t.links.new(cb.outputs[0], b_img.inputs["Vector"])
    gt = t.nodes.new("ShaderNodeMath"); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = 0.5
    t.links.new(sep.outputs["Y"], gt.inputs[0])
    mix = t.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'
    t.links.new(gt.outputs[0], mix.inputs["Factor"])
    t.links.new(f_img.outputs["Color"], mix.inputs["A"]); t.links.new(b_img.outputs["Color"], mix.inputs["B"])
    t.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    if weave or wrinkle:
        def noise(scale, detail, vec_scale):
            mp = t.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = vec_scale
            t.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
            nz = t.nodes.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
            t.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
            return nz
        fine, fold = noise(700.0, 1.0, (1, 1, 1)), noise(1.0, 1.0, (7.0, 7.0, 1.6))
        m1 = t.nodes.new("ShaderNodeMath"); m1.operation = 'MULTIPLY'; m1.inputs[1].default_value = 0.0005 * weave
        m2 = t.nodes.new("ShaderNodeMath"); m2.operation = 'MULTIPLY'; m2.inputs[1].default_value = 0.004 * wrinkle
        add = t.nodes.new("ShaderNodeMath"); add.operation = 'ADD'
        t.links.new(fine.outputs["Fac"], m1.inputs[0]); t.links.new(fold.outputs["Fac"], m2.inputs[0])
        t.links.new(m1.outputs[0], add.inputs[0]); t.links.new(m2.outputs[0], add.inputs[1])
        bump = t.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 1.0; bump.inputs["Distance"].default_value = 1.0
        t.links.new(add.outputs[0], bump.inputs["Height"])
        t.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def mat_print(name, path, rough=0.5):
    """Printed artwork with transparency (logo patches on the kit)."""
    m = mat_image(name, path, rough=rough, alpha=True)
    m.surface_render_method = 'BLENDED'
    return m


def mat_accent(name, base, accent, rough=0.45, coat=0.0, sheen=0.0):
    """Two-tone material driven by the per-vertex 'fm_accent' attribute."""
    m = new_mat(name, base, rough=rough, coat=coat, sheen=sheen)
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    att = t.nodes.new("ShaderNodeAttribute"); att.attribute_name = "fm_accent"
    mix = t.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'
    mix.inputs["A"].default_value = base; mix.inputs["B"].default_value = accent
    # the attribute is per vertex and fades over one face: keep only its core, so piping stays a thin crisp line
    edge = t.nodes.new("ShaderNodeMapRange"); edge.interpolation_type = 'SMOOTHSTEP'
    edge.inputs["From Min"].default_value = 0.62; edge.inputs["From Max"].default_value = 0.86
    t.links.new(att.outputs["Fac"], edge.inputs["Value"])
    t.links.new(edge.outputs["Result"], mix.inputs["Factor"])
    t.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    return m


def mat_chainlink(name, cell=0.085, wire=0.11):
    m = new_mat(name, (0.035, 0.035, 0.04, 1), rough=0.38, metal=0.85)
    m.surface_render_method = 'DITHERED'
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    uv = t.nodes.new("ShaderNodeUVMap")
    sep = t.nodes.new("ShaderNodeSeparateXYZ")
    t.links.new(uv.outputs[0], sep.inputs[0])

    def math(op, a=None, b_=None, v=None):
        n = t.nodes.new("ShaderNodeMath"); n.operation = op
        for i, src in enumerate((a, b_)):
            if src is None:
                continue
            if isinstance(src, (int, float)):
                n.inputs[i].default_value = src
            else:
                t.links.new(src, n.inputs[i])
        return n.outputs[0]
    x = math('DIVIDE', sep.outputs["X"], cell)
    y = math('DIVIDE', sep.outputs["Y"], cell)
    d1 = math('ABSOLUTE', math('SUBTRACT', math('FRACT', math('ADD', x, y)), 0.5))
    d2 = math('ABSOLUTE', math('SUBTRACT', math('FRACT', math('SUBTRACT', x, y)), 0.5))
    alpha = math('LESS_THAN', math('MINIMUM', d1, d2), wire)
    t.links.new(alpha, b.inputs["Alpha"])
    return m


def mat_floor(name):
    m = new_mat(name, (0.006, 0.006, 0.007, 1), rough=0.17, spec=0.6)
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    tc = t.nodes.new("ShaderNodeTexCoord")
    noise = t.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.6; noise.inputs["Detail"].default_value = 3.0
    t.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = t.nodes.new("ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = 0.12; ramp.inputs["To Max"].default_value = 0.24
    t.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
    t.links.new(ramp.outputs["Result"], b.inputs["Roughness"])
    return m


# =========================================================================== character
def enable_mpfb():
    import addon_utils
    mods = [m.__name__ for m in addon_utils.modules() if m.__name__.endswith(".mpfb") or m.__name__ == "mpfb"]
    if not mods:
        raise RuntimeError("MPFB extension is not installed in this Blender. Run install.ps1.")
    bpy.ops.preferences.addon_enable(module=mods[0])
    return mods[0]


# Muscle map. Limb muscles are placed in bone coordinates: t = position along the bone (0 = upper joint,
# 1 = lower joint) and an angle around it (0 = front, +90 = outer side, 180 = back, -90 = inner side).
# (t, length, angle, width in degrees, height in mm, edge sharpness). Negative height = groove.
MUSCLES = {
    "upperarm": [
        (0.10, 0.27, 75, 85, 8.0, 2.6),       # deltoid
        (0.10, 0.20, 28, 9, -3.5, 2.0), (0.10, 0.20, 125, 9, -3.5, 2.0),     # deltoid heads
        (0.41, 0.05, 90, 60, -4.0, 2.0),      # deltoid insertion
        (0.62, 0.20, -5, 42, 13.0, 2.6),      # biceps
        (0.52, 0.20, 150, 32, 10.0, 2.6), (0.50, 0.24, -150, 34, 10.0, 2.6),  # triceps: lateral + long head
        (0.86, 0.10, 180, 30, -3.0, 2.0),     # triceps tendon
        (0.62, 0.25, 62, 9, -4.5, 2.0), (0.62, 0.25, -72, 10, -4.5, 2.0),     # biceps / triceps borders
    ],
    "lowerarm": [
        (0.20, 0.20, 60, 45, 9.0, 2.6),       # brachioradialis + extensors
        (0.22, 0.22, -90, 50, 9.0, 2.6),      # flexors
        (0.25, 0.20, 160, 35, 5.0, 2.6),
        (0.30, 0.25, -15, 10, -3.0, 2.0), (0.30, 0.25, 115, 9, -3.0, 2.0),
    ],
    "thigh": [
        (0.45, 0.30, 5, 24, 11.0, 2.6),       # rectus femoris
        (0.58, 0.30, 70, 36, 11.0, 2.6),      # vastus lateralis
        (0.80, 0.13, -45, 30, 10.0, 2.6),     # vastus medialis (teardrop)
        (1.00, 0.055, 0, 26, 4.0, 2.6),       # kneecap
        (0.25, 0.20, -100, 40, 5.0, 2.6),     # adductors
        (0.50, 0.28, 150, 28, 8.0, 2.6), (0.50, 0.28, -150, 28, 8.0, 2.6),    # hamstrings
        (0.55, 0.30, 180, 8, -3.0, 2.0),
        (0.58, 0.30, 34, 7, -7.0, 2.0), (0.62, 0.27, -22, 7, -7.0, 2.0), (0.55, 0.30, 112, 8, -4.5, 2.0),
        (0.95, 0.05, 0, 50, -3.0, 2.0),       # quadriceps tendon above the knee
    ],
    "calf": [
        (0.24, 0.17, -150, 34, 13.0, 2.6), (0.21, 0.15, 150, 34, 11.0, 2.6),  # gastrocnemius heads
        (0.25, 0.20, 180, 8, -4.0, 2.0), (0.46, 0.06, 180, 70, -3.0, 2.0),
        (0.30, 0.20, 30, 22, 4.0, 2.6), (0.50, 0.15, 110, 20, 3.0, 2.6), (0.50, 0.15, -110, 20, 3.0, 2.6),
    ],
}
# Torso muscles in body coordinates for a 1.8 m athlete (x = half-width from the centre line, z = height),
# with their radii and height in mm. "front" / "back" = which side of the trunk they sit on.
TORSO = [
    ("front", 0.095, 1.335, 0.085, 0.062, 12.0), ("front", 0.0, 1.34, 0.016, 0.075, -3.0),      # pectorals, sternum
    ("front", 0.095, 1.262, 0.08, 0.014, -4.0),
    ("front", 0.040, 1.215, 0.033, 0.026, 6.5), ("front", 0.040, 1.155, 0.033, 0.026, 6.5),      # abdominals
    ("front", 0.040, 1.095, 0.033, 0.026, 6.5), ("front", 0.036, 1.030, 0.035, 0.040, 3.5),
    ("front", 0.0, 1.15, 0.010, 0.09, -2.0),
    ("back", 0.14, 1.27, 0.07, 0.11, 10.0), ("back", 0.0, 1.25, 0.017, 0.20, -3.5),              # lats, spine
    ("back", 0.085, 1.50, 0.07, 0.05, 9.0), ("back", 0.035, 1.10, 0.03, 0.09, 5.0),              # traps, erectors
]


def smooth_normals(mesh, co, iters=6):
    """Vertex normals computed from the current positions and relaxed over the surface. Displacing along
    these (instead of the raw per-vertex normals) keeps dense or noisy patches from crumpling."""
    import numpy as np
    mesh.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=np.int64)
    fn = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    nrm = np.zeros_like(co)
    for k in range(3):
        np.add.at(nrm, tri[:, k], fn)
    ed = np.array([e.vertices[:] for e in mesh.edges], dtype=np.int64)
    for _ in range(iters):
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]
        acc = nrm.copy()
        np.add.at(acc, ed[:, 0], nrm[ed[:, 1]]); np.add.at(acc, ed[:, 1], nrm[ed[:, 0]])
        nrm = acc
    return nrm / np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]


def sculpt_muscles(mesh, body, H, T, amount=1.0, deltoid=1.0):
    """Stylised anatomical sculpt on top of the MakeHuman body: raises the muscle bellies and cuts the grooves
    between them, so the athlete reads as sculpted instead of as a smooth mannequin."""
    import numpy as np
    n = len(mesh.vertices)
    co = np.array([v.co[:] for v in mesh.vertices], dtype=np.float64)
    nrm = np.array([v.normal[:] for v in mesh.vertices], dtype=np.float64)
    gi = {g.index: g.name for g in body.vertex_groups}
    wt = {}
    for v in mesh.vertices:
        for e in v.groups:
            wt.setdefault(gi[e.group], np.zeros(n))[v.index] = e.weight

    def W(*names):
        out = np.zeros(n)
        for nm in names:
            if nm in wt:
                out += wt[nm]
        return np.clip(out, 0.0, 1.0)

    k = float(H["head"].z) / 1.648 if "head" in H else 1.0       # torso map was authored at 1.8 m
    # the chest of the base mesh carries small skin details that turn into artefacts under a tight
    # shirt: relax the front of the trunk before sculpting
    ed = np.array([e.vertices[:] for e in mesh.edges], dtype=np.int64)
    deg = np.zeros(n); np.add.at(deg, ed[:, 0], 1); np.add.at(deg, ed[:, 1], 1)
    deg = np.maximum(deg, 1)[:, None]
    sm = co.copy()
    for _ in range(16):
        acc = np.zeros_like(sm)
        np.add.at(acc, ed[:, 0], sm[ed[:, 1]]); np.add.at(acc, ed[:, 1], sm[ed[:, 0]])
        sm = 0.5 * sm + 0.5 * acc / deg
    front = np.clip((float(H["spine_03"].y) - 0.02 * k - co[:, 1]) / (0.03 * k), 0, 1)      # by position: the
    m = (np.clip(W("spine_01", "spine_02", "spine_03") * 1.5, 0, 1) * front)[:, None]          # normals are noisy there
    co = co * (1 - m) + sm * m
    # ... and rebuild the very dense patches of the chest (they crumple) as smooth membranes
    elen = np.linalg.norm(co[ed[:, 0]] - co[ed[:, 1]], axis=1)
    acc = np.zeros(n); np.add.at(acc, ed[:, 0], elen); np.add.at(acc, ed[:, 1], elen)
    mean_len = acc / deg[:, 0]
    chest = m[:, 0] > 0.5
    dense = (chest & (mean_len < 0.5 * np.median(mean_len[chest]))).astype(np.float64)
    for _ in range(10):                                   # grow the patch a little beyond the dense rings
        acc = np.zeros(n); np.add.at(acc, ed[:, 0], dense[ed[:, 1]]); np.add.at(acc, ed[:, 1], dense[ed[:, 0]])
        dense = np.maximum(dense, np.clip(acc / deg[:, 0] * 2.0, 0, 1))
    patch = (dense * chest)[:, None]
    if patch.sum() > 0:
        for _ in range(220):
            acc = np.zeros_like(co)
            np.add.at(acc, ed[:, 0], co[ed[:, 1]]); np.add.at(acc, ed[:, 1], co[ed[:, 0]])
            co = co * (1 - patch) + (acc / deg) * patch
    print("FM_CHEST_PATCH %d vertices" % int((patch[:, 0] > 0.5).sum()))
    nrm = smooth_normals(mesh, co)
    disp = np.zeros(n)
    for side, sx in (("l", 1.0), ("r", -1.0)):
        masks = {"upperarm": W("upperarm_" + side, "clavicle_" + side), "lowerarm": W("lowerarm_" + side),
                 "thigh": W("thigh_" + side), "calf": W("calf_" + side)}
        masks["upperarm"] = np.clip(masks["upperarm"] + 0.5 * W("spine_03") * (co[:, 0] * sx > 0.14 * k), 0, 1)
        for bone, specs in MUSCLES.items():
            o = np.array(H["%s_%s" % (bone, side)][:]); a = np.array(T["%s_%s" % (bone, side)][:]) - o
            L = float(np.linalg.norm(a)); a /= L
            f = np.array([0.0, -1.0, 0.0]); f = f - a * float(f @ a); f /= np.linalg.norm(f)
            lat = np.cross(a, f)
            if lat[0] * sx < 0:
                lat = -lat
            p = co - o
            t = (p @ a) / L
            rad = p - np.outer(t * L, a)
            th = np.degrees(np.arctan2(rad @ lat, rad @ f))
            for (t0, st, th0, sth, mm, pw) in specs:
                if bone == "upperarm" and t0 < 0.45:        # the deltoid and its grooves sit under the sleeve
                    mm = mm * deltoid
                dth = ((th - th0 + 180.0) % 360.0 - 180.0) / sth
                disp += masks[bone] * (mm * 0.001) * np.exp(-np.abs((t - t0) / st) ** pw) * np.exp(-np.abs(dth) ** pw)
    trunk = W("spine_01", "spine_02", "spine_03", "pelvis", "clavicle_l", "clavicle_r", "neck_01")
    for (where, x0, z0, rx, rz, mm) in TORSO:
        gate = np.clip((-nrm[:, 1] if where == "front" else nrm[:, 1]) * 2.5 + 0.2, 0.0, 1.0)
        for sx in ((1.0, -1.0) if x0 > 0 else (1.0,)):
            d2 = ((co[:, 0] - sx * x0 * k) / (rx * k)) ** 2 + ((co[:, 2] - z0 * k) / (rz * k)) ** 2
            disp += trunk * gate * (mm * 0.001) * np.exp(-d2 ** 1.3)
    co = co + nrm * (disp * amount)[:, None]
    mesh.vertices.foreach_set("co", co.ravel())
    mesh.update()
    print("FM_SCULPT %d vertices, max +%.1f mm / %.1f mm" % (n, disp.max() * amount * 1000, disp.min() * amount * 1000))


def soften_shoulder_weights(mesh, body, H, iters):
    """Spreads the skin weights between trunk, collar bone and upper arm over a wider band. With the narrow band
    of the base rig the shoulder turns into a hard ball as soon as the arm leaves the rest pose."""
    import numpy as np
    groups = ["spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "neck_01"]
    gi = {g.name: g.index for g in body.vertex_groups}
    pos = {gi[g]: k for k, g in enumerate(groups)}
    n = len(mesh.vertices)
    co = np.array([v.co[:] for v in mesh.vertices])
    w = np.zeros((n, len(groups)))
    for v in mesh.vertices:
        for g in v.groups:
            if g.group in pos:
                w[v.index, pos[g.group]] = g.weight
    total = w.sum(1)
    amount = np.zeros(n)
    for s in "lr":
        d = np.linalg.norm(co - np.array(H["upperarm_" + s][:]), axis=1)
        amount = np.maximum(amount, np.clip((0.20 - d) / 0.07, 0.0, 1.0))
    amount *= total > 0.98                                      # (forearm and neck blends are left alone)
    ed = np.array([e.vertices[:] for e in mesh.edges], dtype=np.int64)
    deg = np.zeros(n); np.add.at(deg, ed[:, 0], 1); np.add.at(deg, ed[:, 1], 1)
    for _ in range(iters):
        acc = np.zeros_like(w)
        np.add.at(acc, ed[:, 0], w[ed[:, 1]]); np.add.at(acc, ed[:, 1], w[ed[:, 0]])
        w += (acc / np.maximum(deg, 1)[:, None] - w) * (0.5 * amount)[:, None]
    w *= (total / np.maximum(w.sum(1), 1e-9))[:, None]
    touched = np.where(amount > 0)[0]
    for k, g in enumerate(groups):
        vg = body.vertex_groups[g]
        for i in touched:
            if w[i, k] > 0.002:
                vg.add([int(i)], float(w[i, k]), 'REPLACE')
            else:
                vg.remove([int(i)])
    print("FM_SHOULDER_WEIGHTS %d vertices" % len(touched))


def add_relief(mesh, body, sharpen=0.0, name="fm_relief"):
    """Muscle-scale relief of the body surface: how far every vertex stands above (+) or below (-) a heavily
    smoothed copy of the body. Stored as a per-vertex attribute (0.5 = neutral) for the skin shader, and
    optionally added back to the geometry ('sharpen', an unsharp mask in 3D) so muscle bellies and the
    grooves between them read more clearly. Head, hands and feet are left alone."""
    import numpy as np
    n = len(mesh.vertices)
    co = np.array([v.co[:] for v in mesh.vertices], dtype=np.float64)
    nrm = smooth_normals(mesh, co)
    ed = np.array([e.vertices[:] for e in mesh.edges], dtype=np.int64)
    deg = np.zeros(n); np.add.at(deg, ed[:, 0], 1); np.add.at(deg, ed[:, 1], 1)
    deg = np.maximum(deg, 1)[:, None]

    def smooth(x, iters, lam=0.5):
        for _ in range(iters):
            acc = np.zeros_like(x)
            np.add.at(acc, ed[:, 0], x[ed[:, 1]]); np.add.at(acc, ed[:, 1], x[ed[:, 0]])
            x = (1 - lam) * x + lam * acc / deg
        return x

    d = ((smooth(co, 3) - smooth(co, 40)) * nrm).sum(1)[:, None]      # band-pass: muscle-sized forms only
    d = (d - smooth(d, 60))[:, 0]                                      # remove the limb-thickness trend
    gi = {g.name: g.index for g in body.vertex_groups}
    soft = ("head", "neck_01", "hand_l", "hand_r", "foot_l", "foot_r", "ball_l", "ball_r")
    keep = np.ones(n)
    for v in mesh.vertices:
        w = sum(g.weight for g in v.groups if g.group in [gi[s] for s in soft if s in gi])
        keep[v.index] = max(0.0, 1.0 - 1.6 * w)
    for g in list(gi):
        if any(g.startswith(f) for f in ("index_", "middle_", "ring_", "pinky_", "thumb_")):
            for v in mesh.vertices:
                for e in v.groups:
                    if e.group == gi[g] and e.weight > 0.2:
                        keep[v.index] = 0.0
    # very dense patches of the base mesh (chest, navel) react to the smoothing differently from their
    # surroundings and would crumple when sharpened: no relief there
    elen = np.linalg.norm(co[ed[:, 0]] - co[ed[:, 1]], axis=1)
    acc = np.zeros(n); np.add.at(acc, ed[:, 0], elen); np.add.at(acc, ed[:, 1], elen)
    mean_len = acc / deg[:, 0]
    dense = (mean_len < 0.5 * np.median(mean_len[keep > 0.5])).astype(np.float64)
    for _ in range(14):
        acc = np.zeros(n); np.add.at(acc, ed[:, 0], dense[ed[:, 1]]); np.add.at(acc, ed[:, 1], dense[ed[:, 0]])
        dense = np.maximum(dense, np.clip(acc / deg[:, 0] * 2.0, 0, 1))
    keep *= 1.0 - smooth(dense[:, None], 6)[:, 0]
    d *= keep
    scale = float(np.percentile(np.abs(d[keep > 0.5]), 96)) or 1e-6
    r = np.clip(d / scale, -1.0, 1.0)
    if sharpen > 0:
        mesh.vertices.foreach_set("co", (co + nrm * (d * sharpen)[:, None]).ravel())
        mesh.update()
    col = mesh.color_attributes.new(name, 'FLOAT_COLOR', 'POINT')
    for i in range(n):
        c = 0.5 + 0.5 * float(r[i])
        col.data[i].color = (c, c, c, 1.0)
    print("FM_RELIEF scale %.2f mm, sharpen %.2f" % (scale * 1000.0, sharpen))


def build_character(char, tex):
    pkg = enable_mpfb()
    HumanService = importlib.import_module(pkg + ".services.humanservice").HumanService
    TargetService = importlib.import_module(pkg + ".services.targetservice").TargetService
    macro = TargetService.get_default_macro_info_dict()
    macro.update({"gender": 1.0, "age": 0.5, "muscle": float(char.get("muscle", 1.0)),
                  "weight": float(char.get("weight", 0.62)), "proportions": 1.0, "height": 0.6})
    body = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                                     feet_on_ground=False, scale=0.1, macro_detail_dict=macro)
    # Bake the morph targets BEFORE rigging: MPFB fits the skeleton to the raw
    # vertex positions, so with live shape keys the bones would match the
    # un-morphed average body instead of this athlete.
    bpy.context.view_layer.objects.active = body
    with bpy.context.temp_override(object=body, active_object=body, selected_objects=[body]):
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    # Muscle definition: MakeHuman's "muscle" morph stops at 1.0, which is athletic but soft. The
    # difference between this body and the same body with average muscle IS the muscle shape, so
    # adding more of it sculpts chest, shoulders, arms and legs further in an anatomical way.
    definition = float(char.get("definition", 0.0))
    if definition > 0:
        macro0 = dict(macro); macro0["muscle"] = 0.5
        ref = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
                                        feet_on_ground=False, scale=0.1, macro_detail_dict=macro0)
        bpy.context.view_layer.objects.active = ref
        with bpy.context.temp_override(object=ref, active_object=ref, selected_objects=[ref]):
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        if len(ref.data.vertices) != len(body.data.vertices):
            raise RuntimeError("definition: reference body has a different topology")
        for v, r in zip(body.data.vertices, ref.data.vertices):
            v.co = v.co + (v.co - r.co) * definition
        ref_mesh = ref.data
        bpy.data.objects.remove(ref, do_unlink=True)
        bpy.data.meshes.remove(ref_mesh)
        body.data.update()
        bpy.context.view_layer.objects.active = body
    HumanService.add_builtin_rig(body, "game_engine", import_weights=True)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    body.name, arm.name = "FM_Body", "FM_Rig"
    for mod in list(body.modifiers):
        if mod.type != 'ARMATURE':
            body.modifiers.remove(mod)

    # remove helper geometry, normalise transforms, scale to the brand height
    mesh = body.data
    bm = bmesh.new(); bm.from_mesh(mesh)
    dl = bm.verts.layers.deform.verify()
    gi = {g.name: g.index for g in body.vertex_groups}
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if gi["body"] not in v[dl]], context='VERTS')
    bm.to_mesh(mesh); bm.free()

    bpy.context.view_layer.update()   # matrix_world is stale until the depsgraph has run
    mw_body, mw_arm = body.matrix_world.copy(), arm.matrix_world.copy()
    zs = [(mw_body @ v.co).z for v in mesh.vertices]
    k = float(char.get("height", 1.8)) / (max(zs) - min(zs))
    fix = Matrix.Scale(k, 4) @ Matrix.Translation((0, 0, -min(zs)))
    body.parent = None
    mesh.transform(fix @ mw_body)
    body.matrix_world = Matrix.Identity(4)
    arm_fix = fix @ mw_arm
    arm.matrix_world = Matrix.Identity(4)
    for o in bpy.context.scene.objects:
        o.select_set(o is arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    for eb in arm.data.edit_bones:
        roll = eb.roll
        eb.head, eb.tail = arm_fix @ eb.head, arm_fix @ eb.tail
        eb.roll = roll
    bpy.ops.object.mode_set(mode='OBJECT')
    body.parent = arm
    body.matrix_parent_inverse = Matrix.Identity(4)
    mesh.update()
    foot_z = arm.data.bones["foot_l"].head_local.z
    if not (0.03 < foot_z < 0.2) or abs(arm.matrix_world.to_scale().x - 1.0) > 1e-4:
        raise RuntimeError("Rig/mesh alignment failed (ankle height %.3f)" % foot_z)

    H = {b.name: b.head_local.copy() for b in arm.data.bones}
    T = {b.name: b.tail_local.copy() for b in arm.data.bones}

    # ---- denser surface (so muscle forms have vertices to live on), then the muscle sculpt
    pre = int(char.get("subdivide", 0))
    if pre > 0:
        for o in bpy.context.scene.objects:
            o.select_set(o is body)
        bpy.context.view_layer.objects.active = body
        sm = body.modifiers.new("Pre", 'SUBSURF'); sm.levels = pre; sm.render_levels = pre
        bpy.ops.object.modifier_move_to_index(modifier=sm.name, index=0)
        bpy.ops.object.modifier_apply(modifier=sm.name)
        mesh = body.data
    if float(char.get("sculpt", 0.0)) > 0:
        sculpt_muscles(mesh, body, H, T, float(char.get("sculpt", 0.0)), float(char.get("deltoid", 1.0)))
    if int(char.get("shoulder_weights", 0)) > 0:
        soften_shoulder_weights(mesh, body, H, int(char["shoulder_weights"]))

    bm = bmesh.new(); bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    dl = bm.verts.layers.deform.verify()
    names = {g.index: g.name for g in body.vertex_groups}

    def W(v, *groups):
        d = v[dl]
        return sum(d.get(gi[g], 0.0) for g in groups if g in gi)

    def smooth01(a, b, x):
        t = min(1.0, max(0.0, (x - a) / (b - a)))
        return t * t * (3 - 2 * t)

    # ---- faceless head: blend the skull into a smooth ovoid
    sheet_head = str(char.get("head_shape", "ovoid")) == "sheet"      # the ovoid is then only the starting point
    hs = float(char.get("head_scale", 1.0))        # size of the whole head, scaled about the top of the neck
    if hs != 1.0 and "head" in H:
        for v in bm.verts:
            wh = W(v, "head")
            if wh > 0:
                v.co = H["head"] + (v.co - H["head"]) * (1.0 + (hs - 1.0) * wh)
    head_core = [v for v in bm.verts if W(v, "head") > 0.92 and W(v, "ears") < 0.01]
    lo = Vector((min(v.co.x for v in head_core), min(v.co.y for v in head_core), min(v.co.z for v in head_core)))
    hi = Vector((max(v.co.x for v in head_core), max(v.co.y for v in head_core), max(v.co.z for v in head_core)))
    c = (lo + hi) * 0.5
    r = (hi - lo) * 0.5
    r.y *= 0.955; r.x *= float(char.get("head_width", 1.02))
    c.y += r.y * 0.03
    hh = float(char.get("head_height", 1.0))       # below 1 shortens the head from the chin (the crown stays)
    c.z += r.z * (1.0 - hh); r.z *= hh
    taper = float(char.get("head_taper", 0.0))     # narrows the lower half towards the chin (egg shape)
    chin = float(char.get("chin", 0.0))            # 0-0.4: grows the lower front of the ovoid into a jaw and chin
    chin_dir = Vector((0.0, -0.62, -0.78)).normalized()

    blend = {}
    for v in bm.verts:
        wh = W(v, "head")
        if wh > 0.25:
            blend[v.index] = smooth01(0.25, 0.85, wh)
            if sheet_head:                         # the underside of the jaw keeps its own surface: an ovoid folds it
                blend[v.index] *= smooth01(hi.z - 0.215, hi.z - 0.180, v.co.z)

    def project(co):
        d = Vector(((co.x - c.x) / r.x, (co.y - c.y) / r.y, (co.z - c.z) / r.z))
        if d.length < 1e-6:
            d = Vector((0, -1, 0))
        d.normalize()
        k = 1.0 - taper * max(0.0, -d.z) ** 2
        g = 1.0 + chin * max(0.0, d.dot(chin_dir)) ** 2          # (radial, so the surface stays smooth and convex)
        return Vector((c.x + d.x * r.x * k * g, c.y + d.y * r.y * (1.0 - 0.5 * (1.0 - k)) * g, c.z + d.z * r.z * g))

    for idx, b in blend.items():
        v = bm.verts[idx]
        v.co = v.co.lerp(project(v.co), b)
    for _ in range(60):
        new = {}
        for idx, b in blend.items():
            v = bm.verts[idx]
            nb = [e.other_vert(v).co for e in v.link_edges]
            avg = sum(nb, Vector()) / len(nb)
            new[idx] = v.co.lerp(avg, 0.6 * b)
        for idx, co in new.items():
            b = blend[idx]
            bm.verts[idx].co = co.lerp(project(co), b)

    # ---- extra muscle bulk (heroic proportions), following the skin weights
    # leg_bulk / waist_bulk scale the leg and waist part separately (leg_bulk < 0 slims the legs, waist_bulk > 0
    # fills the waist): heavy thighs under a thin waist read as a cartoon, not as an athlete.
    bulk = float(char.get("bulk", 1.0))
    leg_bulk = float(char.get("leg_bulk", 1.0))
    waist_bulk = float(char.get("waist_bulk", 0.0))
    bm.normal_update()
    if bulk > 0:
        push = {}
        for v in bm.verts:
            amt = (0.016 * W(v, "upperarm_l", "upperarm_r") + 0.006 * W(v, "clavicle_l", "clavicle_r") +
                   0.010 * W(v, "spine_03") + 0.008 * W(v, "lowerarm_l", "lowerarm_r") + 0.004 * W(v, "spine_02") +
                   leg_bulk * (0.010 * W(v, "thigh_l", "thigh_r") + 0.008 * W(v, "calf_l", "calf_r")) +
                   waist_bulk * 0.010 * W(v, "spine_01", "spine_02", "pelvis") +
                   float(char.get("neck_bulk", 0.0)) * 0.010 * W(v, "neck_01"))
            if amt != 0:
                push[v.index] = v.normal * (amt * bulk)
        for idx, d in push.items():
            bm.verts[idx].co += d
    bm.normal_update()

    # ---- the head of the character sheet: cranium, jaw and neck as one surface (blender/head_shape.py)
    if sheet_head:
        import numpy as np
        from head_shape import HeadShape
        crown = max(v.co.z for v in bm.verts)
        shape = HeadShape((0.0, c.y, crown), H["neck_01"][:], H["head"][:], char.get("head_params"))
        chin_z, base_z = crown - 0.222, H["neck_01"].z - 0.005
        nb_w = {}
        for v in bm.verts:
            w = W(v, "head", "neck_01")
            if w > 0.05:                                # fades out where the neck runs into chest and shoulders
                nb_w[v.index] = smooth01(0.35, 0.95, w) * (1.0 if v.co.z > chin_z else smooth01(base_z, chin_z - 0.01, v.co.z))
        idx = [i for i, w in nb_w.items() if w > 0.001]
        w = np.array([nb_w[i] for i in idx])[:, None]
        slot = {i: k for k, i in enumerate(idx)}
        P = np.array([bm.verts[i].co[:] for i in idx])
        fixed, pairs, deg = [], [], np.zeros(len(idx))
        for k, i in enumerate(idx):
            for e in bm.verts[i].link_edges:
                o = e.other_vert(bm.verts[i])
                deg[k] += 1
                if o.index in slot:
                    pairs.append((k, slot[o.index]))
                else:
                    fixed.append((k, o.co[:]))
        pairs = np.array(pairs)
        fk = np.array([k for k, _ in fixed], dtype=np.int64); fc = np.array([q for _, q in fixed]).reshape(-1, 3)
        for it in range(260):                            # even out the mesh and pull it onto the surface, in small steps
            acc = np.zeros_like(P)
            np.add.at(acc, pairs[:, 0], P[pairs[:, 1]])
            if len(fk):
                np.add.at(acc, fk, fc)
            P = P + (acc / deg[:, None] - P) * 0.5
            P = P + (shape.project(P, 2) - P) * w * min(1.0, 0.15 + it / 40.0)
        for k, i in enumerate(idx):
            bm.verts[i].co = P[k]
        bm.normal_update()
        print("FM_HEAD sheet shape, %d vertices, max distance to surface %.2f mm" % (
            len(idx), 1000 * float(np.abs(shape.sdf(P[w[:, 0] > 0.99])).max())))

    # ---- per-vertex facts used to cut the garments out of the body surface
    sh = {s: H["upperarm_" + s] for s in "lr"}
    u_arm = {s: (H["lowerarm_" + s] - H["upperarm_" + s]) for s in "lr"}
    f_arm = {s: (H["hand_" + s] - H["lowerarm_" + s]) for s in "lr"}
    hip_z, knee_z, ankle_z = H["thigh_l"].z, H["calf_l"].z, H["foot_l"].z
    sgn = {"l": 1.0 if H["thigh_l"].x > 0 else -1.0}
    sgn["r"] = -sgn["l"]

    def along(v, origin, axis):
        return (v.co - origin).dot(axis) / axis.length_squared

    z_shirt_bottom = hip_z + 0.045
    z_shorts_top = hip_z + float(char.get("waistband_top", 0.105))
    z_band = z_shorts_top - float(char.get("waistband", 0.048))
    z_shorts_bottom = knee_z + (1.0 - float(char.get("shorts_length", 0.70))) * (hip_z - knee_z)

    sleeve = float(char.get("sleeve", 0.6))      # how far down the upper arm the sleeve reaches (0-1)

    def in_shirt(v):
        wn = W(v, "neck_01", "head")
        wt = W(v, "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "pelvis")
        if v.co.z < z_shirt_bottom or wn > float(char.get("collar", 0.55)):
            return False
        for s in "lr":
            wa = W(v, "upperarm_" + s)
            if W(v, "lowerarm_" + s) > 0.25:
                return False
            if wa > 0.45 and along(v, sh[s], u_arm[s]) > sleeve:
                return False
        return wt + W(v, "upperarm_l", "upperarm_r") > 0.5

    def in_shorts(v):
        if not (z_shorts_bottom < v.co.z < z_shorts_top):
            return False
        return W(v, "pelvis", "thigh_l", "thigh_r", "spine_01") > 0.5

    def in_glove(v):
        for s in "lr":
            if W(v, "hand_" + s, "index_01_" + s, "middle_01_" + s, "ring_01_" + s, "pinky_01_" + s,
                 "thumb_01_" + s) > 0.5:
                return True
            if W(v, "lowerarm_" + s, "hand_" + s) > 0.5 and along(v, H["lowerarm_" + s], f_arm[s]) > 0.78:
                return True
        return False

    def calf_t(v):
        return (knee_z - v.co.z) / (knee_z - ankle_z)

    def in_shin(v):
        # pad over the front and the sides of the shin; its top edge is highest at the centre line
        for s in "lr":
            if W(v, "calf_" + s) > 0.5 and v.normal.y < 0.30:
                if 0.05 + 0.07 * (1.0 - max(0.0, -v.normal.y)) < calf_t(v) < 0.93:
                    return True
        return False

    def in_strap(v):
        # two elastic straps behind the calf, one under the arch of the foot
        for s in "lr":
            if W(v, "calf_" + s) > 0.5 and v.normal.y >= -0.15 and (0.13 < calf_t(v) < 0.30 or 0.57 < calf_t(v) < 0.74):
                return True
            ank, ball = H["foot_" + s], H["ball_" + s]
            if W(v, "foot_" + s, "ball_" + s) > 0.5 and v.co.z < ank.z and v.normal.z > -0.55 \
                    and abs(v.co.y - (0.5 * ank.y + 0.5 * ball.y)) < 0.034:
                return True
        return False

    def in_instep(v):
        # pad over the front of the ankle and the top of the foot; toes and heel stay bare
        for s in "lr":
            ank, ball = H["foot_" + s], H["ball_" + s]
            if W(v, "ball_" + s) > 0.45 or W(v, "foot_" + s, "calf_" + s, "ball_" + s) < 0.5:
                continue
            if calf_t(v) > 0.90 and v.co.z > ank.z - 0.025 and v.normal.y < 0.05:
                return True
            if v.co.z <= ank.z + 0.03 and v.normal.z > 0.22 and ball.y + 0.012 < v.co.y < ank.y + 0.015:
                return True
        return False

    region = {"shirt": set(), "shorts": set(), "gloves": set(), "shin": set(), "strap": set(), "instep": set()}
    tests = {"shirt": in_shirt, "shorts": in_shorts, "gloves": in_glove, "shin": in_shin, "strap": in_strap,
             "instep": in_instep}
    for v in bm.verts:
        for key, fn in tests.items():
            if fn(v):
                region[key].add(v.index)

    print("FM_REGIONS", {k: len(v) for k, v in region.items()})
    # back of the hand: palms face the floor in the rest pose
    dorsal = {}
    for s in "lr":
        d = (H["middle_01_" + s] - H["hand_" + s]).cross(H["index_01_" + s] - H["pinky_01_" + s]).normalized()
        dorsal[s] = d if d.z > 0 else -d
    print("FM_DORSAL", [round(c, 2) for c in dorsal["l"]], [round(c, 2) for c in dorsal["r"]])

    accent, pad = {}, {}
    for v in bm.verts:
        a = 0.0
        if v.index in region["gloves"]:
            for s in "lr":
                t = along(v, H["lowerarm_" + s], f_arm[s])
                if W(v, "lowerarm_" + s, "hand_" + s) > 0.5 and 0.90 < t < 0.965:
                    a = 1.0
                # knuckle padding: the back of the hand and of the first finger joints
                if W(v, "hand_" + s, "index_01_" + s, "middle_01_" + s, "ring_01_" + s, "pinky_01_" + s) > 0.5:
                    k = v.normal.dot(dorsal[s])
                    if k > 0.15:
                        pad[v.index] = 0.008 * smooth01(0.15, 0.7, k)
        accent[v.index] = a
    for idx, amt in pad.items():
        bm.verts[idx].co += bm.verts[idx].normal * amt
    # skin that is well inside a garment is not rendered: nothing can poke through the cloth in a deep pose
    hidden = set()
    for key in ("shirt", "shorts", "gloves", "shin"):
        if not char.get({"shin": "shin_guards"}.get(key, key), True):
            continue
        reg, depth = region[key], {}
        front = [i for i in reg if any(e.other_vert(bm.verts[i]).index not in reg for e in bm.verts[i].link_edges)]
        for i in front:
            depth[i] = 0
        for r in (1, 2):
            nxt = []
            for i in front:
                for e in bm.verts[i].link_edges:
                    o = e.other_vert(bm.verts[i]).index
                    if o in reg and o not in depth:
                        depth[o] = r
                        nxt.append(o)
            front = nxt
        for i in reg:       # (the legs of the shorts are open: keep the thigh that can be seen from below)
            if i not in depth and (key != "shorts" or bm.verts[i].co.z > z_shorts_bottom + 0.07):
                hidden.add(i)
    bm.to_mesh(mesh); bm.free()
    mesh.update()
    body.vertex_groups.new(name="fm_hidden").add(sorted(hidden), 1.0, 'REPLACE')
    print("FM_HIDDEN %d skin vertices under the kit" % len(hidden))
    add_relief(mesh, body, sharpen=float(char.get("relief_sharpen", 0.0)))

    skin = new_mat("FM_Skin", hex_rgb(char.get("skin", "#E9E9EC")), rough=float(char.get("skin_roughness", 0.42)),
                   spec=0.45, sheen=0.15)
    skin.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.0
    shade = float(char.get("relief_shading", 0.0))
    if shade > 0:
        # darken the valleys between muscles (a painted ambient-occlusion pass that also moves with the body)
        t = skin.node_tree
        att = t.nodes.new("ShaderNodeAttribute"); att.attribute_name = "fm_relief"
        ramp = t.nodes.new("ShaderNodeValToRGB")
        k = max(0.0, 1.0 - shade)
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.08, (k, k, k * 1.02, 1)
        ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.56, (1, 1, 1, 1)
        mul = t.nodes.new("ShaderNodeMix"); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
        mul.inputs["Factor"].default_value = 1.0
        mul.inputs["A"].default_value = hex_rgb(char.get("skin", "#E9E9EC"))
        t.links.new(att.outputs["Fac"], ramp.inputs["Fac"])
        t.links.new(ramp.outputs["Color"], mul.inputs["B"])
        t.links.new(mul.outputs["Result"], skin.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    mesh.materials.clear(); mesh.materials.append(skin)
    for p in mesh.polygons:
        p.use_smooth = True
    arm_mod = next(m for m in body.modifiers if m.type == 'ARMATURE')
    arm_mod.object = arm
    hide = body.modifiers.new("FM_Hide", 'MASK')
    hide.vertex_group = "fm_hidden"; hide.invert_vertex_group = True
    rt = int(char.get("subdivide_render", 1))
    if rt > 0:
        sub = body.modifiers.new("Smooth", 'SUBSURF'); sub.levels = rt; sub.render_levels = rt

    from mathutils.kdtree import KDTree
    tree = KDTree(len(mesh.vertices))
    for v in mesh.vertices:
        tree.insert(v.co, v.index)
    tree.balance()

    black, red = hex_rgb(char.get("gear_primary", "#0B0B0D")), hex_rgb(char.get("gear_accent", "#D1121B"))
    flare = float(char.get("shorts_flare", 0.012))
    hang_k = float(char.get("shorts_hang", 1.0))   # 1 = the cloth hangs straight from the hips, 0 = it follows the thigh
    ease = float(char.get("shorts_ease", 0.005))   # air between skin and cloth
    # key, object, thickness, material, rounded edge (0-1), piping rings, smoothing under the pad
    gear_specs = [
        ("shirt", "FM_Shirt", 0.0045, mat_projected_apparel("FM_ShirtMat", tex["apparel_front.png"], tex["apparel_back.png"],
                                                            rough=0.72, sheen=0.08, weave=0.65, wrinkle=0.25), 0.0, (),
         int(char.get("shirt_relax", 0))),
        ("shorts", "FM_Shorts", 0.004, mat_projected_apparel("FM_ShortsMat", tex["shorts.png"], tex["shorts_back.png"],
                                                             rough=0.65, sheen=0.06, weave=0.65, wrinkle=1.0), 0.0, (), 24),
        ("gloves", "FM_Gloves", float(char.get("glove_pad", 0.011)), mat_accent("FM_GloveMat", black, red, rough=0.48, coat=0.18), 0.5, (), 0),
        ("strap", "FM_Strap", 0.0035, mat_accent("FM_StrapMat", black, red, rough=0.6, sheen=0.03), 0.0, (), 4),
        ("instep", "FM_Instep", 0.010, mat_accent("FM_InstepMat", black, red, rough=0.5, coat=0.15), 0.6, (1,), 6),
        ("shin", "FM_Shin", float(char.get("shin_pad", 0.019)), mat_accent("FM_ShinMat", black, red, rough=0.5, coat=0.15), 0.65, (1,), 10),
    ]
    made = []
    for key, name, thick, mat, rounded, piping, relax in gear_specs:
        if not char.get({"shin": "shin_guards", "strap": "shin_guards", "instep": "shin_guards"}.get(key, key), True):
            continue
        if not region[key]:
            continue
        ob = body.copy(); ob.data = mesh.copy(); ob.name = name; ob.data.name = name
        bpy.context.scene.collection.objects.link(ob)
        thick_group = ob.vertex_groups.new(name="fm_thick")
        gb = bmesh.new(); gb.from_mesh(ob.data)
        gdl = gb.verts.layers.deform.verify()
        keep = region[key]
        bmesh.ops.delete(gb, geom=[f for f in gb.faces if not all(v.index in keep for v in f.verts)], context='FACES')
        bmesh.ops.delete(gb, geom=[v for v in gb.verts if not v.link_faces], context='VERTS')
        for _ in range(relax):   # relax anatomical detail under cloth and padding
            bmesh.ops.smooth_vert(gb, verts=[v for v in gb.verts if not v.is_boundary], factor=0.5)
        # the cut follows single faces of the dense body: relax the hem into a clean line
        hem = [v for v in gb.verts if v.is_boundary]
        for _ in range(1 if key == "strap" else int(char.get("hem_relax", 24))):   # (a strap is all edge)
            new = {}
            for v in hem:
                nb = [e.other_vert(v).co for e in v.link_edges if e.is_boundary]
                if len(nb) == 2:
                    new[v] = v.co.lerp((nb[0] + nb[1]) * 0.5, 0.5)
            for v, c2 in new.items():
                v.co = c2
        # distance from the edge of the piece, in rings of vertices
        ring = {v: 0 for v in hem}
        front = list(hem)
        for r in range(1, 7):
            nxt = []
            for v in front:
                for e in v.link_edges:
                    o = e.other_vert(v)
                    if o not in ring:
                        ring[o] = r
                        nxt.append(o)
            front = nxt
        gb.normal_update()
        if key == "shorts":
            # loose cut: below the hips the cloth hangs straight down from the widest point instead of following
            # the thigh, opens a little towards the hem and carries a few soft folds
            crotch_z = min([v.co.z for v in gb.verts if abs(v.co.x) < 0.012] or [hip_z - 0.08])
            for s in "lr":
                a_, b_ = H["thigh_" + s], H["calf_" + s]
                sectors = {}
                for v in gb.verts:
                    if v.co.x * sgn[s] < -1e-5 or v.co.z > hip_z + 0.02:
                        continue
                    c = a_.lerp(b_, (a_.z - v.co.z) / (a_.z - b_.z))
                    d = Vector((v.co.x - c.x, v.co.y - c.y, 0.0))
                    ang = math.atan2(d.y, d.x)
                    sectors.setdefault(int((ang + math.pi) / (2 * math.pi) * 30) % 30, []).append((v, c, d, ang))
                for items in sectors.values():
                    items.sort(key=lambda it: -it[0].co.z)
                    widest = 0.0
                    for v, c, d, ang in items:
                        r = d.length
                        if r < 1e-4:
                            continue
                        u = d / r
                        inner = max(0.0, -u.x * sgn[s]) * smooth01(crotch_z + 0.03, crotch_z - 0.03, v.co.z)
                        side = 1.0 - 0.9 * inner ** 1.5          # (only between the legs the cloth follows the thigh)
                        tz = smooth01(crotch_z + 0.03, z_shorts_bottom, v.co.z)
                        hang = max(r, widest)
                        widest = max(widest, r)
                        wave = 0.003 * math.sin(5.0 * ang + (1.3 if s == "l" else 2.9)) * tz
                        r2 = r + (hang - r) * side * hang_k + ease + (flare * tz + wave) * side
                        v.co.x, v.co.y = c.x + u.x * r2, c.y + u.y * r2
            for v in gb.verts:                     # waist and seat: a loose fit, the waistband a little proud
                if v.co.z > hip_z + 0.02:
                    n = Vector((v.normal.x, v.normal.y, 0.0))
                    if n.length > 1e-4:
                        off = 0.005 + (0.0045 * smooth01(z_band, z_band + 0.008, v.co.z) if v.co.z > z_band else 0.0)
                        v.co += n / max(n.length, 0.35) * off
            for _ in range(10):
                bmesh.ops.smooth_vert(gb, verts=[v for v in gb.verts if not v.is_boundary and v.co.z < z_band - 0.01],
                                      factor=0.5)
        for v in gb.verts:
            r = ring.get(v, 6)
            v[gdl][thick_group.index] = 1.0 - rounded * (1.0 - smooth01(0.0, 3.0, float(r)))
        gb.verts.index_update()
        ring_idx = {v.index: r for v, r in ring.items()}
        gb.to_mesh(ob.data); gb.free()
        # accent attribute: piping along the edge, or the painted band (transferred by nearest body vertex)
        col = ob.data.color_attributes.new("fm_accent", 'FLOAT_COLOR', 'POINT')
        for i, v in enumerate(ob.data.vertices):
            a = accent[tree.find(v.co)[1]] if key == "gloves" else 0.0
            col.data[i].color = (a, a, a, 1.0)
        z_pipe = (ankle_z + 0.13 * (knee_z - ankle_z), 9.0) if key == "shin" else (-9.0, ankle_z + 0.012)
        for i, v in enumerate(ob.data.vertices):       # (no piping where shin pad and instep pad meet)
            if ring_idx.get(i, 9) in piping and z_pipe[0] < v.co.z < z_pipe[1]:
                col.data[i].color = (1.0, 1.0, 1.0, 1.0)
        ob.data.materials.clear(); ob.data.materials.append(mat)
        for m in list(ob.modifiers):
            ob.modifiers.remove(m)
        sol = ob.modifiers.new("Thickness", 'SOLIDIFY')
        sol.thickness = thick; sol.offset = 1.0; sol.use_rim = True; sol.use_even_offset = False
        if rounded > 0:
            sol.vertex_group = "fm_thick"; sol.thickness_vertex_group = 0.0
        am = ob.modifiers.new("Armature", 'ARMATURE'); am.object = arm
        if rt > 0:
            sb = ob.modifiers.new("Smooth", 'SUBSURF'); sb.levels = rt; sb.render_levels = rt
        ob.parent = arm; ob.matrix_parent_inverse = Matrix.Identity(4)
        made.append(ob)

    # ---- printed logos: small skinned patches laid onto the finished surface of a garment
    made += add_prints(char, tex, arm, {o.name: o for o in made}, H, sgn, dorsal, u_arm,
                       dict(hip_z=hip_z, knee_z=knee_z, ankle_z=ankle_z, z_band=z_band, z_top=z_shorts_top,
                            z_bottom=z_shorts_bottom))
    arm.show_in_front = False
    arm.hide_render = True
    return arm, body, made


def add_print(name, image_path, target, arm, center, right, up, width, offset=0.0022, res=12):
    """A print on a garment: a small grid laid onto the finished surface of `target` around `center`
    (text runs along `right`, its top points to `up`), skinned like the cloth underneath."""
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
    img = bpy.data.images.load(image_path, check_existing=True)
    height = width * img.size[1] / float(img.size[0])
    right = right.normalized()
    up = (up - right * up.dot(right)).normalized()
    n = right.cross(up).normalized()
    bpy.context.view_layer.update()
    bvh = BVHTree.FromObject(target, bpy.context.evaluated_depsgraph_get())
    nx, ny = res, max(2, int(round(res * height / width)))
    pts, depth = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            p = center + right * ((i / nx - 0.5) * width) + up * ((j / ny - 0.5) * height)
            loc, nrm, _idx, _dist = bvh.ray_cast(p + n * 0.14, -n, 0.34)
            if loc is None:
                pts.append((p, None))
            else:
                pts.append((p, loc + (nrm if nrm.dot(n) > 0 else n) * offset))
                depth.append((loc - p).dot(n) + offset)
    if len(depth) < 0.6 * len(pts):
        print("FM_PRINT_SKIPPED", name, "%d of %d rays hit" % (len(depth), len(pts)))
        return None
    med = sorted(depth)[len(depth) // 2]
    verts = [hit if hit is not None else p + n * med for p, hit in pts]
    faces = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i)
             for j in range(ny) for i in range(nx)]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uv.data[li].uv = ((vi % (nx + 1)) / nx, (vi // (nx + 1)) / ny)
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    tree = KDTree(len(target.data.vertices))
    for v in target.data.vertices:
        tree.insert(v.co, v.index)
    tree.balance()
    names = {g.index: g.name for g in target.vertex_groups}
    for v in me.vertices:
        src = target.data.vertices[tree.find(v.co)[1]]
        for g in src.groups:
            gname = names[g.group]
            if g.weight > 0.01 and gname != "fm_thick":
                (ob.vertex_groups.get(gname) or ob.vertex_groups.new(name=gname)).add([v.index], g.weight, 'REPLACE')
    mat = bpy.data.materials.get("FM_Print_" + os.path.basename(image_path)) or \
        mat_print("FM_Print_" + os.path.basename(image_path), image_path)
    me.materials.append(mat)
    am = ob.modifiers.new("Armature", 'ARMATURE'); am.object = arm
    ob.parent = arm; ob.matrix_parent_inverse = Matrix.Identity(4)
    return ob


def add_prints(char, tex, arm, gear, H, sgn, dorsal, u_arm, Z):
    """Logos of the kit that a front / back projection cannot place: shin guards, gloves, sleeves, the side of the shorts."""
    out = []
    mark, word = tex["logo_mark.png"], tex["wordmark_white.png"]
    X, Zu = Vector((1, 0, 0)), Vector((0, 0, 1))

    def put(name, image, target, center, right, up, width):
        if target in gear and char.get("prints", True):
            ob = add_print(name, image, gear[target], arm, center, right, up, width)
            if ob:
                out.append(ob)

    def on_thigh(s, z):
        a, b = H["thigh_" + s], H["calf_" + s]
        return a.lerp(b, (a.z - z) / (a.z - b.z))

    for s in "lr":
        k = sgn[s]
        put("FM_Print_Shin_" + s, mark, "FM_Shin", H["calf_" + s].lerp(H["foot_" + s], 0.30), X, Zu, 0.072)
        hand, mid = H["hand_" + s], H["middle_01_" + s]
        up = (hand - mid).normalized()
        put("FM_Print_Glove_" + s, mark, "FM_Gloves", hand.lerp(mid, 0.55), up.cross(dorsal[s]), up, 0.052)
        a = u_arm[s].normalized()
        n = Vector((-a.z, 0.0, a.x)) * k
        put("FM_Print_Sleeve_" + s, mark, "FM_Shirt", H["upperarm_" + s] + u_arm[s] * 0.22, (-a).cross(n), -a, 0.058)
        n = Vector((k, 0.0, 0.0))
        down = Vector((0, 0, -1))
        zm = 0.5 * (Z["z_band"] + Z["z_bottom"]) - 0.01
        put("FM_Print_ShortsSide_" + s, word, "FM_Shorts", on_thigh(s, zm), down, n.cross(down),
            0.80 * (Z["z_band"] - Z["z_bottom"]))
    c = on_thigh("r", Z["z_bottom"] + 0.07)
    put("FM_Print_ShortsLeg", mark, "FM_Shorts", c + Vector((sgn["r"] * 0.012, 0, 0)), X, Zu, 0.09)
    print("FM_PRINTS", [o.name for o in out])
    return out


# =========================================================================== arena
def add_box(name, size, loc, mat, rot_z=0.0, coll=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=(0, 0, rot_z))
    ob = bpy.context.active_object
    ob.name = name; ob.scale = size
    ob.data.materials.append(mat)
    return ob


def add_quad(name, p0, p1, z0, z1, mat, uv_metric=True, offset=0.0, flip_u=False):
    """Vertical quad from floor point p0 to p1 (x, y), spanning z0..z1."""
    p0, p1 = Vector((p0[0], p0[1], 0)), Vector((p1[0], p1[1], 0))
    n = (p1 - p0).cross(Vector((0, 0, 1))).normalized()
    p0, p1 = p0 + n * offset, p1 + n * offset
    verts = [(p0.x, p0.y, z0), (p1.x, p1.y, z0), (p1.x, p1.y, z1), (p0.x, p0.y, z1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    w, h = ((p1 - p0).length, z1 - z0) if uv_metric else (1.0, 1.0)
    coords = [(0, 0), (w, 0), (w, h), (0, h)]
    if flip_u:
        coords = [(w - u, v) for u, v in coords]
    for i, cuv in enumerate(coords):
        uv.data[i].uv = cuv
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def add_cyl(name, p0, p1, radius, mat, verts=20):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=d.length, location=(p0 + p1) * 0.5)
    ob = bpy.context.active_object
    ob.name = name
    ob.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def add_area(name, loc, target, energy, color, size, size_y=None):
    li = bpy.data.lights.new(name, 'AREA')
    li.energy, li.color, li.size = energy, color, size
    if size_y:
        li.shape = 'RECTANGLE'; li.size_y = size_y
    ob = bpy.data.objects.new(name, li)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return ob


def build_arena(brand, tex):
    red = hex_rgb(brand["colors"]["red"])
    A = brand.get("arena", {})                      # optional look block of the brand file (docs/BRANDING.md)
    wall, ceil = float(A.get("wall", 0.0045)), float(A.get("ceiling", 0.006))
    m_floor = mat_floor("FM_Floor")
    m_wall = new_mat("FM_Wall", (wall, wall, wall * 1.1, 1), rough=0.6)
    m_ceiling = new_mat("FM_Ceiling", (ceil, ceil, ceil * 1.15, 1), rough=0.8)
    m_pad = new_mat("FM_Pad", (0.008, 0.008, 0.009, 1), rough=0.38, coat=0.2)
    m_canvas = new_mat("FM_Canvas", (0.55, 0.012, 0.02, 1), rough=0.55, emission=(1.0, 0.02, 0.03, 1),
                       strength=float(A.get("canvas_glow", 0.1)))
    m_neon = new_mat("FM_Neon", (1, 0.05, 0.05, 1), rough=0.3, emission=(1.0, 0.035, 0.045, 1),
                     strength=float(A.get("neon", 11.0)))
    m_spot = new_mat("FM_SpotDisc", (1, 1, 1, 1), emission=(1, 0.96, 0.92, 1), strength=14.0)
    m_fence = mat_chainlink("FM_Fence")
    m_banner = mat_image("FM_Banner", tex["banner_main.png"], rough=0.45, emission=0.1)
    m_post_banner = mat_image("FM_PostBanner", tex["banner_post.png"], rough=0.42, emission=0.08)
    m_sign = mat_image("FM_Sign", tex["fm_neon.png"], rough=0.4, emission=5.0, alpha=True)

    objs = []
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    floor = bpy.context.active_object; floor.name = "FM_FloorPlane"; floor.data.materials.append(m_floor)
    objs.append(floor)

    cy, back_y, side_x, ceil_z = 6.1, 12.0, 9.0, 6.0
    objs.append(add_box("FM_BackWall", (2 * side_x + 1, 0.3, ceil_z), (0, back_y + 0.15, ceil_z / 2), m_wall))
    objs.append(add_box("FM_LeftWall", (0.3, 40, ceil_z), (-side_x - 0.15, 0, ceil_z / 2), m_wall))
    objs.append(add_box("FM_RightWall", (0.3, 40, ceil_z), (side_x + 0.15, 0, ceil_z / 2), m_wall))
    objs.append(add_box("FM_FrontWall", (2 * side_x + 1, 0.3, ceil_z), (0, -19.85, ceil_z / 2), m_wall))
    objs.append(add_box("FM_CeilingSlab", (2 * side_x + 1, 40, 0.3), (0, 0, ceil_z + 0.15), m_ceiling))

    # neon strips: two tiers round the room + two ceiling runs
    for i, z in enumerate((5.2, 5.65)):
        inset = 0.02 + i * 0.0
        objs.append(add_box("FM_NeonBack%d" % i, (2 * side_x, 0.05, 0.055), (0, back_y - inset, z), m_neon))
        objs.append(add_box("FM_NeonLeft%d" % i, (0.05, 30, 0.055), (-side_x + inset, back_y - 15, z), m_neon))
        objs.append(add_box("FM_NeonRight%d" % i, (0.05, 30, 0.055), (side_x - inset, back_y - 15, z), m_neon))
    for i, x in enumerate((-5.6, -2.8, 2.8, 5.6)):
        objs.append(add_box("FM_NeonCeil%d" % i, (0.06, 15, 0.05), (x, back_y - 7.5, ceil_z - 0.03), m_neon))
    objs.append(add_box("FM_NeonCeilCross", (11.2, 0.06, 0.05), (0, back_y - 3.2, ceil_z - 0.03), m_neon))
    for i, (x, y) in enumerate(((2.2, 4.4), (-3.9, 7.5), (4.8, 9.6), (-1.6, 2.4))):
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.13, depth=0.03, location=(x, y, ceil_z - 0.02))
        d = bpy.context.active_object; d.name = "FM_CeilSpot%d" % i; d.data.materials.append(m_spot); objs.append(d)

    # wall sign
    sign_w, sign_x = 2.3, -3.05
    img = bpy.data.images.load(tex["fm_neon.png"], check_existing=True)
    sign_h = sign_w * img.size[1] / img.size[0]
    objs.append(add_quad("FM_WallSign", (-sign_w / 2 + sign_x, back_y - 0.06), (sign_w / 2 + sign_x, back_y - 0.06),
                         3.7 - sign_h * 0.5, 3.7 + sign_h * 0.5, m_sign, uv_metric=False))

    # octagon cage
    Rc, plat_h, post_top = 3.35, 0.28, 1.86
    ang = [math.radians(22.5 + 45 * i) for i in range(8)]
    pts = [(Rc * math.cos(a), cy + Rc * math.sin(a)) for a in ang]
    plat_r = Rc + 0.42
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=plat_r, depth=plat_h, location=(0, cy, plat_h / 2),
                                        rotation=(0, 0, math.radians(22.5)))
    plat = bpy.context.active_object; plat.name = "FM_Platform"
    plat.data.materials.append(m_pad); plat.data.materials.append(m_canvas)
    for p in plat.data.polygons:
        p.material_index = 1 if p.normal.z > 0.9 else 0
    objs.append(plat)
    for i, (x, y) in enumerate(pts):
        objs.append(add_cyl("FM_Post%d" % i, (x, y, plat_h), (x, y, post_top), 0.115, m_pad))
        x2, y2 = pts[(i + 1) % 8]
        for j, (z, rad) in enumerate(((post_top - 0.05, 0.07), (plat_h + 0.1, 0.055))):
            objs.append(add_cyl("FM_Rail%d_%d" % (i, j), (x, y, z), (x2, y2, z), rad, m_pad, verts=14))
        objs.append(add_quad("FM_Fence%d" % i, (x, y), (x2, y2), plat_h + 0.1, post_top - 0.05, m_fence))
    # banners on the three camera-facing panels (indices of sides whose normal points to -Y)
    for i in range(8):
        x, y = pts[i]; x2, y2 = pts[(i + 1) % 8]
        mid = Vector(((x + x2) / 2, (y + y2) / 2 - cy, 0))
        nrm = mid.normalized()
        if nrm.y < -0.9:
            pa, pb = sorted([(x, y), (x2, y2)])
            objs.append(add_quad("FM_BannerMain", pa, pb, 0.98, 1.74, m_banner, uv_metric=False, offset=0.03))
    for i, (x, y) in enumerate(pts):
        if y < cy:  # camera-facing posts get a branded pad
            d = Vector((x, y - cy, 0)).normalized()
            t = Vector((-d.y, d.x, 0))
            a = Vector((x, y, 0)) + d * 0.125 - t * 0.085
            b = Vector((x, y, 0)) + d * 0.125 + t * 0.085
            objs.append(add_quad("FM_PostPad%d" % i, (a.x, a.y), (b.x, b.y), plat_h + 0.2, post_top - 0.14,
                                 m_post_banner, uv_metric=False))

    # lighting
    red_l = (1.0, 0.045, 0.05)
    lights = [
        add_area("FM_Key", (-2.6, -3.6, 3.7), (0, 0, 1.15), 1900, (1.0, 0.97, 0.94), 2.6),
        add_area("FM_Fill", (3.0, -3.2, 1.6), (0, 0, 1.0), 420, (0.82, 0.88, 1.0), 2.2),
        add_area("FM_RimL", (-2.9, 2.3, 2.5), (0, 0, 1.35), 300, red_l, 1.3),
        add_area("FM_RimR", (3.1, 2.5, 2.3), (0, 0, 1.35), 300, red_l, 1.3),
        add_area("FM_CageGlow", (0, cy, 3.9), (0, cy, 0), 820, red_l, 4.2),
        add_area("FM_FloorWash", (0, 1.6, 2.6), (0, -0.2, 0), 16, red_l, 3.0),
    ]
    # the red accent lights colour the scene but must not paint large specular
    # blobs on the glossy floor in front of the camera (titles sit there)
    for ob, k in zip(lights, (1.0, 0.6, 0.45, 0.45, 0.12, 0.1)):
        ob.data.specular_factor = k
    # soft neutral room light: makes walls, ceiling and floor read as a real dark gym instead of a black void.
    # 0 = off (the look of the first version); scale it per preset with "lights": {"FM_Ambient": k}
    amb = float(A.get("ambient", 0.0))
    if amb > 0:
        am = add_area("FM_Ambient", (0, 3.0, ceil_z - 0.25), (0, 3.0, 0), amb, (0.92, 0.95, 1.0), 16.0, size_y=26.0)
        am.data.specular_factor = 0.25
        am.data.use_shadow = False
        lights.append(am)
    sp = bpy.data.lights.new("FM_Top", 'SPOT')
    sp.energy, sp.spot_size, sp.spot_blend, sp.color = 1100, math.radians(58), 0.7, (1.0, 0.96, 0.92)
    sp.shadow_soft_size = 0.35
    so = bpy.data.objects.new("FM_Top", sp); bpy.context.scene.collection.objects.link(so)
    so.location = (0.2, -0.4, 4.4)
    so.rotation_euler = (Vector((0, 0, 1.0)) - Vector(so.location)).to_track_quat('-Z', 'Y').to_euler()
    lights.append(so)

    world = bpy.data.worlds.new("FM_World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.004, 0.0015, 0.002, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    bpy.context.scene.world = world

    coll = bpy.data.collections.new("FM_Arena")
    bpy.context.scene.collection.children.link(coll)
    for o in objs + lights:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    return coll


def main():
    args = args_after_dashes()
    out = args.get("out", os.path.join(ROOT, "assets", "fm_base.blend"))
    with open(args["brand"], "r", encoding="utf-8-sig") as fh:
        brand = json.load(fh)
    tex_dir = args.get("textures", os.path.join(ROOT, "assets", "textures"))
    tex = {n: os.path.join(tex_dir, n) for n in os.listdir(tex_dir)}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    arm, body, gear = build_character(brand["character"], tex)
    char_coll = bpy.data.collections.new("FM_Character")
    scene.collection.children.link(char_coll)
    for o in [arm, body] + gear:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        char_coll.objects.link(o)
    if not args.get("no-arena"):
        build_arena(brand, tex)

    cam_data = bpy.data.cameras.new("FM_Camera")
    cam = bpy.data.objects.new("FM_Camera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene["fm_brand_height"] = float(brand["character"].get("height", 1.8))
    bpy.ops.file.pack_all()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    print("FM_BASE_SAVED", out)


if __name__ == "__main__":
    main()
