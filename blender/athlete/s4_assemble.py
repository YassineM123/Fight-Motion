"""Stage 4: assemble, unwrap, dense normal source, ambient occlusion, export for the texture painter.

    blender -b build/s2_low.blend --python s4_assemble.py -- Body        (one process per part, they can run side by side)

Parts: Body Shirt Shorts Gloves ShinGuards. Writes build/s4_<part>.blend and build/paint_<part>.npz."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json
import time
from garment import *  # noqa
import s2_sculpt as S2
from anatomy import Anatomy

T0 = time.time()
KEY = sys.argv[sys.argv.index('--') + 1]
SK = Skin(); H, T = SK.H, SK.T
body, arm = SK.ob, SK.arm
for f in ("s3_cloth", "s3_gloves", "s3_shin"):
    with bpy.data.libraries.load(os.path.join(WORK, f + ".blend")) as (a, b):
        b.objects = list(a.objects)
    for o in b.objects:
        bpy.context.scene.collection.objects.link(o)
OB = {k: bpy.data.objects["FM_" + k] for k in ("Body", "Shirt", "Shorts", "Gloves", "ShinGuards")}


def get(ob, attr="co"):
    n = len(ob.data.vertices); a = np.empty(n * 3)
    ob.data.vertices.foreach_get(attr, a); return a.reshape(-1, 3)


def vec_attr(ob, name):
    if name not in ob.data.attributes:
        return None
    a = np.empty(len(ob.data.vertices) * 3, np.float32); ob.data.attributes[name].data.foreach_get("vector", a); return a.reshape(-1, 3)


# ---- skin under the kit is pulled in, so nothing pokes through the cloth while the body stays one closed surface
gear = [k for k in OB if k != "Body"]
BV = {k: BVHTree.FromPolygons([Vector(c) for c in get(OB[k])], [p.vertices[:] for p in OB[k].data.polygons]) for k in OB}
co, nr = get(body), get(body, "normal")
hid = np.zeros(len(co))
for i in range(len(co)):
    o, d = Vector(co[i] - nr[i] * 0.004), Vector(nr[i])
    if any(BV[k].ray_cast(o, d, 0.030)[0] is not None for k in gear):
        hid[i] = 1.0
ed = np.array([e.vertices[:] for e in body.data.edges]); deg = degrees_of(ed, len(co))
# the step fades in well inside the garments: 1.5 cm from a tight edge, 4 cm from the loose hem of the shorts
from mathutils.kdtree import KDTree                                       # noqa: E402
vis = np.where(hid == 0)[0]; kd = KDTree(len(vis))
for j, i in enumerate(vis):
    kd.insert(co[i], j)
kd.balance()
dist = np.array([kd.find(c)[2] if h else 0.0 for c, h in zip(co, hid)])
loose = smooth01(0.90, 0.84, co[:, 2]) * smooth01(0.60, 0.66, co[:, 2]) * (np.abs(co[:, 0]) < 0.30)
hid = np.where(hid > 0, smooth01(0.010 + 0.030 * loose, 0.028 + 0.045 * loose, dist), 0.0)
fing = SK.w(*[f + "_01_" + s for f in ("index", "middle", "ring", "pinky", "thumb") for s in "lr"])
deep = smooth01(1.02, 0.94, co[:, 2]) * smooth01(0.765, 0.82, co[:, 2]) * (np.abs(co[:, 0]) < 0.30)      # hips and groin fold strongly in kicks
sink = hid * (0.0042 - 0.0026 * np.clip(fing, 0, 1) + 0.0115 * deep)
body.data.vertices.foreach_set("co", (co - nr * sink[:, None]).ravel()); body.data.update()
vg = body.vertex_groups.new(name="fm_hidden"); vg.add([int(i) for i in np.where(hid > 0.98)[0]], 1.0, 'REPLACE')
# skin far inside the kit is left out of renders (Mask modifier in s6); the mesh itself stays complete.  Looser openings keep more skin.
vg = body.vertex_groups.new(name="fm_covered"); vg.add([int(i) for i in np.where((hid > 0.98) & (dist > 0.045 + 0.13 * loose) & (fing < 0.01))[0]], 1.0, 'REPLACE')
print("FM_HIDDEN %d of %d skin vertices, %.1fs" % ((hid > 0.98).sum(), len(co), time.time() - T0))


# ---- UV charts: every face gets a panel id; borders between panels become seams
def limb_side(P, N, bone):
    a, e = H[bone], T[bone]; ax = unit(e - a)
    f = np.array([0, -1.0, 0]); f = unit(f - ax * float(f @ ax))
    r = P - a; r = r - np.outer(r @ ax, ax)
    return (r @ f) > 0


def charts(key):
    ob = OB[key]; me = ob.data
    P = np.array([p.center[:] for p in me.polygons]); N = np.array([p.normal[:] for p in me.polygons])
    out = np.zeros(len(P), int)
    if key == "ShinGuards":
        k = np.empty(len(P), np.int32); me.attributes["fkind"].data.foreach_get("value", k)
        pc = vec_attr(ob, "p0"); part = np.array([int(round(pc[p.vertices[0], 2])) for p in me.polygons])
        return part * 4 + (k == 2) * 2 + (P[:, 0] > 0), None
    if key == "Shorts":
        pc = vec_attr(ob, "p0"); arc = np.array([pc[list(p.vertices), 0].mean() for p in me.polygons])
        yy = P[:, 1]
        side = P[:, 0] > 0
        mid = np.where(P[:, 2] < 0.86, yy > np.where(side, 1, 1) * -0.012, arc > 0)
        front = np.where(np.abs(arc) < 0.10, arc < 0, ~mid)
        lip = np.empty(len(P), np.int32); me.attributes["lip"].data.foreach_get("value", lip)          # the folds get their own strips
        return front * 1 + side * 2 + lip * 4, None
    dom = None
    if key == "Gloves":
        p0 = vec_attr(ob, "p0"); s = np.array([p0[list(p.vertices), 2].mean() for p in me.polygons])
        return (s > 0.08) * 1 + (P[:, 0] > 0) * 2, None
    if key == "Shirt":
        for sx, bone, base in ((1, "upperarm_l", 2), (-1, "upperarm_r", 4)):
            a, e = H[bone], T[bone]; ax = unit(e - a)
            t = (P - a) @ ax
            sl = (t > 0.022) & (P[:, 0] * sx > 0.2)
            out[sl] = base + limb_side(P, N, bone)[sl]
        tr = out == 0
        lim = 0.012 - 0.03 * smooth01(1.45, 1.56, P[:, 2])
        out[tr] = (P[tr, 1] < lim[tr]).astype(int)
        return out, None
    # body
    W = SK.W; nm = SK.names
    fw = np.array([W[list(p.vertices)].mean(0) for p in me.polygons])
    g = lambda *n: fw[:, [nm.index(x) for x in n]].sum(1)          # noqa: E731
    score = np.stack([g("head", "neck_01"), g("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r")] +
                     [g("upperarm_" + s, "lowerarm_" + s) for s in "lr"] +
                     [g("hand_" + s, *[f + "_0%d_" % i + s for f in ("index", "middle", "ring", "pinky", "thumb") for i in (1, 2, 3)]) for s in "lr"] +
                     [g("thigh_" + s, "calf_" + s) for s in "lr"] + [g("foot_" + s, "ball_" + s) for s in "lr"], 1)
    r = score.argmax(1)
    half = P[:, 1] < 0.0
    half[r == 0] = P[r == 0, 1] < -0.055 + 0.035 * smooth01(1.66, 1.60, P[r == 0, 2])
    for i, s in ((2, "l"), (3, "r")):
        t = fw[:, nm.index("upperarm_" + s)] > fw[:, nm.index("lowerarm_" + s)]
        half[r == i] = np.where(t, limb_side(P, N, "upperarm_" + s), limb_side(P, N, "lowerarm_" + s))[r == i]
    for i, s in ((4, "l"), (5, "r")):
        w = H["hand_" + s]; k = unit(H["middle_01_" + s] - w); a = unit(H["index_01_" + s] - H["pinky_01_" + s]); n = np.cross(k, a); n = n if n[2] > 0 else -n
        half[r == i] = ((N @ n) > 0.0)[r == i]
    for i, s in ((6, "l"), (7, "r")):
        t = fw[:, nm.index("thigh_" + s)] > fw[:, nm.index("calf_" + s)]
        half[r == i] = np.where(t, limb_side(P, N, "thigh_" + s), limb_side(P, N, "calf_" + s))[r == i]
    for i in (8, 9):
        half[r == i] = (N[:, 2] > -0.45)[r == i]
    return r * 2 + half, None


def clean(ch, me, it=6, small=60):
    """Majority vote over neighbouring faces; islands that are too small join their largest neighbour."""
    ef = {}
    for p in me.polygons:
        for k in p.edge_keys:
            ef.setdefault(k, []).append(p.index)
    adj = [[] for _ in me.polygons]
    for fs in ef.values():
        for a in fs:
            for b in fs:
                if a != b:
                    adj[a].append(b)
    for _ in range(it):
        new = ch.copy()
        for f, nb in enumerate(adj):
            c = np.bincount([ch[x] for x in nb] + [ch[f]])
            if c[ch[f]] <= 2 and c.max() >= 3:
                new[f] = c.argmax()
        ch = new
    for _ in range(6):
        isl = np.full(len(ch), -1); sizes = []
        for f in range(len(ch)):
            if isl[f] >= 0:
                continue
            q = [f]; isl[f] = len(sizes); n = 0
            while q:
                x = q.pop(); n += 1
                for y in adj[x]:
                    if isl[y] < 0 and ch[y] == ch[x]:
                        isl[y] = isl[f]; q.append(y)
            sizes.append(n)
        todo = [i for i, n in enumerate(sizes) if n < small]
        if not todo:
            break
        ts = set(todo); done = False
        for i in todo:
            fs = np.where(isl == i)[0]
            nb = [ch[y] for x in fs for y in adj[x] if isl[y] != i]
            if nb:
                ch[fs] = np.bincount(nb).argmax(); done = True
        if not done:
            break
    return ch, ef


def unwrap(key):
    ob = OB[key]; me = ob.data
    ch, _ = charts(key)
    ch, ef = clean(np.asarray(ch, int), me, small=1 if key == "ShinGuards" else 6 if key == "Shorts" else 60)
    seam = np.zeros(len(me.edges), bool)
    for e in me.edges:
        fs = ef.get(tuple(sorted(e.vertices[:])), ef.get(e.key, []))
        seam[e.index] = len(fs) != 2 or ch[fs[0]] != ch[fs[1]]
    me.edges.foreach_set("use_seam", seam)
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    for o in bpy.context.scene.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.unwrap(method='ANGLE_BASED', fill_holes=True, margin=0.002)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    if key == "ShinGuards":                                         # the hidden inner side needs little texture space
        bpy.ops.object.mode_set(mode='OBJECT')
        k = np.empty(len(me.polygons), np.int32); me.attributes["fkind"].data.foreach_get("value", k)
        uv = me.uv_layers[0].data
        for p in me.polygons:
            if k[p.index] == 2:
                for li in p.loop_indices:
                    uv[li].uv = uv[li].uv * 0.35
        bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, margin_method='FRACTION', margin=0.004)
    bpy.ops.object.mode_set(mode='OBJECT')
    print("FM_UV", key, "charts", len(set(ch)), "%.1fs" % (time.time() - T0))


def ao(key, rays=40, dist=0.35):
    """Ambient occlusion per vertex against the whole outfit (hemisphere ray casts)."""
    ob = OB[key]; P, N = get(ob), get(ob, "normal")
    rng = np.random.default_rng(3); g = (1 + 5 ** 0.5) / 2; i = np.arange(rays)
    z = np.sqrt(1 - (i + 0.5) / rays); ph = 2 * np.pi * i / g; r = np.sqrt(1 - z * z)
    base = np.stack([r * np.cos(ph), r * np.sin(ph), z], 1)
    out = np.ones(len(P)); trees = list(BV2.values()) if key != "Body" else [BV2["Body"]]      # the kit slides over the skin: no baked cloth shadow
    for k in range(len(P)):
        n = N[k]; a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.7 else np.array([0, 1.0, 0])
        u = np.cross(n, a); u /= np.linalg.norm(u); v = np.cross(n, u)
        D = base @ np.stack([u, v, n]); o = Vector(P[k] + n * 0.0012); occ = 0.0
        for d in D:
            d = Vector(d); best = 9.0
            for t in trees:
                q = t.ray_cast(o, d, min(dist, best))
                if q[0] is not None:
                    best = min(best, q[3])
            if best < dist:
                occ += 1.0 - 0.75 * (best / dist)
        out[k] = 1 - occ / rays
    return out


def dense(key, levels):
    """Subdivided copy that carries the UVs: the source of the normal map."""
    src = OB[key]; ob = src.copy(); ob.data = src.data.copy(); bpy.context.scene.collection.objects.link(ob)
    ob.modifiers.clear()
    if key == "Body":
        ob.data.vertices.foreach_set("co", vec_attr(src, "base_co").astype(np.float64).ravel()); ob.data.update()
    for o in bpy.context.scene.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    m = ob.modifiers.new("S", 'SUBSURF'); m.levels = m.render_levels = levels; m.uv_smooth = 'NONE'; m.boundary_smooth = 'PRESERVE_CORNERS'
    bpy.ops.object.modifier_apply(modifier=m.name)
    if key == "Body":
        par = json.load(open(os.path.join(WORK, "sculpt.json")))
        # same strokes as in stage 2, placed on the same smooth body
        sb = BVHTree.FromPolygons([Vector(c) for c in vec_attr(src, "base_co")], [p.vertices[:] for p in src.data.polygons])

        def cast(o, d):
            h = sb.ray_cast(Vector(o), Vector(d)); return None if h[0] is None else np.array(h[0])
        sc = S2.Sculpt(ob, Anatomy(H, T, cast)); c = sc.shape(par["corr"], np.array(par["tk"]))
        ob.data.vertices.foreach_set("co", c.ravel()); ob.data.update()
    return ob


def export(key, lv):
    ob = OB[key]; me = ob.data; me.calc_loop_triangles()
    nl = len(me.loops); nt = len(me.loop_triangles)
    tl = np.empty(nt * 3, np.int32); me.loop_triangles.foreach_get("loops", tl)
    lv_ = np.empty(nl, np.int32); me.loops.foreach_get("vertex_index", lv_)
    uv = np.empty(nl * 2, np.float32); me.uv_layers[0].data.foreach_get("uv", uv)
    me.calc_tangents(uvmap=me.uv_layers[0].name)
    tan = np.empty(nl * 3, np.float32); me.loops.foreach_get("tangent", tan)
    sg = np.empty(nl, np.float32); me.loops.foreach_get("bitangent_sign", sg)
    nrm = np.empty(nl * 3, np.float32); me.loops.foreach_get("normal", nrm)
    d = dict(tri=tl.reshape(-1, 3), lv=lv_, uv=uv.reshape(-1, 2), tan=tan.reshape(-1, 3), sign=sg, nrm=nrm.reshape(-1, 3), co=get(ob).astype(np.float32), ao=AO[key].astype(np.float32))
    for a in ("p0", "p1"):
        v = vec_attr(ob, a)
        if v is not None:
            d[a] = v
    if "fkind" in me.attributes:
        k = np.empty(len(me.polygons), np.int32); me.attributes["fkind"].data.foreach_get("value", k)
        tp = np.empty(nt, np.int32); me.loop_triangles.foreach_get("polygon_index", tp); d["kind"] = k[tp].astype(np.float32)
    me.free_tangents()
    hi = dense(key, lv); m2 = hi.data; m2.calc_loop_triangles()
    nl = len(m2.loops); nt = len(m2.loop_triangles)
    tl = np.empty(nt * 3, np.int32); m2.loop_triangles.foreach_get("loops", tl)
    lv_ = np.empty(nl, np.int32); m2.loops.foreach_get("vertex_index", lv_)
    uv = np.empty(nl * 2, np.float32); m2.uv_layers[0].data.foreach_get("uv", uv)
    d.update(h_tri=tl.reshape(-1, 3), h_lv=lv_, h_uv=uv.reshape(-1, 2), h_co=get(hi).astype(np.float32), h_nrm=get(hi, "normal").astype(np.float32))
    v = vec_attr(hi, "p0")
    if v is not None:
        d["h_p0"] = v
    if key == "Gloves":
        d["K"] = np.float32(ob["K"])
    np.savez(os.path.join(WORK, "paint_%s.npz" % key), **d)
    bpy.data.objects.remove(hi); bpy.data.meshes.remove(m2)
    print("FM_EXPORT", key, "low tris", len(d["tri"]), "dense tris", len(d["h_tri"]), "%.1fs" % (time.time() - T0))


unwrap(KEY)
BV2 = {k: BVHTree.FromPolygons([Vector(c) for c in get(OB[k])], [p.vertices[:] for p in OB[k].data.polygons]) for k in OB}
AO = {KEY: ao(KEY, 24 if KEY == "Body" else 40)}
if KEY in ("Body", "Shirt"):                                              # grooves between the muscles
    e_ = np.array([e.vertices[:] for e in OB[KEY].data.edges]); c0 = get(OB[KEY]); dg_ = degrees_of(e_, len(c0)); a_ = c0.copy()
    for _ in range(3 if KEY == "Body" else 1):
        a_ = 0.5 * a_ + 0.5 * neighbours_mean(a_, e_, dg_)
    b_ = a_.copy()
    for _ in range(45 if KEY == "Body" else 12):
        b_ = 0.5 * b_ + 0.5 * neighbours_mean(b_, e_, dg_)
    cav = np.clip(((b_ - a_) * get(OB[KEY], "normal")).sum(1) / 0.0030, 0, 1)
    if KEY == "Body":
        cav = cav * (1 - np.clip(SK.w("head", "neck_01", *[n for n in SK.names if n.startswith(("hand", "foot", "ball", "index", "middle", "ring", "pinky", "thumb"))]), 0, 1))
    AO[KEY] = AO[KEY] * (1 - 0.42 * cav)
a = OB[KEY].data.attributes.new("fm_ao", 'FLOAT', 'POINT'); a.data.foreach_set("value", AO[KEY].astype(np.float32))
print("FM_AO %.1fs" % (time.time() - T0))
export(KEY, {"Shorts": 3}.get(KEY, 2))
if KEY == "Body":
    np.savez(os.path.join(WORK, "joints.npz"), **{"H_" + k: v for k, v in H.items()}, **{"T_" + k: v for k, v in T.items()})
finish([OB[KEY]], "s4_%s.blend" % KEY)
print("FM_PART_DONE %s %.1fs" % (KEY, time.time() - T0))
