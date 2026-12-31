"""Stage 5: 4K PBR textures, painted in pattern space (plain Python with numpy + OpenCV).

    python s5_paint.py Shirt [--size 4096]

Every texel knows its place on the garment (rest position, pattern coordinates), so logos, piping, seams and
stitches are evaluated per texel at full resolution. Maps: BaseColor, Normal (OpenGL, tangent space), Roughness, AO."""
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa
import kit_shapes as KS
from kit_shapes import Glove, SHIN, STRAPS, shin_panel

T0 = time.time()
KEY = sys.argv[1]
N = int(sys.argv[sys.argv.index("--size") + 1]) if "--size" in sys.argv else 4096
TEX = os.path.join(OUT, "textures"); os.makedirs(TEX, exist_ok=True)
D = np.load(os.path.join(WORK, "paint_%s.npz" % KEY)); J = np.load(os.path.join(WORK, "joints.npz"))
f32 = np.float32


def raster(uv, tris, attrs):
    """Interpolates per-corner attributes over the UV triangles. attrs: list of (corner array). Returns flat texel index + values."""
    P = uv[tris] * N - 0.5                                              # (nt, 3, 2)
    lo = np.floor(P.min(1)).astype(int); hi = np.ceil(P.max(1)).astype(int)
    size = (hi - lo + 1).max(1)
    nc = [a.shape[1] if a.ndim > 1 else 1 for a in attrs]
    out = np.zeros((N * N, sum(nc)), f32); cov = np.zeros(N * N, bool)
    A = np.concatenate([a.reshape(len(a), -1) for a in attrs], 1).astype(f32)
    a, b, c = P[:, 0], P[:, 1], P[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    ok = np.abs(det) > 1e-9
    prev = 0
    for k in (4, 6, 9, 13, 19, 28, 42, 64, 100, 160, 260, 420, 700):
        sel = np.where(ok & (size > prev) & (size <= k))[0]; prev = k
        step = max(1, int(6e6 // (k * k)))
        gx, gy = np.meshgrid(np.arange(k), np.arange(k)); gx, gy = gx.ravel(), gy.ravel()
        for s in range(0, len(sel), step):
            t = sel[s:s + step]
            x = lo[t, 0][:, None] + gx; y = lo[t, 1][:, None] + gy
            dx, dy = x - a[t, 0][:, None], y - a[t, 1][:, None]
            w1 = (dx * (c[t, 1] - a[t, 1])[:, None] - dy * (c[t, 0] - a[t, 0])[:, None]) / det[t][:, None]
            w2 = (dy * (b[t, 0] - a[t, 0])[:, None] - dx * (b[t, 1] - a[t, 1])[:, None]) / det[t][:, None]
            m = (w1 >= -1e-4) & (w2 >= -1e-4) & (w1 + w2 <= 1.0001) & (x >= 0) & (y >= 0) & (x < N) & (y < N)
            i, j = np.nonzero(m)
            idx = y[i, j] * N + x[i, j]
            q1, q2 = w1[i, j][:, None].astype(f32), w2[i, j][:, None].astype(f32)
            T = tris[t[i]]
            out[idx] = A[T[:, 0]] * (1 - q1 - q2) + A[T[:, 1]] * q1 + A[T[:, 2]] * q2
            cov[idx] = True
    idx = np.nonzero(cov)[0]
    vals = out[idx]; res = []; o = 0
    for n_ in nc:
        res.append(vals[:, o:o + n_] if n_ > 1 else vals[:, o]); o += n_
    return idx, res


# ---------------------------------------------------------------- load the part
lv = D["lv"]
attrs = [D["co"][lv], D["nrm"], D["tan"], D["sign"], D["ao"][lv]]
names = ["P", "N", "T", "sg", "ao"]
for k in ("p0", "p1"):
    if k in D:
        attrs.append(D[k][lv]); names.append(k)
IDX, vals = raster(D["uv"], D["tri"], attrs)
G = dict(zip(names, vals)); del vals
if "kind" in D:                                                        # per triangle value
    kc = np.zeros(len(lv), f32); kc[D["tri"].ravel()] = np.repeat(D["kind"], 3)
    G["kind"] = raster(D["uv"], D["tri"], [kc])[1][0]
X, NL = G["P"], G["N"] / np.maximum(np.linalg.norm(G["N"], axis=1), 1e-9)[:, None]
TX, TY = (IDX % N).astype(f32), (IDX // N).astype(f32)
# texel size on the surface (m): one number per part because all islands were scaled alike
e = D["tri"]; p = D["co"][lv[e]].astype(float); q = D["uv"][e].astype(float) * N
a3 = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
a2 = np.abs((q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1]))
if "kind" in D:
    use = D["kind"] != 2
    a3, a2 = a3[use], a2[use]
TEXEL = float(np.sqrt(a3.sum() / a2.sum()))
print("FM_PAINT", KEY, "texels", len(IDX), "coverage %.2f" % (len(IDX) / N / N), "%.2f mm/texel" % (TEXEL * 1000), "%.1fs" % (time.time() - T0), flush=True)
AA = max(TEXEL, 0.00025)

n = len(IDX)
COL = np.zeros((n, 3), f32); ROU = np.full(n, 0.7, f32); HGT = np.zeros(n, f32); AOX = np.ones(n, f32)
BLACK, CHAR, RED, WHITE, SKIN = (srgb(PALETTE[k]).astype(f32) for k in ("black", "charcoal", "red", "white", "skin"))


def put(mask, color=None, rough=None):
    k = np.nonzero(np.asarray(mask) > 0)[0]
    if len(k) == 0:
        return
    m = np.clip(mask[k], 0, 1).astype(f32)
    if color is not None:
        c = np.asarray(color, f32); COL[k] += ((c[k] if c.ndim == 2 else c) - COL[k]) * m[:, None]
    if rough is not None:
        ROU[k] += (rough - ROU[k]) * m


def inside(d, w=None):
    """Anti-aliased coverage of a signed distance (negative = inside)."""
    w = w or AA
    return np.clip(0.5 - d / (1.2 * w), 0, 1)


def line(d, width):
    return inside(np.abs(d) - 0.5 * width)


def groove(d, width, depth):
    ridge(d, width, -depth)


def ridge(d, width, height):
    k = np.nonzero(np.abs(d) < 4 * width)[0]
    if len(k):
        HGT[k] += (height * np.exp(-(d[k] / width) ** 2)).astype(f32)


def stitches(d, along, pitch=0.0034, width=0.0009, color=None, height=0.00035, mask=1.0):
    """A line of stitches: d = distance to the seam line, along = arc coordinate."""
    k = np.nonzero(np.abs(d) < 0.5 * width + 2 * AA)[0]
    if len(k) == 0:
        return
    ph = (along[k] / pitch) % 1.0
    m = (inside(np.abs(d[k]) - 0.5 * width) * smooth01(0.0, 0.12, ph) * (1 - smooth01(0.62, 0.76, ph)) * mask).astype(f32)
    HGT[k] += height * m; m *= 0.9
    COL[k] += (np.asarray(color if color is not None else CHAR * 1.35, f32) - COL[k]) * m[:, None]; ROU[k] += (0.55 - ROU[k]) * m


def vnoise(U, V, scale, seed=0, octaves=3):
    """Smooth value noise over two coordinates (m); scale = size of one cell."""
    out = np.zeros(len(U), f32); amp = 1.0; tot = 0.0
    rng = np.random.default_rng(seed)
    for _ in range(octaves):
        tab = rng.random((256, 256)).astype(f32)
        u, v = U / scale, V / scale
        i, j = np.floor(u).astype(int), np.floor(v).astype(int); fu, fv = (u - i).astype(f32), (v - j).astype(f32)
        fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
        t = lambda a, b: tab[a & 255, b & 255]                         # noqa: E731
        out += amp * ((t(i, j) * (1 - fu) + t(i + 1, j) * fu) * (1 - fv) + (t(i, j + 1) * (1 - fu) + t(i + 1, j + 1) * fu) * fv)
        tot += amp; amp *= 0.5; scale = scale * 0.5
    return out / tot * 2 - 1


_TILES, _ART = {}, {}


def tile(kind, cell):
    t = _TILES.get((kind, cell))
    if t is None:
        t = _TILES[(kind, cell)] = _tile(kind, cell)
    return t[(TY.astype(int)) % 1024, (TX.astype(int)) % 1024]


def _tile(kind, cell):
    """Tileable micro height (0..1) sampled in UV space at true scale. cell = size of one element (m)."""
    S = 1024; per = max(2.5, cell / TEXEL); cnt = max(4, int(round(S / per)))
    if kind == "leather":                                              # pebbled grain: cells around jittered points
        rng = np.random.default_rng(5); g = np.arange(cnt)
        pts = np.stack(np.meshgrid(g, g), -1).reshape(-1, 2) + rng.uniform(0.05, 0.95, (cnt * cnt, 2)); pts = pts / cnt * S
        im = np.full((S, S), 255, np.uint8)
        for ox in (-S, 0, S):
            for oy in (-S, 0, S):
                q = np.round(pts + [ox, oy]).astype(int); q = q[((q >= 0) & (q < S)).all(1)]; im[q[:, 1], q[:, 0]] = 0
        d = cv2.distanceTransform(im, cv2.DIST_L2, 5) / (0.62 * S / cnt)
        t = 1 - np.clip(d, 0, 1) ** 2.2
        t = cv2.GaussianBlur(t.astype(f32), (0, 0), max(0.6, per * 0.07), borderType=cv2.BORDER_WRAP if False else cv2.BORDER_REFLECT)
    elif kind == "knit":                                               # fine interlock knit
        y, x = np.mgrid[0:S, 0:S] / S * cnt * 2 * np.pi
        t = 0.5 + 0.25 * np.sin(x) * np.sin(y * 0.5) + 0.25 * np.cos(x + 0.8 * np.sin(y))
    elif kind == "twill":
        y, x = np.mgrid[0:S, 0:S] / S * cnt * 2 * np.pi
        t = 0.5 + 0.3 * np.sin(x + y) + 0.2 * np.sin(x * 2 - y)
    else:                                                              # elastic webbing: ribs across the strap
        y, x = np.mgrid[0:S, 0:S] / S * cnt * 2 * np.pi
        t = 0.5 + 0.35 * np.sin(y) + 0.15 * np.sin(x * 2 + np.pi * (np.sin(y) > 0))
    return t.astype(f32)


# ---------------------------------------------------------------- logos
def logo_mark():
    im = cv2.imread(os.path.join(ROOT, "assets", "brand", "logo_mark.png"), cv2.IMREAD_UNCHANGED)
    b, g, r, a = [im[..., i].astype(f32) / 255 for i in range(4)]
    red = np.clip((r - g) * 1.4, 0, 1) * a; white = np.clip(a - red, 0, 1)
    # crisp edges: the source is a soft enlargement
    sh = lambda m: smooth01(0.42, 0.58, cv2.GaussianBlur(m, (0, 0), 1.0)).astype(f32)   # noqa: E731
    A = sh(np.clip(red + white, 0, 1)); Rr = sh(red)
    return A, Rr


LETTERS = {   # drawn on a 100-high grid as thick strokes with cut corners: (polygons, holes, advance)
    "F": ([[(0, 0), (64, 0), (64, 17), (20, 17), (20, 42), (56, 42), (56, 59), (20, 59), (20, 100), (0, 100)]], [], 71),
    "I": ([[(0, 0), (20, 0), (20, 100), (0, 100)]], [], 31),
    "G": ([[(12, 0), (74, 0), (74, 17), (20, 17), (20, 83), (54, 83), (54, 62), (38, 62), (38, 46), (74, 46), (74, 88), (62, 100), (12, 100), (0, 88), (0, 12)]], [], 85),
    "H": ([[(0, 0), (20, 0), (20, 41), (54, 41), (54, 0), (74, 0), (74, 100), (54, 100), (54, 58), (20, 58), (20, 100), (0, 100)]], [], 83),
    "T": ([[(0, 0), (70, 0), (70, 17), (45, 17), (45, 100), (25, 100), (25, 17), (0, 17)]], [], 77),
    "M": ([[(0, 0), (21, 0), (46, 38), (71, 0), (92, 0), (92, 100), (73, 100), (73, 34), (52, 66), (40, 66), (19, 34), (19, 100), (0, 100)]], [], 103),
    "O": ([[(12, 0), (64, 0), (76, 12), (76, 88), (64, 100), (12, 100), (0, 88), (0, 12)]], [[(20, 17), (56, 17), (56, 83), (20, 83)]], 87),
    "N": ([[(0, 0), (20, 0), (54, 62), (54, 0), (74, 0), (74, 100), (54, 100), (20, 38), (20, 100), (0, 100)]], [], 84),
}


def wordmark(H_=360):
    """FIGHTMOTION as crisp vector letters: (alpha, mask of MOTION)."""
    k = H_ / 100.0; ss = 4; word = "FIGHTMOTION"
    W = int((sum(LETTERS[c][2] for c in word) + 30) * k)
    A = np.zeros((H_ * ss // 2, W * ss // 2), np.uint8); R_ = A.copy(); x = 0.0; kk = k * ss / 2
    skew = 0.28
    for i, c in enumerate(word):
        for ps, col in ((LETTERS[c][0], 255), (LETTERS[c][1], 0)):
            for p in ps:
                q = np.array([((x + px + skew * (100 - py)) * kk, py * kk) for px, py in p])
                cv2.fillPoly(A, [np.round(q * 16).astype(np.int32)], col, cv2.LINE_AA, 4)
                if i >= 5:
                    cv2.fillPoly(R_, [np.round(q * 16).astype(np.int32)], col, cv2.LINE_AA, 4)
        x += LETTERS[c][2]
    f = lambda m: cv2.resize(m, (W, H_), interpolation=cv2.INTER_AREA).astype(f32) / 255    # noqa: E731
    A, R_ = f(A), f(R_)
    c = np.where(A.max(0) > 0.02)[0]
    return A[:, c[0]:c[-1] + 1], R_[:, c[0]:c[-1] + 1]


MARK, WORD = logo_mark(), wordmark(); WORDW = (WORD[0], WORD[1] * 0); HITS = {}


def decal(art, center, right, up, width, red=RED, white=WHITE, facing=0.25, arch=0.0, depth=0.09, mirror_ok=None, rough=0.45, raise_=0.00016, coords=None, stretch=1.0):
    """Projects artwork onto the surface. right/up: directions of the print in rest space; arch bends the baseline."""
    A, R_ = art; h, w = A.shape
    if coords is None:
        right, up = unit(right), np.asarray(up, float); up = unit(up - right * float(up @ right)); nn = np.cross(right, up)
        r = X - np.asarray(center, f32)
        s, t, z = r @ right.astype(f32), r @ up.astype(f32), r @ nn.astype(f32)
        m = (np.abs(z) < depth) & ((NL @ nn.astype(f32)) > facing)
    else:
        s, t = coords; m = np.ones(len(s), bool)
    if arch:
        t = t + arch * (s / (0.5 * width)) ** 2
    H_ = width * h / w * stretch
    m &= (np.abs(s) < 0.5 * width) & (np.abs(t) < 0.5 * H_)
    k = np.where(m)[0]
    if len(k) == 0:
        return
    HITS[len(HITS)] = 1
    u = ((s[k] / width + 0.5) * (w - 1)).astype(f32); v = ((0.5 - t[k] / H_) * (h - 1)).astype(f32)
    sig = TEXEL / (width / w) * 0.45
    key = (id(A), id(R_), round(sig, 4))
    if key not in _ART:
        _ART[key] = tuple(cv2.GaussianBlur(q, (0, 0), sig) if sig > 0.5 else q for q in (A, R_)) + (A, R_)
    A_, B_ = _ART[key][:2]
    samp = lambda q: _remap(q, u, v)                                   # noqa: E731
    a, b = samp(A_), samp(B_)
    c = white * (1 - (b / np.maximum(a, 1e-3)).clip(0, 1))[:, None] + red * (b / np.maximum(a, 1e-3)).clip(0, 1)[:, None]
    COL[k] = COL[k] * (1 - a[:, None]) + c * a[:, None]
    ROU[k] = ROU[k] * (1 - a) + rough * a
    HGT[k] += raise_ * a


def _remap(q, u, v):
    i, j = np.floor(u).astype(int), np.floor(v).astype(int); fu, fv = u - i, v - j
    h, w = q.shape; i1, j1 = np.minimum(i + 1, w - 1), np.minimum(j + 1, h - 1)
    return (q[j, i] * (1 - fu) + q[j, i1] * fu) * (1 - fv) + (q[j1, i] * (1 - fu) + q[j1, i1] * fu) * fv


# ---------------------------------------------------------------- brush strokes of the kit graphics
def slash(U, V, pts, w, seed, tail=0.55, rough=1.0, side=0.0, torn=1.0):
    """Torn, tapered stroke through pts (m): coverage 0..1. side shifts the fullest point towards the start (-) or end (+)."""
    P = np.asarray(pts, float); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); tot = L[-1]
    box = (U > P[:, 0].min() - 3 * w) & (U < P[:, 0].max() + 3 * w) & (V > P[:, 1].min() - 3 * w) & (V < P[:, 1].max() + 3 * w)
    k = np.where(box)[0]; out = np.zeros(len(U), f32)
    if len(k) == 0:
        return out
    u, v = U[k], V[k]; best = np.full(len(k), 9.0); par = np.zeros(len(k)); sgn = np.zeros(len(k))
    for i in range(len(P) - 1):
        a, d = P[i], P[i + 1] - P[i]; l2 = float(d @ d); t = np.clip(((u - a[0]) * d[0] + (v - a[1]) * d[1]) / l2, 0, 1)
        ex, ey = u - a[0] - t * d[0], v - a[1] - t * d[1]; q = np.hypot(ex, ey); m = q < best
        best[m] = q[m]; par[m] = (L[i] + t[m] * np.sqrt(l2)) / tot; sgn[m] = np.sign(ex * d[1] - ey * d[0])[m]
    prof = np.clip(par / (0.5 + side), 0, 1) ** tail * np.clip((1 - par) / (0.5 - side), 0, 1) ** tail
    al = par * tot
    jag = vnoise(al, sgn * 0.5 + seed, 0.010, seed, 3) * 0.46 + vnoise(al, best * sgn * 5 + seed, 0.0030, seed + 1, 2) * 0.26
    d = best - 0.5 * w * prof * (1 + rough * jag)
    c = inside(d)
    streak = vnoise(al * 0.12 + seed, best * sgn, 0.0022, seed + 2, 2)            # dry-brush gaps along the stroke
    gap = 0.62 - 0.50 * torn * smooth01(0.0, 0.9, np.abs(par * 2 - 1)) - 0.12 * torn
    c = c * (1 - inside(-(streak - gap) * 0.004) * (torn > 0.05))
    brk = vnoise(al, best * sgn * 0.6 + seed, 0.0085, seed + 3, 2)                 # the stroke breaks up into chips
    c = c * (1 - torn * inside(-(brk - 0.36) * 0.006))
    out[k] = c
    return out


def polygon(U, V, P):
    """Coverage of a filled polygon."""
    P = np.asarray(P, float); d = np.full(len(U), 9.0); ins = np.zeros(len(U), bool)
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]; e = b - a; t = np.clip(((U - a[0]) * e[0] + (V - a[1]) * e[1]) / float(e @ e), 0, 1)
        d = np.minimum(d, np.hypot(U - a[0] - t * e[0], V - a[1] - t * e[1]))
        ins ^= ((a[1] > V) != (b[1] > V)) & (U < (b[0] - a[0]) * (V - a[1]) / (b[1] - a[1] if b[1] != a[1] else 1e-12) + a[0])
    return inside(np.where(ins, -d, d))


def J_(name):
    return J["H_" + name], J["T_" + name]


def seg_dist(U, V, pts):
    P = np.asarray(pts, float); M = 0.03
    k = np.nonzero((U > P[:, 0].min() - M) & (U < P[:, 0].max() + M) & (V > P[:, 1].min() - M) & (V < P[:, 1].max() + M))[0]
    if len(k) < len(U):
        b, a_ = np.full(len(U), 9.0, f32), np.zeros(len(U), f32)
        if len(k):
            b[k], a_[k] = _seg(U[k], V[k], P)
        return b, a_
    return _seg(U, V, P)


def _seg(U, V, P):
    best = np.full(len(U), 9.0, f32); al = np.zeros(len(U), f32); acc = 0.0
    for i in range(len(P) - 1):
        a, d = P[i], P[i + 1] - P[i]; l2 = float(d @ d); t = np.clip(((U - a[0]) * d[0] + (V - a[1]) * d[1]) / l2, 0, 1)
        q = np.hypot(U - a[0] - t * d[0], V - a[1] - t * d[1]); m = q < best
        best[m] = q[m]; al[m] = acc + t[m] * np.sqrt(l2); acc += np.sqrt(l2)
    return best, al


def curve(pts, n=40):
    from anatomy import spline
    return spline(np.asarray(pts, float), n)


def muscles(x, z, ny):
    """Relief of the trunk muscles (m), from the same strokes the body was sculpted with."""
    from anatomy import TRUNK, TRUNK_CUTS, GAIN, spline
    out = np.zeros(len(x)); ax_ = np.sqrt(x * x + 0.010 ** 2) - 0.0015                          # rounded mirror: no crease on the centre line
    for side in ("front", "back"):
        w8 = smooth01(0.15, -0.35, ny) if side == "front" else smooth01(-0.15, 0.35, ny); h = np.zeros(len(x)); u = np.linspace(0, 1, 16)
        for where, pts, w, hh in TRUNK:
            if where != side:
                continue
            C = spline(pts, 16); k_ = np.linspace(0, 1, len(w)); ww, hh = np.interp(u, k_, w) * 1e-3, np.interp(u, k_, hh) * 1e-3 * GAIN[side]
            r = 1.6 * ww.max(); m = np.nonzero((w8 > 0) & (ax_ > C[:, 0].min() - r) & (ax_ < C[:, 0].max() + r) & (z > C[:, 1].min() - r) & (z < C[:, 1].max() + r))[0]
            if len(m) == 0:
                continue
            best = np.full(len(m), 9.0); par = np.zeros(len(m))
            for i in range(15):
                a, d = C[i], C[i + 1] - C[i]; t = np.clip(((ax_[m] - a[0]) * d[0] + (z[m] - a[1]) * d[1]) / max(float(d @ d), 1e-12), 0, 1)
                q = np.hypot(ax_[m] - a[0] - t * d[0], z[m] - a[1] - t * d[1]); b = q < best; best[b] = q[b]; par[b] = i + t[b]
            q = best / np.interp(par, np.arange(16), ww); bell = np.interp(par, np.arange(16), hh) * np.where(q < 1, (1 - q * q) * (1 + 0.25 * q * q), -2.2 * (q - 1))
            h[m] = smax(h[m], bell, 0.006)
        for where, pts, w, dep in TRUNK_CUTS:
            if where == side:
                C = np.asarray(pts); h -= dep * 1e-3 * GAIN[side] * np.exp(-(x / (w * 1e-3)) ** 2) * smooth01(C[-1, 1] - 0.01, C[-1, 1] + 0.02, z) * smooth01(C[0, 1] + 0.01, C[0, 1] - 0.02, z)
        out += h * w8
    return out


# ---------------------------------------------------------------- the five materials
def paint_body():
    COL[:] = SKIN
    ROU[:] = 0.52 + 0.03 * vnoise(X[:, 0] + X[:, 1], X[:, 2], 0.05, 3)
    HGT[:] += (0.000012 * tile("leather", 0.0011)).astype(f32)          # barely visible satin grain of the mannequin


def paint_shirt():
    x, y, z = X[:, 0], X[:, 1], X[:, 2]
    knit = tile("knit", 0.0013)
    heather = vnoise(TX * TEXEL, TY * TEXEL, 0.0022, 11, 2)
    COL[:] = BLACK * 1.0 + (CHAR - BLACK) * (0.16 + 0.10 * heather + 0.12 * (knit - 0.5))[:, None]
    ROU[:] = 0.60 + 0.05 * heather
    HGT[:] += 0.00007 * knit
    HGT[:] += (0.55 * muscles(x, z, NL[:, 1]) * smooth01(0.215, 0.175, np.abs(x))).astype(f32)      # the compression fabric shows the body
    fr = NL[:, 1] < 0.05; trunk = np.abs(x) < 0.200
    arm = {}
    for s, sx in (("l", 1.0), ("r", -1.0)):
        a, e = J_("upperarm_" + s); ax = unit(e - a); L = np.linalg.norm(e - a); r = X - a.astype(f32); t = r @ ax.astype(f32)
        arm[s] = (np.where(trunk, -1.0, t / L), np.where(trunk, -1.0, t))
    # raglan seams, front and back: neckline -> armpit
    for back in (False, True):
        m = fr != back
        for sx in (1.0, -1.0):
            C = curve([(sx * 0.080, 1.606), (sx * 0.114, 1.562), (sx * 0.150, 1.492), (sx * 0.176, 1.430), (sx * 0.190, 1.385)] if not back else
                      [(sx * 0.076, 1.622), (sx * 0.114, 1.576), (sx * 0.152, 1.500), (sx * 0.176, 1.435), (sx * 0.190, 1.385)])
            d, al = seg_dist(x, z, C); d = np.where(m, d, 9.0)
            groove(d, 0.0011, 0.00055); ridge(np.abs(d) - 0.0032, 0.0016, 0.00022)
            stitches(np.abs(d) - 0.0036, al, 0.0030, 0.0007)
            put(line(d, 0.0011) * smooth01(0.02, 0.06, al) * 0.10, RED * 0.75)
    # side seams with a thin red line, sleeve and hem stitching, collar band
    for sx in (1.0, -1.0):
        for yy, col in ((-0.050, True), (0.052, True)):
            lat = np.where(x * sx > 0.05, np.abs(y - (yy + 0.10 * (z - 1.2))), 9.0)
            lat = np.where(trunk & (z < 1.40), lat, 9.0)
            groove(lat, 0.0010, 0.00045); stitches(np.abs(lat) - 0.0030, z, 0.0030, 0.0007)
            brk = smooth01(-0.25, 0.05, vnoise(z, np.full(n, sx + yy), 0.05, 21))
            put(line(lat, 0.0016) * brk, RED)
    for s in "lr":
        t = arm[s][1]; L = KS.SLEEVE_T * np.linalg.norm(J["T_upperarm_" + s] - J["H_upperarm_" + s])
        for off in (0.0165, 0.0190):
            d = np.where(arm[s][0] > 0.2, t - (L - off), 9.0); stitches(d, y + z, 0.0030, 0.0007)
        groove(np.where(arm[s][0] > 0.2, t - (L - 0.0178), 9.0), 0.0022, 0.00020)
    # collar: distance to the neckline, modelled as a tilted plane
    zc = 1.546 + (1.621 - 1.546) * smooth01(-0.092, 0.020, y)
    dc = np.where(np.abs(x) < 0.10, zc - z, 9.0)
    rad = np.hypot(x, y + 0.033) - 0.064
    dcol = np.where((np.abs(x) < 0.105) & (z > 1.50), np.maximum(dc * 0.86, 0) + 0.0 * rad, 9.0)
    groove(dcol - 0.0170, 0.0011, 0.0005); stitches(dcol - 0.0200, np.arctan2(x, -y) * 0.07, 0.0030, 0.0007)
    # ---- graphics, read from the sheet (x to the athlete's left, z up)
    F = np.where(fr & trunk, 1.0, 0.0); B = np.where(~fr & trunk, 1.0, 0.0)
    front = [([(-0.016, 1.200), (0.052, 1.250), (0.112, 1.300), (0.170, 1.354)], 0.0052, 1), ([(0.026, 1.226), (0.078, 1.262), (0.106, 1.288)], 0.0034, 2),
             ([(0.082, 1.254), (0.110, 1.278), (0.140, 1.316)], 0.0125, 3), ([(0.120, 1.268), (0.146, 1.296), (0.168, 1.334)], 0.0060, 4),
             ([(0.068, 1.114), (0.104, 1.160), (0.146, 1.224)], 0.0150, 5), ([(0.096, 1.112), (0.126, 1.150), (0.150, 1.194)], 0.0085, 6),
             ([(0.066, 1.166), (0.106, 1.204), (0.150, 1.256)], 0.0036, 7),
             ([(-0.176, 1.378), (-0.156, 1.316), (-0.136, 1.250), (-0.120, 1.206)], 0.0040, 9), ([(-0.154, 1.328), (-0.142, 1.286), (-0.128, 1.248)], 0.0060, 10),
             ([(-0.150, 1.240), (-0.128, 1.180), (-0.100, 1.112)], 0.0085, 11), ([(-0.158, 1.214), (-0.146, 1.160), (-0.128, 1.110)], 0.0055, 12),
             ([(0.120, 1.489), (0.152, 1.506), (0.184, 1.518)], 0.0050, 14), ([(0.134, 1.505), (0.158, 1.513)], 0.0026, 15)]
    back = [([(0.037, 1.219), (-0.045, 1.262), (-0.120, 1.308), (-0.180, 1.352)], 0.0052, 31), ([(-0.062, 1.288), (-0.104, 1.306), (-0.150, 1.334)], 0.0110, 32),
            ([(-0.088, 1.264), (-0.130, 1.290), (-0.172, 1.330)], 0.0042, 33), ([(-0.046, 1.126), (-0.102, 1.170), (-0.158, 1.238)], 0.0150, 34),
            ([(-0.098, 1.128), (-0.128, 1.166), (-0.152, 1.206)], 0.0080, 35), ([(-0.040, 1.176), (-0.092, 1.212), (-0.150, 1.262)], 0.0034, 36),
            ([(0.180, 1.380), (0.164, 1.310), (0.146, 1.250), (0.136, 1.212)], 0.0042, 37), ([(0.152, 1.146), (0.116, 1.166), (0.080, 1.198)], 0.0036, 39),
            ([(0.158, 1.230), (0.142, 1.170), (0.118, 1.114)], 0.0060, 38), ([(-0.118, 1.552), (-0.152, 1.535), (-0.182, 1.512)], 0.0046, 40)]
    for S, m in ((front, F), (back, B)):
        for pts, w, seed in S:
            c = slash(x, z, pts, w, seed, torn=0.10, rough=0.45); put(c * m, RED, 0.60); HGT[:] += (0.00008 * c * m).astype(f32)
    # inside of the sleeves: torn wedges that rise from the hem
    for s, sx in (("l", 1.0), ("r", -1.0)):
        a, e = J_("upperarm_" + s); ax = unit(e - a); L = np.linalg.norm(e - a); f = np.array([0, -1.0, 0]); f = unit(f - ax * float(f @ ax)); la = np.cross(ax, f)
        la = la if la[0] * sx > 0 else -la
        r = X - a.astype(f32); t = r @ ax.astype(f32); th = np.arctan2(r @ la.astype(f32), r @ f.astype(f32)) * 0.062
        on = ((t > 0.02) & (np.abs(x) > 0.19)).astype(f32)
        for c0, w, h_, sd in ((-0.055, 0.017, 0.075, 51), (-0.040, 0.008, 0.055, 52), (-0.072, 0.007, 0.095, 53), (-0.128, 0.012, 0.070, 54), (-0.150, 0.006, 0.085, 55)):
            c = slash(th, t, [(c0, KS.SLEEVE_T * L + 0.004), (c0 - 0.004, KS.SLEEVE_T * L - 0.5 * h_), (c0 + 0.006, KS.SLEEVE_T * L - h_)], w, sd, tail=0.7, side=-0.36, torn=0.10, rough=0.5)
            put(c * on, RED, 0.60)
        # FM on the outside of the shoulder
        c0 = a + ax * (0.050 * L); decal(MARK, c0 + la * 0.06, np.cross(-ax, la) * 1.0, -ax, 0.074, facing=0.35, depth=0.08)
    X3 = np.array([1.0, 0, 0]); Z3 = np.array([0, 0, 1.0])
    decal(MARK, (0, -0.10, 1.501), X3, Z3, 0.058, depth=0.12)
    decal(WORD, (0, -0.12, 1.427), X3, Z3, 0.318, arch=0.006, depth=0.14)
    decal(MARK, (0, 0.08, 1.573), -X3, Z3, 0.056, depth=0.14)
    decal(WORDW, (0, 0.10, 1.484), -X3, Z3, 0.336, arch=0.006, depth=0.16)
    # soft cloth folds: pulled from the armpits, gathered above the waistband
    wr = vnoise(x * 0.35 + 3, z, 0.020, 61, 2) * smooth01(1.24, 1.13, z) * 0.0011
    for sx in (1.0, -1.0):
        r = np.hypot(x - sx * 0.185, z - 1.385); th = np.arctan2(z - 1.385, (x - sx * 0.185) * sx)
        wr = wr + 0.0009 * np.sin(th * 13 + 1.7 * sx) * np.exp(-((r - 0.055) / 0.035) ** 2)
    HGT[:] += wr.astype(f32)


def paint_shorts():
    a_, z, sd = G["p0"][:, 0], G["p0"][:, 1], np.sign(G["p0"][:, 2])
    x, y = X[:, 0], X[:, 1]
    tw = tile("twill", 0.0011); heather = vnoise(TX * TEXEL, TY * TEXEL, 0.0024, 7, 2)
    COL[:] = BLACK + (CHAR - BLACK) * (0.10 + 0.08 * heather + 0.10 * (tw - 0.5))[:, None]
    ROU[:] = 0.66 + 0.05 * heather; HGT[:] += 0.00006 * tw
    ztop, zband, zhem = 1.108, 1.046, 0.705
    body = smooth01(zband + 0.001, zband - 0.001, z)
    fr = NL[:, 1] < 0
    # ---- waistband: gathered elastic, flat front patch
    band = 1 - body
    arcf = np.arctan2(x, -(y - 0.004)) * 0.155
    patch = KS.box(arcf, z, -0.043, 0.043, zband + 0.001, ztop - 0.001, 0.002)
    HGT[:] += (band * (1 - inside(patch)) * (0.00028 * np.sin(arcf / 0.0074 * 2 * np.pi + 1.3 * vnoise(arcf, z * 0.3, 0.02, 5)) * (0.5 + 0.5 * np.cos((z - 1.077) / 0.031 * np.pi)))).astype(f32)
    for zz in (ztop - 0.020, ztop - 0.041):
        d = np.where(band > 0.5, z - zz, 9.0); d = np.where(patch < 0, 9.0, d); groove(d, 0.0012, 0.0005); stitches(d, arcf, 0.0032, 0.0007)
    groove(np.where(z > 1.0, patch, 9.0), 0.0011, 0.0006); stitches(np.where(z > 1.0, patch + 0.0035, 9.0), arcf + z, 0.0030, 0.0008)
    groove(z - zband, 0.0016, 0.0009); stitches(z - zband + 0.0040, arcf, 0.0030, 0.0008)
    # small gathers under the band
    HGT[:] += (0.0007 * np.sin(arcf / 0.021 * 2 * np.pi + 2 * vnoise(arcf, z * 0.2, 0.03, 8)) * smooth01(zband - 0.050, zband - 0.004, z) * body).astype(f32)
    # ---- drape: folds that radiate from the crotch and hang along the legs
    for sx in (1.0, -1.0):
        r = np.hypot(x - sx * 0.02, z - 0.872); th = np.arctan2((x - sx * 0.02) * sx, 0.872 - z)
        w = np.exp(-((r - 0.085) / 0.062) ** 2) * (x * sx > 0)
        HGT[:] += (0.0034 * np.sin(th * 7.5 + np.where(fr, 0.6, 2.1) + 0.8 * vnoise(x, z, 0.05, 12)) * w * smooth01(0.0, 0.5, th)).astype(f32)
    HGT[:] += (0.0022 * vnoise(a_, z * 0.28, 0.052, 13, 2) * smooth01(1.02, 0.90, z)).astype(f32)
    # ---- seams: centre, fly, side panel, hem, slit
    trunk = z > 0.878
    cf = np.where(trunk & fr, x, 9.0); cb = np.where(trunk & ~fr, x, 9.0)
    for d in (cf, cb):
        groove(d, 0.0011, 0.0007); stitches(np.abs(d) - 0.0036, z, 0.0030, 0.0008)
    fly, al = seg_dist(x, z, curve([(0.036, zband), (0.036, 0.985), (0.033, 0.945), (0.018, 0.916), (0.001, 0.906)])); fly = np.where(fr & trunk, fly, 9.0)
    groove(fly, 0.0009, 0.0004); stitches(fly - 0.0022, al, 0.0030, 0.0008); stitches(np.where(fr & trunk, seg_dist(x, z, curve([(0.036, zband), (0.036, 0.985), (0.033, 0.945), (0.018, 0.916), (0.001, 0.906)]))[0] - 0.0060, 9.0), al, 0.0030, 0.0008)
    leg = np.abs(a_) < 0.30
    front_edge = np.where(z > 0.782, a_, 9.0)                           # panel seam continues above the slit
    back_edge = a_ - 0.098 + 0.012 * smooth01(0.80, 1.04, z)
    for d in (front_edge, back_edge):
        d = np.where(body > 0.5, d, 9.0); groove(d, 0.0010, 0.0006); stitches(np.abs(d) - 0.0034, z, 0.0030, 0.0008)
    side = smooth01(-0.001, 0.001, a_) * smooth01(0.001, -0.001, back_edge) * body
    put(side * 0.55, CHAR * 0.72)
    hem = z - zhem - 0.010 * np.clip((0.852 - z) / 0.147, 0, 1) ** 2 * 0.0
    stitches(np.where(z < 0.80, hem - 0.0190, 9.0), a_, 0.0030, 0.0009, RED * 0.85); groove(np.where(z < 0.80, hem - 0.0205, 9.0), 0.0012, 0.0004)
    stitches(np.where((z < 0.79) & (np.abs(a_) < 0.03), np.abs(a_) - 0.0085, 9.0), z, 0.0030, 0.0009, RED * 0.85)
    # ---- red graphics in pattern coordinates (arc from the slit: - front, + back; height)
    S = [([(-0.044, 1.000), (-0.030, 0.935), (-0.036, 0.875), (-0.058, 0.815)], 0.0170, 71, 0.05), ([(-0.062, 1.036), (-0.052, 0.985), (-0.054, 0.930)], 0.0050, 72, 0.0),
         ([(-0.020, 1.030), (-0.014, 0.960), (-0.018, 0.880)], 0.0042, 73, 0.0), ([(-0.080, 0.980), (-0.072, 0.930), (-0.080, 0.870)], 0.0040, 74, 0.0),
         ([(0.108, 1.036), (0.103, 0.950), (0.106, 0.850)], 0.0040, 81, 0.0), ([(0.122, 1.030), (0.128, 0.960), (0.116, 0.870)], 0.0050, 82, 0.0),
         ([(0.110, 0.822), (0.134, 0.758), (0.184, 0.710)], 0.0060, 83, 0.0)]
    onf = body * leg
    for pts, w, seed, sh in S:
        c = slash(a_, z, pts, w, seed, side=sh, torn=0.0, rough=0.30); put(c * onf, RED, 0.55)
    # solid slanted bars above the hem, pointed at the top
    for P_ in ([(-0.057, 0.716), (-0.035, 0.716), (-0.0165, 0.812), (-0.0190, 0.846)], [(-0.085, 0.716), (-0.064, 0.716), (-0.0385, 0.802), (-0.0420, 0.832)], [(-0.096, 0.720), (-0.0915, 0.720), (-0.0650, 0.806)],
               [(0.106, 0.716), (0.129, 0.716), (0.1125, 0.812), (0.1085, 0.830)], [(0.136, 0.716), (0.144, 0.716), (0.124, 0.786)]):
        put(polygon(a_, z, P_) * onf, RED, 0.55)
    HGT[:] *= (1 - 0.92 * smooth01(-0.30, -0.70, NL[:, 2])).astype(f32)          # the crotch panel stays smooth
    # ---- prints
    zm = 0.5 * (1.032 + 0.752); L = 0.280
    for s in (1.0, -1.0):                                               # top of the letters towards the front on both sides
        m = (sd == s) & (body > 0.5)
        along = (z - zm) * s; across = -(a_ - 0.052)
        c_ = (np.where(m, along, 9.0), np.where(m, across, 9.0))
        decal(WORDW, None, None, None, L, coords=c_, stretch=1.10)
    X3, Z3 = np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    decal(MARK, (0, -0.13, 1.077), X3, Z3, 0.064, depth=0.08)
    decal(MARK, (-0.137, -0.12, 0.766), X3, Z3, 0.080, depth=0.12)


def paint_gloves():
    K = float(D["K"]); g = Glove(K)
    u, v, s = G["p0"].T; ft, fd, th = G["p1"].T
    P = g.panels(u, v, s)
    lea = tile("leather", 0.0016); spk = vnoise(TX * TEXEL, TY * TEXEL, 0.004, 3)
    COL[:] = BLACK + (CHAR - BLACK) * (0.10 + 0.22 * (lea - 0.5) + 0.05 * spk)[:, None]
    ROU[:] = 0.44 - 0.07 * (lea - 0.5) + 0.05 * spk; HGT[:] += 0.00013 * lea
    dors, palm = s > 0.10, s < 0.05
    hand = (ft < 0) & (th < 0.5) & (u > -0.002)
    far = np.full(n, 9.0)
    piping = lambda d, m, w=0.0017: (put(line(np.where(m, d, far), w), RED, 0.42), ridge(np.where(m, d, far), w * 0.7, 0.0005))     # noqa: E731
    al = np.arctan2(v, u - 0.7 * K) * 0.05
    b = np.where(dors & hand, P["back"], far); groove(b - 0.0018, 0.0012, 0.0010); stitches(b + 0.0046, al, 0.0024, 0.00055, RED * 0.75)
    for k in ("low1", "low2"):
        d = np.where(dors & hand, P[k], far); groove(d - 0.0010, 0.0010, 0.0008); stitches(d + 0.0036, al, 0.0032, 0.0007)
    for k in ("palm_top", "palm_heel"):
        d = np.where(palm & hand, P[k], far); groove(d - 0.0010, 0.0010, 0.0008); stitches(d + 0.0034, al, 0.0024, 0.00055, RED * 0.75)
    # red welt along both edges of the hand (between back and palm)
    edge = np.where(hand & (np.abs(u - 0.45 * K) < 0.62 * K), (s - 0.055) * 0.020, far); piping(edge, np.ones(n, bool), 0.0018)
    # finger pads: stitched all around, red thread on the sides
    fin = ft >= 0
    for t0 in (0.12, 0.92):
        d = np.where(fin & (fd > -0.2), (ft - t0) * 0.036, far); groove(d, 0.0011, 0.0009)
    stitches(np.where(fin, (fd - 0.02) * 0.009, far), ft * 0.036, 0.0024, 0.00055, RED * 0.75)
    stitches(np.where(fin, (ft - 0.86) * 0.036, far), fd * 0.012, 0.0030, 0.0007)
    # palm opening: mannequin skin inside a red welt
    h = np.where(palm & hand, P["hole"], far); put(inside(h), SKIN, 0.52); HGT[inside(h) > 0.5] = 0
    piping(h - 0.0016, np.ones(n, bool), 0.0020); stitches(h - 0.0060, al, 0.0032, 0.0008)
    # ---- cuff: wide closing strap with red edges, tab on the back of the wrist
    r0, r1 = g.cuff_mid - 0.5 * g.cuff_len, g.cuff_mid + 0.5 * g.cuff_len
    wrist = u < 0.012
    ang = np.arctan2(v, np.where(np.abs(s) > 1e-3, s, 1e-3) * 0.03)     # 0 = back of the wrist, + = thumb side
    for d in (u - r0 - 0.0015, u - r1 + 0.0015):
        piping(np.where(wrist, d, far), np.ones(n, bool), 0.0026)
    elastic = wrist & (np.abs(ang) > 1.15) & (np.abs(ang) < 1.9) & (ang > 0) & (u > r0 + 0.004) & (u < r1 - 0.004)
    put(elastic * 1.0, RED * 0.85, 0.6)
    tab = KS.box(v, u, -0.040, 0.0205, r0 + 0.0065, r1 - 0.0065, 0.006); tab = np.where(wrist & (s > 0.0), tab, far)
    groove(tab - 0.0008, 0.0012, 0.0011); put(line(tab - 0.0008, 0.0015), RED, 0.42); stitches(tab + 0.0036, u + v, 0.0032, 0.0008)
    HGT[:] += 0.0006 * inside(tab)
    for q in (r0 + 0.006, r1 - 0.006):
        stitches(np.where(wrist & (tab > 0.003), u - q, far), ang * 0.03, 0.0032, 0.0007)
    # ---- logos: top of the letters towards the wrist, upright when the arms hang
    w = J["H_hand_l"]; k_ = unit(J["H_middle_01_l"] - w); a = J["H_index_01_l"] - J["H_pinky_01_l"]; a = unit(a - k_ * float(a @ k_)); nn = np.cross(k_, a); nn = nn if nn[2] > 0 else -nn
    for sx in (1.0, -1.0):
        m = np.array([sx, 1, 1]); W0, K0, N0 = w * m, k_ * m, nn * m
        up = -K0; right = np.cross(up, N0)
        c = W0 + K0 * (0.70 * K) - (a * m) * 0.004
        decal(MARK, c + N0 * 0.02, right, up, 0.066, facing=0.30, depth=0.06)
        fa = unit(J["H_hand_l"] - J["H_lowerarm_l"]) * m
        decal(MARK, W0 + fa * -0.040 + N0 * 0.03 - (a * m) * 0.006, np.cross(-fa, N0), -fa, 0.028, facing=0.4, depth=0.05)


def paint_shin():
    s, m, part = G["p0"].T; part = np.round(part).astype(int); kind = np.round(G["kind"]).astype(int)
    lea = tile("leather", 0.0017); spk = vnoise(TX * TEXEL, TY * TEXEL, 0.005, 3); web = tile("webbing", 0.0016)
    COL[:] = BLACK + (CHAR - BLACK) * (0.10 + 0.20 * (lea - 0.5) + 0.05 * spk)[:, None]
    ROU[:] = 0.43 - 0.07 * (lea - 0.5) + 0.05 * spk; HGT[:] += 0.00013 * lea
    far = np.full(n, 9.0); L = X[:, 0] > 0
    out = kind == 0; rim = kind == 1; inner = kind == 2
    # ---- shell
    sh = part == 0
    d = np.where(sh & out, shin_panel(s, m), far)
    groove(d - 0.0010, 0.0014, 0.0012); put(line(d - 0.0010, 0.0036), RED, 0.42); ridge(d - 0.0010, 0.0010, 0.0007)
    al = np.where(np.abs(d) < 0.02, m + np.abs(s), m); stitches(d + 0.0065, al, 0.0034, 0.0008); stitches(d - 0.0065, al, 0.0034, 0.0008)
    top = np.where(sh & out, m - np.vectorize(float)(0) - KS.shin_top(s), far)
    edge = np.radians(SHIN["edge_deg"]) * np.interp(m, [0.06, 0.15, 0.25, 0.33, 0.40], [0.063, 0.064, 0.057, 0.049, 0.047])
    stitches(top - 0.0075, s, 0.0034, 0.0008)
    put((sh & rim) * 1.0, RED, 0.42); put(np.where(sh & out, inside(top - 0.0016), 0), RED, 0.42)
    # painted wear of the sheet: torn red accents low on the outer wing
    for sx in (1.0, -1.0):
        c = slash(s * sx, m, [(0.054, 0.372), (0.0555, 0.330), (0.0615, 0.275)], 0.0042, 5, side=-0.2, torn=0.0, rough=0.4); put(np.where(sh & out, c, 0), RED, 0.45)
    # quilting line across the bottom of the panel
    dq = np.where(sh & out & (shin_panel(s, m) < -0.004), m - 0.352, far); groove(dq, 0.0016, 0.0008)
    # ---- instep pad
    ins = part == 1; hw = 0.0
    Ltot = GLOB["Ltot"]
    put((ins & rim) * 1.0, RED, 0.42)
    fe = np.where(ins & out, Ltot - m, far); put(inside(fe - 0.0018), RED, 0.42); groove(fe - 0.0045, 0.0012, 0.0008); stitches(fe - 0.0085, s, 0.0034, 0.0008)
    wing = np.where(ins & out & (m > 0.25 * Ltot), np.abs(s) - (0.036 + 0.010 * smooth01(0.3 * Ltot, Ltot, m)), far)
    groove(wing, 0.0013, 0.0010); put(line(wing, 0.0026), RED, 0.42); stitches(wing + 0.0045, m, 0.0034, 0.0008)
    bend = np.where(ins & out, m - 0.30 * Ltot, far); groove(bend, 0.0020, 0.0014); stitches(bend - 0.0050, s, 0.0034, 0.0008)
    # ---- arch band and back: woven elastic and neoprene
    for p_ in (2, 3):
        k = part == p_; COL[k] = BLACK + (CHAR - BLACK) * (0.30 + 0.25 * (web[k] - 0.5))[:, None]; ROU[k] = 0.80; HGT[k] += (0.00010 * web[k] - 0.00013 * lea[k])
    ab = part == 2; e0, e1 = GLOB["arch"]
    for q in (e0 + 0.006, e1 - 0.006):
        dd = np.where(ab & out, m - q, far); put(line(dd, 0.0016), RED * 0.85, 0.5); stitches(dd - 0.003, s, 0.0034, 0.0008)
    st = part == 3
    for (a0, a1) in STRAPS:
        on = np.where(st & out, np.abs(m - 0.5 * (a0 + a1)) - 0.5 * (a1 - a0), far)
        put(inside(on), BLACK + (CHAR - BLACK) * 0.55, 0.78); groove(on, 0.0010, 0.0006); stitches(on + 0.0035, s, 0.0034, 0.0008)
        # stitched box with a cross where the elastic is sewn to the guard
        smax_ = 0.066 if a0 < 0.3 else 0.040
        for sx in (1.0, -1.0):
            w2 = 0.5 * (a1 - a0) - 0.006; cu, cv = (s * sx - smax_), m - 0.5 * (a0 + a1)
            bx = np.where(on < 0, KS.box(cu, cv, -0.015, 0.015, -w2, w2, 0.002), far)
            stitches(bx, cu + cv, 0.0030, 0.0009, CHAR * 2.2)
            for sg in (1, -1):
                dx = np.where(bx < 0, (cu * w2 - sg * cv * 0.015) / np.hypot(w2, 0.015), far); stitches(dx, cv, 0.0030, 0.0009, CHAR * 2.2)
    put(inner * 1.0, CHAR * 0.8, 0.85)
    # ---- logos
    kn, an = J["H_calf_l"], J["H_foot_l"]; ax = unit(an - kn); fr = np.array([0, -1.0, 0]); fr = unit(fr - ax * float(fr @ ax))
    for sx in (1.0, -1.0):
        q = np.array([sx, 1, 1]); up = -ax * q; F = fr * q
        c_ = kn * q + ax * q * 0.158 + F * 0.07
        mk = (sh & out & (L == (sx > 0)))
        r = X - c_.astype(f32); right = np.cross(up, F)
        decal(MARK, None, None, None, 0.080, coords=(np.where(mk, r @ right.astype(f32), 9.0), np.where(mk, r @ up.astype(f32), 9.0)))
        mk = ins & out & (L == (sx > 0))
        right = np.array([1.0, 0, 0]); decal(MARK, None, None, None, 0.046, coords=(np.where(mk, s * sx * 1.0, 9.0), np.where(mk, 0.66 * Ltot - m, 9.0)))


GLOB = {}
if KEY == "ShinGuards":
    pt = np.round(G["p0"][:, 2]); GLOB = {"Ltot": float(G["p0"][pt == 1, 1].max()), "arch": (G["p0"][pt == 2, 1].min(), G["p0"][pt == 2, 1].max())}
PAINT = {"Body": paint_body, "Shirt": paint_shirt, "Shorts": paint_shorts, "Gloves": paint_gloves, "ShinGuards": paint_shin}[KEY]
FULL = dict(X=X, NL=NL, TX=TX, TY=TY, COL=COL, ROU=ROU, HGT=HGT); GF = G; ntot = n
for b0 in range(0, ntot, 1 << 18):                                     # every rule is per texel: work in blocks that fit the cache
    sl = slice(b0, min(ntot, b0 + (1 << 18))); n = sl.stop - sl.start
    globals().update({k: v[sl] for k, v in FULL.items()}); G = {k: v[sl] for k, v in GF.items()}
    PAINT()
n = ntot; G = GF; globals().update(FULL)
print("FM_DECAL_HITS", len(HITS))
print("FM_PAINTED", KEY, "%.1fs" % (time.time() - T0), flush=True)


# ---------------------------------------------------------------- normal map
def grid(v, fill=0.0):
    g = np.full((N * N,) + v.shape[1:], fill, f32); g[IDX] = v; return g.reshape((N, N) + v.shape[1:])


hlv = D["h_lv"]; hidx, (hn,) = raster(D["h_uv"], D["h_tri"], [D["h_nrm"][hlv]])
HN = np.zeros((N * N, 3), f32); HN[hidx] = hn; HN = HN[IDX]; miss = np.linalg.norm(HN, axis=1) < 0.1; HN[miss] = NL[miss]
HN /= np.linalg.norm(HN, axis=1)[:, None]
T_ = G["T"]; T_ = T_ - NL * (T_ * NL).sum(1)[:, None]; T_ /= np.maximum(np.linalg.norm(T_, axis=1), 1e-9)[:, None]
B_ = np.cross(NL, T_) * np.sign(G["sg"])[:, None]
tn = np.stack([(HN * T_).sum(1), (HN * B_).sum(1), (HN * NL).sum(1)], 1); tn[:, 2] = np.maximum(tn[:, 2], 0.15)
# micro relief: gradient of the painted height, islands extended first so that borders stay flat
cov = np.zeros(N * N, np.uint8); cov[IDX] = 1; cov = cov.reshape(N, N)
hg = grid(HGT); inv = 1 - cov
_, lab = cv2.distanceTransformWithLabels(inv, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
seed_lab = np.zeros(lab.max() + 1, np.int64); ys, xs = np.nonzero(cov); seed_lab[lab[ys, xs]] = ys * N + xs
NEAR = seed_lab[lab]; near_ok = cv2.dilate(cov, np.ones((3, 3), np.uint8), iterations=24) > 0
hg = hg.ravel()[NEAR]
gx = cv2.Sobel(hg, cv2.CV_32F, 1, 0, ksize=3, scale=1 / 8) / TEXEL; gy = cv2.Sobel(hg, cv2.CV_32F, 0, 1, ksize=3, scale=1 / 8) / TEXEL
gx, gy = gx.ravel()[IDX].clip(-1.6, 1.6), gy.ravel()[IDX].clip(-1.6, 1.6)
tn = tn / tn[:, 2:3]; tn[:, 0] -= gx; tn[:, 1] -= gy
tn /= np.linalg.norm(tn, axis=1)[:, None]
# crevices of the painted relief darken the occlusion map
blur = cv2.GaussianBlur(hg, (0, 0), 0.0022 / TEXEL); crev = np.clip((blur - hg).ravel()[IDX] / 0.0011, 0, 1)
ao_ = np.clip(G["ao"], 0, 1) ** 1.1 * (1 - 0.45 * crev)


def save(name, v, ch):
    g = np.zeros((N * N, ch), np.uint8); g[IDX] = np.clip(np.round(v.reshape(-1, ch) * 255), 0, 255).astype(np.uint8)
    g = g[NEAR.ravel()].reshape(N, N, ch)                              # bleed every island into the margin around it
    g = g[::-1]
    cv2.imwrite(os.path.join(TEX, "FM_%s_%s.png" % (KEY, name)), g[..., ::-1] if ch == 3 else g[..., 0], [cv2.IMWRITE_PNG_COMPRESSION, 3])


save("BaseColor", COL, 3); save("Normal", tn * 0.5 + 0.5, 3); save("Roughness", ROU, 1); save("AO", ao_, 1)
print("FM_TEX_DONE", KEY, "%.1fs" % (time.time() - T0), flush=True)
