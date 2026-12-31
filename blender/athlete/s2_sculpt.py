"""Stage 2: mannequin head, anatomical sculpt, exact measurements.

    blender -b build/s1.blend --python s2_sculpt.py

Writes build/s2.blend with FM_Body (game mesh: base cage subdivided once) and FM_BodyHigh (dense sculpt with the same UVs
for the normal map), plus build/measure.json."""
import json
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa
from anatomy import Anatomy

body, arm = bpy.data.objects["FM_Body"], bpy.data.objects["FM_Rig"]
H = {b.name: np.array(b.head_local) for b in arm.data.bones}
T = {b.name: np.array(b.tail_local) for b in arm.data.bones}

# --------------------------------------------------------------------------- head
# rings from the neck upwards, measured on the reference sheet (front, back and side silhouettes, metres at 1.85 m):
# front (y, z) | side (half width, y, z) | back (y, z) | squareness of the section
RINGS = [   # chin 2.4 cm behind the brow, jaw edge rising to the ears, underside tucked behind it (read from the close-ups)
    ((-.0880, 1.6000), (.0640, -.035, 1.638), (.0245, 1.642), 2.0),
    ((-.0935, 1.6260), (.0650, -.037, 1.672), (.0230, 1.660), 2.0),
    ((-.1180, 1.6240), (.0660, -.041, 1.677), (.0222, 1.677), 1.92),
    ((-.1365, 1.6205), (.0672, -.046, 1.680), (.0224, 1.691), 1.90),
    ((-.1462, 1.6275), (.0690, -.050, 1.686), (.0250, 1.704), 1.94),
    ((-.1527, 1.6455), (.0732, -.054, 1.696), (.0300, 1.7165), 2.00),
    ((-.1585, 1.6685), (.0765, -.057, 1.709), (.0355, 1.7305), 2.04),
    ((-.1632, 1.6920), (.0792, -.059, 1.723), (.0395, 1.7455), 2.08),
    ((-.1664, 1.7160), (.0814, -.061, 1.738), (.0412, 1.7620), 2.10),
    ((-.1670, 1.7400), (.0826, -.062, 1.755), (.0402, 1.7785), 2.10),
    ((-.1650, 1.7630), (.0824, -.062, 1.772), (.0360, 1.7945), 2.08),
    ((-.1602, 1.7850), (.0796, -.061, 1.789), (.0272, 1.8095), 2.05),
    ((-.1505, 1.8045), (.0740, -.060, 1.8050), (.0170, 1.8225), 2.0),
    ((-.1375, 1.8230), (.0675, -.058, 1.8218), (.0060, 1.8350), 2.0),
    ((-.1190, 1.8380), (.0563, -.057, 1.8365), (-.0070, 1.8435), 2.0),
]


CROWN = 1.8530      # a little high: subdivision pulls the top down


def neck_loop(bm):
    """The closed edge loop under the jaw (front z ~ 1.568, 42 vertices)."""
    best = None
    for v in bm.verts:
        if abs(v.co.x) < 1e-4 and v.co.y < -0.06 and 1.55 < v.co.z < 1.60:
            for e in v.link_edges:
                o = e.other_vert(v)
                if o.co.x <= 1e-4:
                    continue
                loop, cur = [v, o], e
                while loop[-1] is not v and len(loop) < 80 and len(loop[-1].link_edges) == 4:
                    x = loop[-1]
                    nxt = [f for f in x.link_edges if not (set(f.link_faces) & set(cur.link_faces))]
                    if len(nxt) != 1:
                        break
                    cur = nxt[0]; loop.append(cur.other_vert(x))
                if loop[-1] is v and len(loop) == 43:
                    s = abs(v.co.z - 1.568)
                    if best is None or s < best[0]:
                        best = (s, loop[:-1])
    return best[1]


def new_head():
    me = body.data
    bm = bmesh.new(); bm.from_mesh(me)
    lay = bm.faces.layers.int.new("fm_head")          # (adding a layer invalidates element references: do it first)
    bm.verts.layers.deform.verify()
    loop = neck_loop(bm)
    ring_edges = {frozenset((loop[i], loop[(i + 1) % len(loop)])) for i in range(len(loop))}
    # flood the head side of the loop
    seed = max(bm.faces, key=lambda f: f.calc_center_median().z)
    todo, head = [seed], {seed}
    while todo:
        f = todo.pop()
        for e in f.edges:
            if frozenset(e.verts) in ring_edges:
                continue
            for g in e.link_faces:
                if g not in head:
                    head.add(g); todo.append(g)
    # eyes, teeth and tongue are separate islands of the base mesh: drop them with the head
    main_ = {loop[0]}; todo = [loop[0]]
    while todo:
        v = todo.pop()
        for e in v.link_edges:
            o = e.other_vert(v)
            if o not in main_:
                main_.add(o); todo.append(o)
    stray = [v for v in bm.verts if v not in main_]
    keepset = set(loop)
    kill = [v for v in {v for f in head for v in f.verts} if v not in keepset] + stray
    bmesh.ops.delete(bm, geom=list(set(kill)), context='VERTS')
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.is_valid and all(v in keepset for v in f.verts)], context='FACES_ONLY')
    n = len(loop)
    P = np.array([v.co[:] for v in loop]); c = np.array([0.0, 0.5 * (P[:, 1].min() + P[:, 1].max())])
    phi0 = np.arctan2(P[:, 0], -(P[:, 1] - c[1]))            # 0 = front, 90 = left side
    phi1 = 2 * np.pi * np.arange(n) / n * np.sign(phi0[1] if abs(phi0[1]) > 1e-6 else 1)
    phi1 = np.where(phi1 > np.pi, phi1 - 2 * np.pi, phi1); phi1 = np.where(phi1 < -np.pi, phi1 + 2 * np.pi, phi1)
    dphi = (phi1 - phi0 + np.pi) % (2 * np.pi) - np.pi
    prev, rows = loop, []
    neck_faces = []
    for j, (F, S, B, e) in enumerate(RINGS):
        ph = phi0 + dphi * smooth01(-1, 6, j)
        cs, sn = np.cos(ph), np.sin(ph)
        q = 2.0 / e
        x = S[0] * np.sign(sn) * np.abs(sn) ** q
        fr = cs >= 0
        y = np.where(fr, S[1] + (F[0] - S[1]) * np.abs(cs) ** q, S[1] + (B[0] - S[1]) * np.abs(cs) ** q)
        z = np.where(fr, S[2] + (F[1] - S[2]) * cs ** 2, S[2] + (B[1] - S[2]) * cs ** 2)
        row = [bm.verts.new((x[i], y[i], z[i])) for i in range(n)]
        for i in range(n):
            neck_faces.append(bm.faces.new((prev[i], prev[(i + 1) % n], row[(i + 1) % n], row[i])))
        prev = row; rows.append(row)
    # crown: a 10 x 11 quad grid inside the last ring (42 = 2 x (10 + 11)), centred on the face so both halves mirror
    A_, B_ = 10, 11
    P_ = lambda i: prev[i % n]                         # noqa: E731
    V = {}
    for i in range(A_ + 1):
        V[i, 0] = P_(i - 5); V[i, B_] = P_(26 - i)
    for j in range(B_ + 1):
        V[A_, j] = P_(5 + j); V[0, j] = P_(37 - j)
    C_ = {k: np.array(v.co) for k, v in V.items()}
    capv = set()
    for i in range(1, A_):
        for j in range(1, B_):
            u, w = i / A_, j / B_
            q = ((1 - u) * C_[0, j] + u * C_[A_, j] + (1 - w) * C_[i, 0] + w * C_[i, B_]
                 - (1 - u) * (1 - w) * C_[0, 0] - u * (1 - w) * C_[A_, 0] - (1 - u) * w * C_[0, B_] - u * w * C_[A_, B_])
            V[i, j] = bm.verts.new(q); capv.add(V[i, j])
    cap = [bm.faces.new((V[i, j], V[i + 1, j], V[i + 1, j + 1], V[i, j + 1])) for i in range(A_) for j in range(B_)]
    R = np.array([v.co[:] for v in prev]); cc = np.array([0.0, 0.5 * (R[:, 1].min() + R[:, 1].max())])
    ang = np.arctan2(R[:, 0], -(R[:, 1] - cc[1])); o_ = np.argsort(ang)
    ring_ed = {e for v in prev for e in v.link_edges if e.other_vert(v) in set(prev)}
    for _ in range(60):                               # even out the grid, then lift it onto the dome
        new = {v: sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) for v in capv}
        for v, c_ in new.items():
            v.co = v.co.lerp(c_, 0.5)
    for v in capv:
        d = np.array(v.co[:2]) - cc; th = np.arctan2(d[0], -d[1])
        rmax = np.interp(th, ang[o_], np.linalg.norm(R[:, :2] - cc, axis=1)[o_], period=2 * np.pi)
        zr = np.interp(th, ang[o_], R[:, 2][o_], period=2 * np.pi)
        r = min(1.0, float(np.linalg.norm(d)) / rmax)
        v.co.z = CROWN - (CROWN - zr) * r ** 2.0
    top = list(capv) + rows[-1] + rows[-2]
    for _ in range(6):
        new = {v: sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) for v in top}
        for v, c_ in new.items():
            v.co = v.co.lerp(c_, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # skin weights: neck_01 below the skull, head above it (blended over the jaw line)
    dl = bm.verts.layers.deform.verify(); gi = {g.name: g.index for g in body.vertex_groups}
    newv = {v for r in rows for v in r} | capv
    axis_a, axis_b = H["neck_01"], H["head"]
    for v in newv:
        t = (np.array(v.co) - axis_a) @ unit(axis_b - axis_a) / np.linalg.norm(axis_b - axis_a)
        front = smooth01(-0.075, -0.115, v.co.y)
        w = float(np.clip(smooth01(0.42, 0.98, t) + front * smooth01(0.02, 0.35, t), 0, 1))
        v[dl].clear(); v[dl][gi["head"]] = w; v[dl][gi["neck_01"]] = 1.0 - w
    # relax the join
    ring_all = [v for r in rows[:4] for v in r] + loop
    near = set(ring_all) | {e.other_vert(v) for v in loop for e in v.link_edges}
    for _ in range(3):
        bmesh.ops.smooth_vert(bm, verts=[v for v in near if v.co.y > -0.115], factor=0.35, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    # mark the head faces for the UV stage
    for f in neck_faces + list(cap):
        f[lay] = 1
    print("FM_HEAD rings %d, cap faces %d, tris %d" % (len(RINGS), len(cap), sum(len(f.verts) != 4 for f in bm.faces)))
    bm.to_mesh(me); bm.free(); me.update()


def arrays(me):
    n = len(me.vertices)
    co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("vertices", tri); tri = tri.reshape(-1, 3)
    return co, ed, tri


def group_weights(ob, names):
    gi = {g.index: g.name for g in ob.vertex_groups}
    out = {k: np.zeros(len(ob.data.vertices)) for k in names}
    for v in ob.data.vertices:
        for g in v.groups:
            nm = gi[g.group]
            if nm in out:
                out[nm][v.index] = g.weight
    return out


def subdivide(ob, levels):
    for o in bpy.context.scene.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new("S", 'SUBSURF'); m.levels = m.render_levels = levels; m.boundary_smooth = 'PRESERVE_CORNERS'
    bpy.ops.object.modifier_move_to_index(modifier=m.name, index=0)
    bpy.ops.object.modifier_apply(modifier=m.name)


GROUPS = [g.name for g in body.vertex_groups if g.name in H]


def regions(ob):
    W = group_weights(ob, GROUPS)
    get = lambda *n: np.clip(sum(W.get(k, 0) for k in n), 0, 1)     # noqa: E731
    r = {}
    for s in "lr":
        r["upperarm_" + s] = np.clip(get("upperarm_" + s, "clavicle_" + s, "lowerarm_" + s) * 1.6, 0, 1)
        r["lowerarm_" + s] = np.clip(get("lowerarm_" + s, "upperarm_" + s) * 1.6, 0, 1)
        r["thigh_" + s] = np.clip(get("thigh_" + s, "calf_" + s) * 1.6, 0, 1)
        r["calf_" + s] = np.clip(get("calf_" + s, "thigh_" + s) * 1.6 - 1.2 * get("foot_" + s), 0, 1)
    tr = np.clip(get("spine_01", "spine_02", "spine_03", "pelvis", "clavicle_l", "clavicle_r", "neck_01") * 1.6
                 - 0.8 * get("upperarm_l", "upperarm_r"), 0, 1)
    r["front"] = r["back"] = tr
    return r, W


# Limb girths (cm): (bone, zone along the bone, target). Biceps is the brief's number, the others are read from the sheet.
GIRTH = [("upperarm", (0.42, 0.80), SPEC["biceps"]), ("lowerarm", (0.12, 0.45), 36.5), ("thigh", (0.28, 0.55), 60.5), ("calf", (0.14, 0.42), 43.5)]


def limb_slice(co, ed, bone, t, rad):
    a, b = H[bone], T[bone]
    ax = unit(b - a); r = co - a; q = r @ ax
    ok = np.linalg.norm(r - np.outer(q, ax), axis=1) < rad
    return 100 * tape(co, ed[ok[ed].all(1)], a + (b - a) * t, b - a)


def trunk_edges(co, ed):
    a, b = H["upperarm_l"], T["upperarm_l"]
    X = np.stack([np.abs(co[:, 0]), co[:, 1], co[:, 2]], 1) - a
    bad = (X @ unit(b - a) > 0.02) & (np.abs(co[:, 0]) > a[0] - 0.03)
    return ed[~bad[ed].any(1)]


def measure(co, ed):
    m = {}
    ted = trunk_edges(co, ed)
    zs = np.arange(1.30, 1.402, 0.01)
    p = [100 * tape(co, ted, (0, 0, z), (0, 0, 1)) for z in zs]
    m["chest"], m["chest_z"] = max(p), float(zs[int(np.argmax(p))])
    zs = np.arange(1.08, 1.24, 0.01)
    p = [100 * tape(co, ted, (0, 0, z), (0, 0, 1)) for z in zs]
    m["waist"], m["waist_z"] = min(p), float(zs[int(np.argmin(p))])
    for bone, zone, _ in GIRTH:
        m[bone] = max(limb_slice(co, ed, bone + "_l", t, {"upperarm": .10, "lowerarm": .09, "thigh": .14, "calf": .11}[bone]) for t in np.linspace(*zone, 7))
    m["height"] = 100 * np.ptp(co[:, 2])
    mid = co[np.abs(co[:, 0]) < 0.004]
    m["inseam"] = 100 * (mid[(mid[:, 2] > 0.6) & (mid[:, 2] < 1.0)][:, 2].min() - co[:, 2].min())
    chin = co[(np.abs(co[:, 0]) < 0.02) & (co[:, 1] < -0.12) & (co[:, 2] > 1.58)]
    m["head"] = 100 * (co[:, 2].max() - chin[:, 2].min())
    f = co[(co[:, 2] < 0.09) & (co[:, 0] > 0)]; fd = unit((T["ball_l"] - H["foot_l"]) * [1, 1, 0]); m["foot"] = 100 * np.ptp(f @ fd)
    # arm span in a T-pose: shoulder joints + straight arms + hands
    wr, el, sh = H["hand_l"], H["lowerarm_l"], H["upperarm_l"]
    hd = unit(T["middle_03_l"] - wr); tip = co[(co[:, 0] > 0.42)]
    m["span"] = 200 * (sh[0] + np.linalg.norm(el - sh) + np.linalg.norm(wr - el) + ((tip - wr) @ hd).max())
    # shoulder width as a tailor measures it: over the back, from shoulder point to shoulder point
    zc = sh[2] + 0.012
    S = slice_points(co, ed, (0, 0, zc), (0, 0.18, 1)); S = S[(np.abs(S[:, 0]) <= sh[0] + 0.027) & (S[:, 1] > sh[1] - 0.005)]
    hull = S[np.argsort(S[:, 0])]
    up = []
    for q in hull[:, :2]:
        while len(up) >= 2 and (up[-1][0] - up[-2][0]) * (q[1] - up[-2][1]) - (up[-1][1] - up[-2][1]) * (q[0] - up[-2][0]) >= 0:
            up.pop()
        up.append(q)
    m["shoulder"] = 100 * float(np.linalg.norm(np.diff(np.array(up), axis=0), axis=1).sum())
    d = np.abs(co[:, 2] - (sh[2] - 0.05)) < 0.02
    m["deltoid_to_deltoid"] = 200 * co[d & (np.abs(co[:, 0]) < sh[0] + 0.10)][:, 0].max()
    m["neck"] = 100 * tape(co, ed[(co[ed][:, :, 2] > 1.5).all(1)], (0, 0, 1.585), (0, -0.35, 1))
    return {k: round(float(v), 2) for k, v in m.items()}


def main():
    new_head()
    cage = body.data
    # ---- the mannequin has no nipples, navel or genitals: relax the trunk, keep its volume
    co, ed, tri = arrays(cage); n = len(co); deg = degrees_of(ed, n)
    R, W = regions(body)
    trunk = R["front"] * (1 - smooth01(1.50, 1.56, co[:, 2]))
    front = smooth01(0.02, -0.05, co[:, 1])
    m = np.clip(trunk * (0.35 + 0.65 * front) * smooth01(0.84, 0.90, co[:, 2]), 0, 1)
    crotch = (np.abs(co[:, 0]) < 0.07) * smooth01(1.02, 0.96, co[:, 2]) * smooth01(0.80, 0.86, co[:, 2]) * (co[:, 1] < 0.03)
    m = np.maximum(m, crotch)[:, None]
    for _ in range(45):
        co = co + (neighbours_mean(co, ed, deg) - co) * 0.5 * m
        co = co + (neighbours_mean(co, ed, deg) - co) * -0.52 * m          # Taubin step: removes detail without shrinking
    for _ in range(6):
        co = co + (neighbours_mean(co, ed, deg) - co) * 0.5 * m
    # trapezius: the slope from the neck to the shoulder sits higher than on the base body
    side = np.maximum(smooth01(0.025, 0.070, np.abs(co[:, 0])), smooth01(-0.060, 0.000, co[:, 1]))
    co[:, 2] += 0.025 * smooth01(1.455, 1.548, co[:, 2]) * (1 - smooth01(1.585, 1.640, co[:, 2])) * side * (1 - smooth01(0.19, 0.25, np.abs(co[:, 0])))
    # read from the side views of the sheet: round, deep deltoids and a full upper back
    a_, b_ = H["upperarm_l"], T["upperarm_l"]; ax_, L_ = unit(b_ - a_), np.linalg.norm(b_ - a_); X = co * np.where(co[:, :1] < 0, [-1.0, 1, 1], [1.0, 1, 1])
    t_ = (X - a_) @ ax_ / L_
    g_ = smooth01(-0.30, 0.02, t_) * (1 - smooth01(0.20, 0.46, t_)) * smooth01(a_[0] - 0.055, a_[0] + 0.012, X[:, 0])
    co[:, 1] += 0.30 * g_ * (co[:, 1] - a_[1])
    co[:, 1] += 0.026 * np.exp(-((co[:, 2] - 1.49) / 0.07) ** 2) * smooth01(-0.02, 0.045, co[:, 1]) * (1 - smooth01(0.13, 0.215, np.abs(co[:, 0])))
    co = 0.5 * (co + mirror_of(co))                                       # exact symmetry
    cage.vertices.foreach_set("co", co.ravel()); cage.update()

    high = body.copy(); high.data = cage.copy(); high.name = "FM_BodyHigh"
    bpy.context.scene.collection.objects.link(high)
    subdivide(body, 1); subdivide(high, 3)
    smooth_body = BVHTree.FromPolygons([Vector(c) for c in arrays(body.data)[0]], [p.vertices[:] for p in body.data.polygons])

    def cast(o, d):
        hit = smooth_body.ray_cast(Vector(o), Vector(d))
        return None if hit[0] is None else np.array(hit[0])
    ana = Anatomy(H, T, cast)

    # ---- sculpt both meshes with the same function; the girth corrections are solved on the game mesh
    lo, hi = Sculpt(body, ana), Sculpt(high, ana)
    corr = {b: 1.0 for b, _, _ in GIRTH}; tk = np.ones(2)
    for it in range(5):
        c = lo.shape(corr, tk); mm = measure(c, lo.ed)
        err = {b: tg / mm[b] for b, _, tg in GIRTH}
        ec, ew = SPEC["chest"] / mm["chest"], SPEC["waist"] / mm["waist"]
        print("FM_FIT", it, {k: mm[k] for k in ("chest", "chest_z", "waist", "waist_z", "upperarm", "lowerarm", "thigh", "calf", "shoulder")})
        if max(abs(v - 1) for v in list(err.values()) + [ec, ew]) < 0.0015:
            break
        for b in corr:
            corr[b] *= err[b] ** 1.05
        tk *= np.array([ec, ew]) ** 1.05
    at = body.data.attributes.new("base_co", 'FLOAT_VECTOR', 'POINT')
    at.data.foreach_set("vector", lo.co.astype(np.float32).ravel())
    json.dump({"corr": corr, "tk": list(map(float, tk))}, open(os.path.join(WORK, "sculpt.json"), "w"))
    for s, ob in ((lo, body), (hi, high)):
        c = s.shape(corr, tk)
        ob.data.vertices.foreach_set("co", c.ravel()); ob.data.update()
    # the gloves of the sheet are broad: the hand widens from the wrist on, joints included
    for ob in (body, high):
        c = arrays(ob.data)[0]; ob.data.vertices.foreach_set("co", widen_hands(c).ravel()); ob.data.update()
    bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode='EDIT')
    for eb in arm.data.edit_bones:
        if eb.name.split("_")[0] in ("thumb", "index", "middle", "ring", "pinky"):
            q = widen_hands(np.array([eb.head[:], eb.tail[:]])); eb.use_connect = False; eb.head, eb.tail = Vector(q[0]), Vector(q[1])
    bpy.ops.object.mode_set(mode='OBJECT')
    for b in arm.data.bones:
        H[b.name], T[b.name] = np.array(b.head_local), np.array(b.tail_local)
    mm = measure(arrays(body.data)[0], lo.ed)
    print("FM_MEASURE", json.dumps(mm))
    json.dump({"spec": SPEC, "measured": mm}, open(os.path.join(WORK, "measure.json"), "w"), indent=1)
    for ob in (body, high):
        for p in ob.data.polygons:
            p.use_smooth = True
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "s2.blend"))
    hm = high.data; bpy.data.objects.remove(high); bpy.data.meshes.remove(hm)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "s2_low.blend"), copy=True)
    print("FM_S2_SAVED", len(body.data.vertices))


HAND0 = {k: H[k + "_l"].copy() for k in ("hand", "middle_01", "index_01", "pinky_01")}


def widen_hands(co):
    """Scales the hands across the palm (HAND_WIDE) and through it (1.10); the length stays, so the arm span does too."""
    w = HAND0["hand"]; k = unit(HAND0["middle_01"] - w); a = HAND0["index_01"] - HAND0["pinky_01"]; a = unit(a - k * float(a @ k)); n = np.cross(k, a)
    m = np.where(co[:, :1] < 0, [-1.0, 1, 1], [1.0, 1, 1]); X = co * m; r = X - w; u = r @ k
    f = smooth01(-0.085, 0.015, u) * (np.linalg.norm(r, axis=1) < 0.26) * (X[:, 0] > 0.40)
    X = X + ((HAND_WIDE - 1) * f * (r @ a))[:, None] * a + (0.10 * f * (r @ n))[:, None] * n
    return X * m


def mirror_of(co):
    from mathutils.kdtree import KDTree
    t = KDTree(len(co))
    for i, c in enumerate(co):
        t.insert(c, i)
    t.balance()
    j = np.array([t.find((-c[0], c[1], c[2]))[1] for c in co])
    out = co[j].copy(); out[:, 0] *= -1
    out[np.linalg.norm(out - co, axis=1) > 0.012] = co[np.linalg.norm(out - co, axis=1) > 0.012]
    return out


class Sculpt:
    def __init__(self, ob, ana):
        self.co, self.ed, self.tri = arrays(ob.data)
        self.R, _ = regions(ob)
        self.deg = degrees_of(self.ed, len(self.co))
        nr = vertex_normals(self.co, self.tri)
        for _ in range(4 if len(self.co) < 100000 else 14):
            nr = nr + neighbours_mean(nr, self.ed, self.deg)
            nr /= np.linalg.norm(nr, axis=1)[:, None]
        self.n = nr
        h = ana.height(self.co, nr, lambda tag: self.R[tag])
        for _ in range(1 if len(self.co) < 100000 else 18):
            h = 0.5 * h + 0.5 * neighbours_mean(h, self.ed, self.deg)
        self.h = h
        self.limb = {}
        for b, zone, _ in GIRTH:
            for s in "lr":
                a, e = H[b + "_" + s], T[b + "_" + s]; ax = unit(e - a); L = np.linalg.norm(e - a)
                r = self.co - a; t = (r @ ax) / L; rad = r - np.outer(t * L, ax)
                prof = {"upperarm": smooth01(0.12, 0.50, t) * (1 - smooth01(0.80, 1.05, t)), "lowerarm": smooth01(-0.12, 0.14, t) * (1 - smooth01(0.45, 0.95, t)),
                        "thigh": smooth01(0.06, 0.34, t) * (1 - smooth01(0.62, 1.0, t)), "calf": smooth01(-0.08, 0.16, t) * (1 - smooth01(0.42, 0.9, t))}[b]
                w = self.R[b + "_" + s] * prof * (np.linalg.norm(rad, axis=1) < 0.16)
                self.limb[b + "_" + s] = (w, rad)

    def shape(self, corr, tk):
        c = self.co + self.n * self.h[:, None]
        for key, (w, rad) in self.limb.items():
            c = c + rad * ((corr[key[:-2]] - 1) * w)[:, None]
        z = self.co[:, 2]; tr = self.R["front"] * smooth01(0.98, 1.08, z) * (1 - smooth01(1.42, 1.52, z))
        k = np.interp(z, [1.18, 1.32], [tk[1], tk[0]]) - 1
        c[:, 0] += self.co[:, 0] * k * tr
        c[:, 1] += (self.co[:, 1] + 0.012) * k * tr
        return c


if __name__ == "__main__":
    main()
