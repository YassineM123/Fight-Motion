"""Stage 3c: shin guards with instep protection.   blender -b build/s2_low.blend --python s3_shin.py

Every part is a regular quad grid over the leg surface with its own thickness, closed by a rim."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from garment import *  # noqa
from kit_shapes import SHIN, STRAPS, panel_half, shin_panel, shin_top

SK = Skin()
H, T = SK.H, SK.T
KNEE, ANK = H["calf_l"], H["foot_l"]
AX = unit(ANK - KNEE); LEN = float(np.linalg.norm(ANK - KNEE))
FR = np.array([0.0, -1.0, 0.0]); FR = unit(FR - AX * float(FR @ AX)); LAT = np.cross(AX, FR)
LAT = LAT if LAT[0] > 0 else -LAT                     # outer side of the left leg
PARTS = []


def leg_point(th, m):
    """Skin point on the lower leg: angle th (rad, + = outer side), distance m below the knee."""
    c = KNEE + AX * m + FR * 0.004 - (FR * 0.018) * smooth01(0.05, 0.30, m)
    d = FR * np.cos(th) + LAT * np.sin(th)
    p = SK.cast(c, d, 0.14)
    return c + d * 0.05 if p is None else p


R_TAB = {}


def radius(m):
    """Mean radius of the leg at m: converts arc length on the guard into an angle."""
    k = round(float(m), 3)
    if k not in R_TAB:
        c = np.array([leg_point(t, k) for t in np.linspace(-1.6, 1.6, 9)])
        R_TAB[k] = float(np.linalg.norm(np.diff(c, axis=0), axis=1).sum() / 3.2) + 0.007
    return R_TAB[k]


def smooth_grid(P, it, fix_border=True):
    for _ in range(it):
        Q = P.copy()
        Q[1:-1, 1:-1] = 0.5 * P[1:-1, 1:-1] + 0.125 * (P[2:, 1:-1] + P[:-2, 1:-1] + P[1:-1, 2:] + P[1:-1, :-2])
        if not fix_border:
            for sl in ((0, slice(1, -1)), (-1, slice(1, -1))):
                Q[sl] = 0.5 * P[sl] + 0.25 * (P[sl[0], 2:] + P[sl[0], :-2])
            for c in (0, -1):
                Q[1:-1, c] = 0.5 * P[1:-1, c] + 0.25 * (P[2:, c] + P[:-2, c])
        P = Q
    return P


def grid_normals(P):
    du = np.gradient(P, axis=1); dv = np.gradient(P, axis=0)
    n = np.cross(du, dv); return n / np.maximum(np.linalg.norm(n, axis=2), 1e-12)[..., None]


def slab(name, base, nrm, gap, thick, sm, w, hole=None):
    """Closed quad solid over a grid. sm: (rows, cols, 2) pattern coordinates (m). hole: mask of removed cells."""
    R, C = base.shape[:2]
    outer = base + nrm * (gap + thick)[..., None]; inner = base + nrm * gap[..., None]
    mid = base + nrm * (gap + 0.5 * thick)[..., None]
    cells = [(j, i) for j in range(R - 1) for i in range(C - 1) if hole is None or not hole[j, i]]
    V = np.vstack([outer.reshape(-1, 3), inner.reshape(-1, 3)]); n = R * C
    F = [(j * C + i, j * C + i + 1, (j + 1) * C + i + 1, (j + 1) * C + i) for j, i in cells]
    side = {}
    for f in F:
        for a, b in zip(f, f[1:] + f[:1]):
            side[a, b] = side.get((a, b), 0) + 1
    border = [e for e in side if (e[1], e[0]) not in side]
    # a middle ring gives the rim a rounded edge
    mids, extra = {}, []
    out_dir = {}
    for a, b in border:
        t = unit(outer.reshape(-1, 3)[b] - outer.reshape(-1, 3)[a]); nn = nrm.reshape(-1, 3)[a]
        d = np.cross(t, nn)
        for q in (a, b):
            out_dir.setdefault(q, []).append(d)
    centre = {}
    for j, i in cells:
        for q in (j * C + i, j * C + i + 1, (j + 1) * C + i + 1, (j + 1) * C + i):
            centre.setdefault(q, []).append(outer.reshape(-1, 3)[[j * C + i, j * C + i + 1, (j + 1) * C + i + 1, (j + 1) * C + i]].mean(0))
    for q, ds in out_dir.items():
        d = unit(np.sum(ds, 0))
        if d @ (outer.reshape(-1, 3)[q] - np.mean(centre[q], 0)) < 0:
            d = -d
        mids[q] = 2 * n + len(extra)
        extra.append(mid.reshape(-1, 3)[q] + d * min(0.0045, 0.42 * float(thick.reshape(-1)[q])))
    V = np.vstack([V, np.array(extra).reshape(-1, 3)])
    faces, kind = [], []
    for f in F:
        faces.append(f); kind.append(0)
        faces.append(tuple(q + n for q in f[::-1])); kind.append(2)
    for a, b in border:
        faces.append((b, a, mids[a], mids[b])); kind.append(1)
        faces.append((mids[b], mids[a], a + n, b + n)); kind.append(1)
    A = np.zeros((len(V), 3)); smf = sm.reshape(-1, 2)
    A[:n, :2] = smf; A[n:2 * n, :2] = smf
    for q, k in mids.items():
        A[k, :2] = smf[q]
    A[:, 2] = len(PARTS)
    Wv = np.zeros((len(V), len(SK.names))); wf = w.reshape(n, -1)
    Wv[:n] = wf; Wv[n:2 * n] = wf
    for q, k in mids.items():
        Wv[k] = wf[q]
    used = np.unique(np.concatenate([np.array(f) for f in faces]))
    re = np.full(len(V), -1); re[used] = np.arange(len(used))
    PARTS.append(dict(name=name, V=V[used], F=[tuple(int(re[i]) for i in f) for f in faces], K=kind, A=A[used], W=Wv[used]))


def rigid(shape, **kw):
    W = np.zeros(shape + (len(SK.names),))
    for k, v in kw.items():
        W[..., SK.names.index(k)] = v
    return W


def shin_shell():
    # pattern columns: lines sit on both sides of the panel seam so that the step is a crisp modelled edge
    half = [0.0, .16, .32, .48, .64, .80, .92]
    cols = [("p", k) for k in half] + [("p", 0.985), ("e", 0.0)] + [("e", k) for k in (.10, .24, .42, .62, .82, 1.0)]
    cols = [(a, -k) if True else None for a, k in cols[:0:-1]] + cols
    vs = np.concatenate([np.linspace(0, 0.905, 25), [0.925, 0.94, 0.957, 0.978, 1.0]])
    R, C = len(vs), len(cols)
    sm = np.zeros((R, C, 2)); P = np.zeros((R, C, 3))
    for i, (typ, k) in enumerate(cols):
        sg = np.sign(k) if k != 0 else (0 if typ == "p" else (1 if i > C // 2 else -1))
        ka = abs(k)
        for j, v in enumerate(vs):
            m = SHIN["top"] + 0.02 + (SHIN["bottom"] - SHIN["top"] - 0.02) * v
            for _ in range(3):
                h = float(panel_half(min(m, SHIN["panel_bottom"])))
                edge = np.radians(SHIN["edge_deg"]) * radius(np.clip(m, 0.06, 0.41))
                s = sg * (h * ka if typ == "p" else h + 0.0028 + (edge - h - 0.0028) * ka)
                top = float(shin_top(s)); bot = SHIN["bottom"] - 0.010 * smooth01(0.02, 0.0, abs(s)) - 0.012 * smooth01(0.7, 1.0, abs(s) / edge)
                m = top + (bot - top) * v
            sm[j, i] = (s, m)
            P[j, i] = leg_point(s / radius(np.clip(m, 0.05, 0.42)), m)
    P = smooth_grid(P, 14, False)
    N = grid_normals(P)
    c = KNEE + AX * 0.2
    if ((P - c) * N).sum() < 0:
        N = -N
    d = shin_panel(sm[..., 0], sm[..., 1])
    edge = np.minimum.reduce([np.arange(R)[:, None] * np.ones(C), np.arange(R)[::-1, None] * np.ones(C), np.ones(R)[:, None] * np.arange(C), np.ones(R)[:, None] * np.arange(C)[::-1]])
    th = 0.0095 + 0.0085 * smooth01(0.0012, -0.0035, d) + 0.0022 * smooth01(-0.01, -0.05, d)
    th = th * (0.62 + 0.38 * smooth01(0, 2, edge))
    gap = np.full((R, C), 0.0016)
    slab("shell", P, N, gap, th, sm, rigid((R, C), calf_l=1.0))


FOOT_FRONT = None


def instep():
    toe = SK.co[(SK.co[:, 0] > 0.1) & (SK.co[:, 2] < 0.06)][:, 1].min(); heel = SK.co[(SK.co[:, 0] > 0.1) & (SK.co[:, 2] < 0.06)][:, 1].max()
    yf = toe + 0.090                                   # front edge: the toes and the ball stay bare
    A = np.array([KNEE + AX * 0.385 + FR * -0.012, KNEE + AX * 0.43 + FR * 0.0, [ANK[0] + 0.001, ANK[1] - 0.040, 0.062], [ANK[0] + 0.003, 0.45 * ANK[1] + 0.55 * yf, 0.040], [ANK[0] + 0.004, yf, 0.026]])
    tilt = np.radians([4, 22, 47, 68, 80])             # direction of the pad centre: 0 = forwards, 90 = up
    nq, nc = 21, 23
    q = np.linspace(0, 1, nq); kk = np.linspace(0, 1, len(A))
    ax = np.stack([np.interp(q, kk, A[:, i]) for i in range(3)], 1); tl = np.interp(q, kk, tilt)
    span = np.radians(np.interp(q, kk, [92, 104, 112, 104, 92]))
    P = np.zeros((nq, nc, 3)); sm = np.zeros((nq, nc, 2))
    for j in range(nq):
        up = np.array([0.0, -np.cos(tl[j]), np.sin(tl[j])])
        for i in range(nc):
            a = span[j] * (2 * i / (nc - 1) - 1)
            d = up * np.cos(a) + np.array([1.0, 0, 0]) * np.sin(a)
            p = SK.cast(ax[j], d, 0.12)
            P[j, i] = ax[j] + d * 0.04 if p is None else p
    P = smooth_grid(P, 16, False)
    N = grid_normals(P)
    if ((P - ax[:, None]) * N).sum() < 0:
        N = -N
    cm = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[:, nc // 2], axis=0), axis=1))])
    for j in range(nq):
        a = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[j], axis=0), axis=1))])
        sm[j, :, 0] = a - np.interp(nc // 2, np.arange(nc), a); sm[j, :, 1] = cm[j]
    e = np.minimum.reduce([np.arange(nq)[:, None] * np.ones(nc), np.arange(nq)[::-1, None] * np.ones(nc), np.ones(nq)[:, None] * np.arange(nc), np.ones(nq)[:, None] * np.arange(nc)[::-1]])
    th = 0.0058 + 0.0072 * np.cos(np.clip(np.abs(np.linspace(-1, 1, nc)), 0, 1) * np.pi / 2)[None] ** 0.7 * np.ones((nq, 1))
    th = th * (0.60 + 0.40 * smooth01(0, 2, e))
    th[0] *= 0.8
    W = np.zeros((nq, nc, len(SK.names)))
    kf = smooth01(0.02, 0.42, q)[:, None]
    W[..., SK.names.index("foot_l")] = kf; W[..., SK.names.index("calf_l")] = 1 - kf
    slab("instep", P, N, np.full((nq, nc), 0.0022), th, sm, W)
    # elastic band under the arch, from one edge of the pad to the other
    y0, y1 = yf + 0.004, yf + 0.098
    nr, nb = 13, 27
    P = np.zeros((nr, nb, 3)); sm = np.zeros((nr, nb, 2))
    for j in range(nr):
        y = y0 + (y1 - y0) * j / (nr - 1)
        c = np.array([ANK[0] + 0.004, y, 0.030])
        for i in range(nb):
            a = np.radians(76 + (284 - 76) * i / (nb - 1))
            d = np.array([np.sin(a), 0, np.cos(a)])
            p = SK.cast(c, d, 0.12)
            P[j, i] = c + d * 0.04 if p is None else p
    P = smooth_grid(P, 6, False)
    N = grid_normals(P)
    if ((P - np.array([ANK[0], 0.5 * (y0 + y1), 0.03])) * N).sum() < 0:
        N = -N
    for j in range(nr):
        a = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[j], axis=0), axis=1))])
        sm[j, :, 0] = a - a[nb // 2]; sm[j, :, 1] = y1 - (y0 + (y1 - y0) * j / (nr - 1))
    W = SK.weights_at(P.reshape(-1, 3)).reshape(nr, nb, -1)
    slab("arch", P, N, np.full((nr, nb), 0.0017), np.full((nr, nb), 0.0024), sm, W)
    v = PARTS[-1]["V"]; v[:, 2] = np.maximum(v[:, 2], 0.0004)


def straps():
    """Neoprene back with an oval opening between the two elastic straps."""
    (u0, u1), (l0, l1) = STRAPS
    ms = np.concatenate([np.linspace(u0 - 0.007, u0 - 0.0012, 4), [u0 + 0.0012], np.linspace(u0 + 0.012, u1 - 0.012, 4), [u1 - 0.0012, u1 + 0.0012],
                         np.linspace(u1 + 0.008, l0 - 0.008, 13), [l0 - 0.0012, l0 + 0.0012], np.linspace(l0 + 0.010, l1 - 0.010, 3), [l1 - 0.0012, l1 + 0.003]])
    nb = 33
    R = len(ms); a0 = np.radians(SHIN["edge_deg"] - 9)
    ang = np.linspace(a0, 2 * np.pi - a0, nb)
    # the opening: cells of the middle columns; its border vertices are moved onto an oval
    j0 = int(np.searchsorted(ms, u1 + 0.004)); j1 = int(np.searchsorted(ms, l0 - 0.004)) - 1
    i0, i1 = 9, nb - 1 - 9
    hole = np.zeros((R - 1, nb - 1), bool); hole[j0:j1, i0:i1] = True
    TH = np.tile(ang, (R, 1)); M = np.tile(ms[:, None], (1, nb)).astype(float)
    # the upper edge drops towards the middle of the calf, as on the sheet
    for j in range(4):
        M[j] -= (0.030 * (1 - j / 4.0)) * np.abs(np.linspace(-1, 1, nb)) ** 2.2
    mc, mh = 0.5 * (ms[j0] + ms[j1]), 0.5 * (ms[j1] - ms[j0])
    for j in range(j0, j1 + 1):
        t = (ms[j] - mc) / mh
        half = np.radians(22) + np.radians(38) * np.sqrt(max(0.0, 1 - abs(t) ** 2.6))
        lo, hi = np.pi - half, np.pi + half
        for i in range(nb):
            if i <= i0:
                TH[j, i] = a0 + (lo - a0) * i / i0
            elif i >= i1:
                TH[j, i] = hi + (2 * np.pi - a0 - hi) * (i - i1) / (nb - 1 - i1)
            else:
                TH[j, i] = lo + (hi - lo) * (i - i0) / (i1 - i0)
    P = np.zeros((R, nb, 3)); sm = np.zeros((R, nb, 2))
    for j in range(R):
        for i in range(nb):
            th = TH[j, i]; th = th if th <= np.pi else th - 2 * np.pi
            P[j, i] = leg_point(th, M[j, i]); sm[j, i] = ((TH[j, i] - np.pi) * radius(M[j, i]), M[j, i])
    P = smooth_grid(P, 5, False)
    N = grid_normals(P)
    if ((P - (KNEE + AX * 0.28)) * N).sum() < 0:
        N = -N
    on = np.maximum(smooth01(-0.0012, 0.0012, M - u0) * smooth01(0.0012, -0.0012, M - u1), smooth01(-0.0012, 0.0012, M - l0) * smooth01(0.0012, -0.0012, M - l1))
    slab("straps", P, N, np.full((R, nb), 0.0010), 0.0018 + 0.0024 * on, sm, SK.weights_at(P.reshape(-1, 3)).reshape(R, nb, -1), hole)


shin_shell(); instep(); straps()
V, F, K, A, W = [], [], [], [], []
cnt = 0
for p in PARTS:
    V.append(p["V"]); A.append(p["A"]); W.append(p["W"]); K += p["K"]; F += [tuple(i + cnt for i in f) for f in p["F"]]; cnt += len(p["V"])
    print("FM_PART", p["name"], len(p["V"]), len(p["F"]))
V, A, W = np.vstack(V), np.vstack(A), np.vstack(W)
swap = [SK.names.index(x[:-2] + "_r") if x.endswith("_l") else (SK.names.index(x[:-2] + "_l") if x.endswith("_r") else SK.names.index(x)) for x in SK.names]
ob = make_object("FM_ShinGuards", np.vstack([V, V * [-1, 1, 1]]), F + [tuple(i + cnt for i in f[::-1]) for f in F], np.vstack([W, W[:, swap]]), SK.names)
fix_normals(ob)
at = ob.data.attributes.new("p0", 'FLOAT_VECTOR', 'POINT'); at.data.foreach_set("vector", np.vstack([A, A]).astype(np.float32).ravel())
at = ob.data.attributes.new("fkind", 'INT', 'FACE'); at.data.foreach_set("value", np.array(K + K, np.int32))
finish([ob], "s3_shin.blend")
