"""Stage 3a: compression shirt and MMA shorts.   blender -b build/s2_low.blend --python s3_cloth.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from garment import *  # noqa

SK = Skin()
H, T = SK.H, SK.T
from kit_shapes import SLEEVE_T  # noqa
#                      # sleeve length along the upper arm (hem at mid-biceps on the sheet)
NECK_FRONT = 1.545                    # front of the crew neck
Z_TOP, Z_BAND, Z_HEM = 1.108, 1.046, 0.705      # shorts: top of the waistband, its lower edge, leg hem


def shirt():
    bm = bmesh.new(); bm.from_mesh(SK.ob.data); bm.verts.ensure_lookup_table()
    a, b = H["upperarm_l"], T["upperarm_l"]; ax = unit(b - a); L = np.linalg.norm(b - a)

    def arm_t(co, s=1.0):
        return (np.array([co[0] * s, co[1], co[2]]) - a) @ ax / L

    rings = []
    for s in (1.0, -1.0):
        cand = rings_around(bm, lambda v: v.co.x * s > 0.2 and abs(arm_t(v.co, s) - SLEEVE_T) < 0.10 and v.normal.z > 0.55, (16, 70), 90)
        cand = [r for r in cand if np.ptp([arm_t(v.co, s) for v in r]) < 0.35]
        rings.append(min(cand, key=lambda r: abs(np.mean([arm_t(v.co, s) for v in r]) - SLEEVE_T)))
    cand = rings_around(bm, lambda v: abs(v.co.x) < 1e-4 and v.co.y < -0.05 and 1.50 < v.co.z < 1.60, (60, 120), 130)
    rings.append(min(cand, key=lambda r: abs(min(v.co.z for v in r if v.co.y < -0.05) - NECK_FRONT)))
    cand = rings_around(bm, lambda v: abs(v.co.x) < 1e-4 and v.co.y < -0.05 and 0.98 < v.co.z < 1.10, (60, 200), 220)
    rings.append(min(cand, key=lambda r: abs(np.mean([v.co.z for v in r]) - 1.035)))
    print("FM_SHIRT_RINGS", [(len(r), round(min(v.co.z for v in r), 3), round(max(v.co.z for v in r), 3)) for r in rings])
    seed = min(bm.faces, key=lambda f: (f.calc_center_median() - Vector((0, -0.12, 1.3))).length)
    faces = flood(bm, seed, rings)
    # exact hems: sleeve edge in a plane square to the arm, neckline as a smooth curve
    for s, r in zip((1.0, -1.0), rings[:2]):
        for v in r:
            t = arm_t(v.co, s); d = Vector((ax[0] * s, ax[1], ax[2])) * ((SLEEVE_T - t) * L)
            v.co += d
            ctr = Vector((a[0] * s, a[1], a[2])) + Vector((ax[0] * s, ax[1], ax[2])) * (SLEEVE_T * L)
            rd = (v.co - ctr).normalized()
            hit = SK.cast(ctr, rd, 0.2)
            v.co = Vector(hit); v.normal = rd
    used = {v for f in faces for v in f.verts}
    idx = {v: i for i, v in enumerate(used)}
    src = np.array([v.index for v in used])
    P = np.array([v.co[:] for v in used]); N = np.array([v.normal[:] for v in used])
    F = [[idx[v] for v in f.verts] for f in faces]
    ed = np.array([[idx[e.verts[0]], idx[e.verts[1]]] for e in bm.edges if e.verts[0] in idx and e.verts[1] in idx
                   and any(f in faces for f in e.link_faces)])
    hems = [[idx[v] for v in r] for r in rings]
    n = len(P); deg = degrees_of(ed, n)
    hem_mask = np.zeros(n, bool); hem_mask[[i for h in hems for i in h]] = True
    for h in hems[2:]:                                                   # even spacing along the hems
        for _ in range(8):
            q = P[h]; P[h] = q + 0.5 * (0.5 * (np.roll(q, 1, 0) + np.roll(q, -1, 0)) - q)
    # the cloth: tight on the high points, bridging the hollows
    base = P.copy()
    X = P + N * 0.0034
    for _ in range(26):
        Y = X + (neighbours_mean(X, ed, deg) - X) * 0.5
        Y[hem_mask] = X[hem_mask]
        d = ((Y - base) * N).sum(1)
        X = Y + N * np.clip(0.0030 - d, 0, None)[:, None]
    # hem lips: the cloth is folded inside, so the edge has a real thickness
    verts, out = [X], [list(f) for f in F]
    W = SK.W[src]
    Ws = [W]
    cnt = n
    for k, h in enumerate(hems):
        m = len(h)
        inward = -N[h]
        t = {0: np.array([-ax[0], -ax[1], -ax[2]]), 1: np.array([ax[0], -ax[1], -ax[2]])}.get(k)
        along = np.tile(t, (m, 1)) if t is not None else np.tile(np.array([0, 0, -1.0 if k == 2 else 1.0]), (m, 1))
        r1 = X[h] + inward * 0.0024 + along * 0.0004
        r2 = X[h] + inward * 0.0027 + along * 0.0100
        verts += [r1, r2]; Ws += [W[h], W[h]]
        ids = [np.array(h), np.arange(cnt, cnt + m), np.arange(cnt + m, cnt + 2 * m)]; cnt += 2 * m
        for a_, b_ in zip(ids, ids[1:]):
            for i in range(m):
                j = (i + 1) % m
                out.append([a_[i], a_[j], b_[j], b_[i]])
    ob = make_object("FM_Shirt", np.vstack(verts), out, np.vstack(Ws), SK.names)
    fix_normals(ob)
    bm.free()
    return ob


def shorts():
    """Own quad topology: two half waist arcs that close into two leg tubes along a crotch seam."""
    M, S = 41, 13                     # vertices of one outer arc (front centre .. back centre), of the crotch seam (without ends)
    hipz, hx = H["thigh_l"][2], H["thigh_l"][0]
    thigh = lambda z: H["thigh_l"] + (T["thigh_l"] - H["thigh_l"]) * ((H["thigh_l"][2] - z) / (H["thigh_l"][2] - T["thigh_l"][2]))   # noqa: E731
    z_crotch = 0.850
    rows_top = [Z_TOP, Z_TOP - 0.003, 1.095, 1.082, 1.069, 1.057, Z_BAND + 0.003, Z_BAND, Z_BAND - 0.004, 1.030, 1.014, 0.998, 0.982, 0.966, 0.950, 0.934, 0.918, 0.902, 0.886, 0.870]
    nleg = 14
    psi = np.linspace(0, np.pi, M)    # 0 = front centre, 90 = side, 180 = back centre
    ycen = 0.004

    def trunk_r(z, a):                # distance of the body from the trunk axis
        o = np.array([0.0, ycen, z]); d = np.array([np.sin(a), -np.cos(a), 0.0])
        p = SK.cast(o + d * 0.5, -d, 0.5)
        return 0.16 if p is None else float(np.linalg.norm(p[:2] - o[:2]))
    grid = np.zeros((len(rows_top), M, 3))
    widest = np.zeros(M)
    for j, z in enumerate(rows_top):
        r = np.array([trunk_r(z, a) for a in psi])
        r = np.convolve(np.pad(r, 2, mode="reflect"), [.1, .2, .4, .2, .1], "valid")
        ease = 0.0100 if z > Z_BAND + 0.002 else 0.0080 + 0.0075 * smooth01(Z_BAND, 0.99, z)
        if z < Z_BAND:
            widest = np.maximum(widest * 0.998, r)          # below the band the cloth hangs from the widest point
            r = r + (widest - r) * (0.75 * np.sin(psi) ** 2 + 0.45 * (psi > np.pi / 2) * np.cos(psi) ** 2)
        else:
            widest = r.copy()
        r = r + ease
        grid[j] = np.stack([r * np.sin(psi), ycen - r * np.cos(psi), np.full(M, z)], 1)
    # leg tube: ring = outer arc (M) + inner arc (S) around the thigh axis
    K = M + S
    legs = np.zeros((nleg, K, 3))
    zs = z_crotch - (z_crotch - Z_HEM) * np.linspace(0.04, 1, nleg) ** 1.0
    # angle of each ring vertex about the thigh axis: outer arc from the inner front over the outside to the inner back
    a0 = -np.radians(62)
    ang = np.concatenate([np.linspace(a0, np.pi - a0, M), np.linspace(np.pi - a0, 2 * np.pi + a0, S + 2)[1:-1]])
    wide = np.zeros(K)
    for j, z in enumerate(zs):
        r = np.zeros(K)
        c = thigh(z).copy(); c[2] = z
        for i, a in enumerate(ang):
            d = np.array([np.sin(a), -np.cos(a), 0.0])
            p = SK.cast(c + d * 0.4, -d, 0.4)
            q = SK.cast(c, d, 0.3)
            r[i] = np.linalg.norm((q if q is not None else p) - c) if (q is not None or p is not None) else 0.09
        r = np.minimum(r, 0.125)
        for _ in range(2):
            r = 0.25 * np.roll(r, 1) + 0.5 * r + 0.25 * np.roll(r, -1)
        k = (z_crotch - z) / (z_crotch - Z_HEM)
        wide = np.maximum(wide * 0.9985, r)
        outer = np.clip(np.sin(ang), -1, 1); inner = np.clip(-outer, 0, 1)
        r = r + (wide - r) * (1 - 0.75 * inner) + 0.0085 + (0.0150 * k) * (1 - 0.70 * inner)
        legs[j] = np.stack([c[0] + r * np.sin(ang), c[1] - r * np.cos(ang), np.full(K, z) + 0.010 * k * np.clip(outer, 0, 1) * k], 1)
        legs[j, :, 0] = np.maximum(legs[j, :, 0], 0.0045 + 0.012 * k)           # the two legs of the shorts do not cross
    # crotch seam: from the front centre bottom under the body to the back centre bottom
    f0, b0 = grid[-1, 0], grid[-1, -1]
    u = np.linspace(0, 1, S + 2)[1:-1]
    seam = np.stack([np.zeros(S), f0[1] + (b0[1] - f0[1]) * u, z_crotch + (f0[2] - z_crotch) * np.abs(2 * u - 1) ** 2.2], 1)
    verts, faces, half = [], [], {}

    def add(p):
        verts.append(np.array(p, float)); return len(verts) - 1
    nt = len(rows_top)
    centre = {}
    for side, sx in (("l", 1.0), ("r", -1.0)):
        m = np.array([sx, 1, 1])
        vt = np.zeros((nt, M), int)
        for j in range(nt):
            for i in range(M):
                if i in (0, M - 1):
                    if (j, i) not in centre:
                        p = grid[j, i].copy(); p[0] = 0; centre[j, i] = add(p)
                    vt[j, i] = centre[j, i]
                else:
                    vt[j, i] = add(grid[j, i] * m)
        if side == "l":
            sm = [add(p) for p in seam]
        ring0 = list(vt[-1]) + sm[::-1]                          # outer arc, then back along the crotch to the front
        vl = np.zeros((nleg, K), int)
        for j in range(nleg):
            for i in range(K):
                vl[j, i] = add(legs[j, i] * m)
        q = lambda a_, b_, c_, d_: faces.append((a_, b_, c_, d_) if side == "l" else (d_, c_, b_, a_))    # noqa: E731
        for j in range(nt - 1):
            for i in range(M - 1):
                q(vt[j, i], vt[j + 1, i], vt[j + 1, i + 1], vt[j, i + 1])
        prev = ring0
        for j in range(nleg):
            for i in range(K):
                q(prev[i], vl[j, i], vl[j, (i + 1) % K], prev[(i + 1) % K])
            prev = list(vl[j])
        half[side] = (vt, vl)
    V = np.array(verts); n = len(V)
    # relax: even spacing, still outside the body
    E = set()
    for f in faces:
        for i in range(4):
            E.add((min(f[i], f[(i + 1) % 4]), max(f[i], f[(i + 1) % 4])))
    ed = np.array(sorted(E)); deg = degrees_of(ed, n)
    lock = np.zeros(n)
    for s in "lr":
        vt, vl = half[s]
        lock[vt[:9].ravel()] = 1; lock[vt[9]] = 0.6
        for j in range(nleg):
            lock[vl[j]] = smooth01(1.0, 5.0, j)
    for it in range(40):
        Y = V + (neighbours_mean(V, ed, deg) - V) * (0.5 * (1 - lock))[:, None]
        if it % 4 == 3 or it > 34:
            for i in range(n):
                loc, nr, _, _ = SK.nearest(Y[i])
                gap = (Y[i] - loc) @ nr
                need = 0.0065
                if gap < need:
                    Y[i] = Y[i] + nr * (need - gap)
        V = Y
        V[[c for c in centre.values()], 0] = 0; V[sm, 0] = 0
    # side slit: the seam at the outside of the leg opens over the last rows (as on the sheet, about 6.5 cm)
    SLIT = M // 2 - 3; open_rows = 6
    V = list(V); lips = []
    for s, sx in (("l", 1.0), ("r", -1.0)):
        vt, vl = half[s]
        rows = range(nleg - open_rows, nleg)
        dup = {}
        for q_, j in enumerate(rows):
            i0 = vl[j, SLIT]
            tan = unit(V[vl[j, SLIT + 1]] - V[vl[j, SLIT - 1]])
            gap = 0.0075 * ((q_ + 1) / open_rows) ** 0.8
            new = len(V); V.append(V[i0] + tan * gap); V[i0] = V[i0] - tan * gap
            dup[int(i0)] = new
        back = {int(vl[j, SLIT + 1]) for j in rows}
        faces = [tuple(dup.get(int(i), int(i)) if any(int(k) in back for k in f) else int(i) for i in f) for f in faces]
        lips.append((dup, [int(vl[j, SLIT]) for j in rows], int(vl[nleg - open_rows - 1, SLIT])))
    V = np.array(V)
    # pattern coordinates for the artwork: arc length from the side slit (- = front, + = back), height, side
    PC = np.zeros((len(V), 3))
    for s, sg in (("l", 1.0), ("r", -1.0)):
        vt, vl = half[s]
        for row in [vt[j] for j in range(nt)] + [vl[j] for j in range(nleg)]:
            q = V[row]; arc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
            for i, vi in enumerate(row):
                PC[vi] = (arc[i] - arc[SLIT], V[vi][2], sg if 0 < i < M - 1 else 0.0)
    for (dup, _, _) in lips:
        for a_, b_ in dup.items():
            PC[b_] = PC[a_]; PC[b_, 0] = 0.0004; PC[a_, 0] = -0.0004      # the two edges of the slit belong to the back and the front
    # lips: all open borders are folded inside
    bm = bmesh.new()
    play = bm.verts.layers.float_vector.new("p0"); liplay = bm.faces.layers.int.new("lip")
    bv = [bm.verts.new(v) for v in V]
    for v_, c_ in zip(bv, PC):
        v_[play] = Vector(c_)
    for f in faces:
        bm.faces.new([bv[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if sum((f.calc_center_median() - Vector((0, 0, f.calc_center_median().z))).dot(f.normal) for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.normal_update()
    for off_in, off_up in ((0.0022, 0.0004), (0.0026, 0.0130)):
        be = [e for e in bm.edges if e.is_boundary]
        base = {v: v.co.copy() for e in be for v in e.verts}
        inner = {}; apex = set() if off_up < 0.005 else {v for v in base if nr0[v][2]}
        for v in base:                                          # direction into the cloth, away from the border
            fs = v.link_faces
            c = sum((f.calc_center_median() for f in fs), Vector()) / len(fs)
            t = sum(((e.other_vert(v).co - v.co) for e in v.link_edges if e.is_boundary), Vector())
            d = c - v.co; nr = v.normal
            d = d - nr * d.dot(nr)
            bd = [e.other_vert(v).co - v.co for e in v.link_edges if e.is_boundary]
            ta = (bd[0].normalized() - bd[1].normalized()) if len(bd) == 2 else Vector()
            if ta.length > 1e-6:
                ta.normalize(); d = d - ta * d.dot(ta)
            if len(bd) == 2 and bd[0].normalized().dot(bd[1].normalized()) > 0.3:      # end of the slit: fold straight up, short
                d = -(bd[0].normalized() + bd[1].normalized()); d = d - nr * d.dot(nr); apex.add(v)
            inner[v] = (nr.copy(), d.normalized() if d.length > 1e-9 else Vector((0, 0, 1)))
        if off_up > 0.005:
            inner = {v: (nr0[v][0], nr0[v][1]) for v in base}
        old = set(bm.faces)
        ret = bmesh.ops.extrude_edge_only(bm, edges=be)
        for f in bm.faces:
            if f not in old:
                f[liplay] = 1
        newv = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        nr0 = {}
        for v in newv:
            src = min((e.other_vert(v) for e in v.link_edges if e.other_vert(v) in base), key=lambda o: (o.co - v.co).length)
            nr, d = inner[src]
            v.co = base[src] - nr * off_in + d * off_up if off_up < 0.005 else base[src] - nr * 0.0013 + d * off_up * (0.45 if src in apex else 1.0)
            nr0[v] = (nr, d, src in apex)
        bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("FM_Shorts"); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("FM_Shorts", me); bpy.context.scene.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = True
    P = np.array([v.co[:] for v in me.vertices]); e2 = np.array([e.vertices[:] for e in me.edges])
    W = SK.weights_at(P)
    loose = smooth01(1.0, 0.86, P[:, 2])                         # loose cloth: softer blends between hip and legs
    W = smooth_weights(W, e2, len(P), 14, 0.3 + 0.7 * loose)
    set_weights(ob, W, SK.names)
    return ob


a = shirt(); b = shorts()
finish([a, b], "s3_cloth.blend")
