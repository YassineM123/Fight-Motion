"""Stage 3b: fingerless MMA gloves.   blender -b build/s2_low.blend --python s3_gloves.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from garment import *  # noqa
from kit_shapes import Glove

SK = Skin()
H, T = SK.H, SK.T
FINGERS = ("index", "middle", "ring", "pinky")


def hand_frame(s="l"):
    w = H["hand_" + s]; m = H["middle_01_" + s]
    k = unit(m - w); a = H["index_01_" + s] - H["pinky_01_" + s]; a = unit(a - k * float(a @ k))
    n = np.cross(k, a); n = n if n[2] > 0 else -n
    return w, k, a, n, float(np.linalg.norm(m - w))


def glove():
    w, k, a, n, K = hand_frame()
    G = Glove(K)
    bm = bmesh.new(); bm.from_mesh(SK.ob.data); bm.verts.ensure_lookup_table()
    uof = lambda c: (np.array(c) - w) @ k          # noqa: E731
    rings = []

    def ring_near(o, axis, target, rad, size, tilt=0.6):
        sel = lambda v: abs((np.array(v.co) - o) @ axis - target) < 0.012 and np.linalg.norm(np.array(v.co) - o - axis * ((np.array(v.co) - o) @ axis)) < rad   # noqa: E731
        c = rings_around(bm, sel, size, size[1] + 2)
        c = [r for r in c if np.ptp([(np.array(v.co) - o) @ axis for v in r]) < tilt * 2 * rad
             and max(np.linalg.norm(np.array(v.co) - o - axis * ((np.array(v.co) - o) @ axis)) for v in r) < rad]
        if not c:
            raise RuntimeError("no ring found")
        return min(c, key=lambda r: abs(np.mean([(np.array(v.co) - o) @ axis for v in r]) - target))
    for f in FINGERS:
        o, e = H[f + "_01_l"], T[f + "_01_l"]; L = np.linalg.norm(e - o)
        rings.append(ring_near(o, unit(e - o), 0.93 * L, 0.020, (12, 60)))
    o, e = H["thumb_02_l"], T["thumb_02_l"]
    rings.append(ring_near(o, unit(e - o), 0.72 * np.linalg.norm(e - o), 0.026, (12, 60)))
    fa = unit(H["hand_l"] - H["lowerarm_l"])
    rings.append(ring_near(w, fa, -0.074, 0.055, (24, 90)))
    print("FM_GLOVE_RINGS", [len(r) for r in rings], "K %.3f" % K)
    seed = min(bm.faces, key=lambda f: (f.calc_center_median() - Vector(w + k * K * 0.6 + n * 0.02)).length)
    faces = flood(bm, seed, rings)
    if len(faces) > 9000:
        raise RuntimeError("glove region leaked: %d faces" % len(faces))
    used = list({v for f in faces for v in f.verts}); idx = {v: i for i, v in enumerate(used)}
    src = np.array([v.index for v in used])
    P = np.array([v.co[:] for v in used]); N = np.array([v.normal[:] for v in used])
    F = [[idx[v] for v in f.verts] for f in faces]
    ed = np.array([[idx[e.verts[0]], idx[e.verts[1]]] for e in bm.edges if any(f in faces for f in e.link_faces)])
    nv = len(P); deg = degrees_of(ed, nv)
    hems = [[idx[v] for v in r] for r in rings]
    hemi = np.array([i for h in hems for i in h])
    S = P.copy(); NS = N.copy()                       # relax skin creases and knuckles under the leather
    for _ in range(6):
        Q = neighbours_mean(S, ed, deg); Q[hemi] = S[hemi]; S = 0.5 * S + 0.5 * Q
    for _ in range(5):
        NS = NS + neighbours_mean(NS, ed, deg); NS /= np.linalg.norm(NS, axis=1)[:, None]
    r = P - w
    u, v = r @ k, r @ a / HAND_WIDE                    # panel outlines are laid out on the unwidened hand
    # below the wrist the forearm frame takes over
    uf = r @ fa; u = np.where(uf < 0, uf, u)
    s = NS @ n
    # mesh lines slide onto the outlines of the pads, so the padding steps are straight
    free = np.ones(nv, bool); free[hemi] = False
    for name, side in (("back", 1), ("low1", 1), ("low2", 1), ("palm_top", -1), ("palm_heel", -1), ("hole", -1)):
        for _ in range(2):
            d0 = G.panels(u, v, s)[name]; e_ = 2e-4
            gu, gv = (G.panels(u + e_, v, s)[name] - d0) / e_, (G.panels(u, v + e_, s)[name] - d0) / e_
            g2 = np.maximum(gu * gu + gv * gv, 0.25)
            m = free & (u > 0.004) & (u < 0.90 * K) & (np.abs(d0) < 0.0023) & ((s > 0.25) if side > 0 else (s < -0.20))
            mv = (-(d0 / g2) * gu)[:, None] * k + (-(d0 / g2) * gv * HAND_WIDE)[:, None] * a
            mv = mv - NS * (mv * NS).sum(1)[:, None]; S[m] += mv[m]; P[m] += mv[m]
            r = P - w; uf = r @ fa; v = r @ a / HAND_WIDE; u = np.where(uf < 0, uf, r @ k)
            free[m & (_ == 1)] = False
    W = SK.W[src]
    fw = np.stack([SK.w(f + "_01_l", f + "_02_l", f + "_03_l")[src] for f in FINGERS], 1)
    which = fw.argmax(1); ft = np.full(nv, -1.0); fd = np.zeros(nv)
    for i, f in enumerate(FINGERS):
        o, e = H[f + "_01_l"], T[f + "_01_l"]
        t = ((P - o) @ (e - o)) / float((e - o) @ (e - o))
        m = (which == i) & (fw[:, i] > 0.5) & (t > 0.06)
        ft[m] = t[m]; fd[m] = (NS @ n)[m]
    thumb = SK.w("thumb_01_l", "thumb_02_l", "thumb_03_l")[src] > 0.55
    th = G.thickness(u, v, s, ft, fd, thumb)
    for _ in range(1):
        q = neighbours_mean(th, ed, deg); th = 0.7 * th + 0.3 * q
    X = S + NS * th[:, None]
    for h in hems:                                    # clean openings
        for _ in range(3):
            q = X[h]; X[h] = q + 0.4 * (0.5 * (np.roll(q, 1, 0) + np.roll(q, -1, 0)) - q)
    d = ((X - P) * N).sum(1); X = X + N * np.clip(0.0004 - d, 0, None)[:, None]
    verts, Ws, out, cnt = [X], [W], [list(f) for f in F], nv
    attr = [np.stack([u, v, s], 1)]; attr2 = [np.stack([ft, fd, thumb.astype(float)], 1)]
    for h in hems:
        m = len(h); q = P[h]; c = q.mean(0)
        inner = [S[h] + N[h] * 0.0006]
        nb = np.array([np.mean([X[idx[e.other_vert(used[i])]] for e in used[i].link_edges if e.other_vert(used[i]) in idx and idx[e.other_vert(used[i])] not in h] or [X[i]], 0) for i in h])
        inner.append(inner[0] + (nb - X[h]) * 1.6)
        ids = [np.array(h)]
        for R_ in inner:
            verts.append(R_); Ws.append(W[h]); attr.append(attr[0][h]); attr2.append(attr2[0][h])
            ids.append(np.arange(cnt, cnt + m)); cnt += m
        for a_, b_ in zip(ids, ids[1:]):
            for i in range(m):
                j = (i + 1) % m
                out.append([a_[i], a_[j], b_[j], b_[i]])
    bm.free()
    V = np.vstack(verts); W = np.vstack(Ws); A1 = np.vstack(attr); A2 = np.vstack(attr2)
    # both hands in one object
    m = np.array([-1.0, 1, 1])
    swap = [SK.names.index(x[:-2] + "_r") if x.endswith("_l") else (SK.names.index(x[:-2] + "_l") if x.endswith("_r") else SK.names.index(x)) for x in SK.names]
    nl = len(V)
    V2 = np.vstack([V, V * m]); W2 = np.vstack([W, W[:, swap]])
    out2 = out + [[i + nl for i in f[::-1]] for f in out]
    ob = make_object("FM_Gloves", V2, out2, W2, SK.names)
    fix_normals(ob)
    for nm, A in (("p0", A1), ("p1", A2)):
        at = ob.data.attributes.new(nm, 'FLOAT_VECTOR', 'POINT')
        at.data.foreach_set("vector", np.vstack([A, A]).astype(np.float32).ravel())
    ob["K"] = K
    return ob


finish([glove()], "s3_gloves.blend")
