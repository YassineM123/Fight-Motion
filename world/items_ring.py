"""Fight Motion world - the boxing ring and what stands around it on fight night."""
import math
import random

from kit import Part, arc, item, sag, xf
from mats import M, P


@item()
def boxing_ring(coll=None, inside=5.6, platform=1.0, open_front=False, canvas="canvas_dark", logo=True, name="FM_Ring"):
    """Ring standing on the floor, canvas top at z = platform. open_front leaves out the ropes, posts and pads on -Y
    (the camera side) so nothing crosses the picture."""
    p = Part(name)
    S = inside
    half = S / 2 + 0.16                              # posts
    out = S / 2 + 0.85                               # platform edge
    z0 = platform
    p.box((2 * out, 2 * out, 0.07), (0, 0, z0 - 0.035), mat=M(canvas), bevel=0.02, seg=3)
    p.box((2 * out - 0.02, 2 * out - 0.02, 0.10), (0, 0, z0 - 0.12), mat=M("wood_black"), bevel=0.004)
    if platform > 0.3:
        for k in range(4):
            if open_front and k == 3:
                continue
            T = xf(rot=(0, 0, 90 * k))
            p.box((2 * out - 0.06, 0.02, platform - 0.18), (0, out - 0.04, (platform - 0.17) / 2), mat=M("canvas_black"), bevel=0.003, M=T)
            p.sign(2 * out - 0.5, (2 * out - 0.5) / 8, (0, out - 0.028, platform * 0.5 - 0.06), (0, 0, 180), P("apron.png", rough=0.6), M=T)
    if logo:
        p.floor(3.7, 3.7, (0, 0, z0 + 0.0015), mat=P("ring_logo.png", rough=0.8, alpha=True))
    corners = (((-1, -1), "red"), ((1, 1), "blue"), ((-1, 1), "white"), ((1, -1), "white"))
    heights = (0.46, 0.76, 1.06, 1.36)
    rope_mats = ("rope_white", "rope_red", "rope_white", "rope_red")
    for (sx, sy), color in corners:
        if open_front and sy < 0:
            continue
        x, y = sx * half, sy * half
        p.cyl(0.055, 1.52, (x, y, z0), mat=M("paint_black" if color == "white" else "paint_" + color), seg=20, bevel=0.01)
        p.sphere(0.058, (x, y, z0 + 1.52), M("chrome"), scale=(1, 1, 0.6), seg=16, rings=8)
        ang = math.degrees(math.atan2(-sy, -sx))             # towards the centre
        T = xf((x - sx * 0.17, y - sy * 0.17, z0 + 0.92), (0, 0, ang - 90))
        p.box((0.25, 0.13, 1.08), mat=M("leather_" + color), bevel=0.04, seg=3, M=T)
        p.sign(0.17, 0.68, (0, -0.0665, 0), mat=P("corner_%s.png" % color, rough=0.5), M=T)
        for h in heights:
            p.cyl(0.014, 0.2, mat=M("chrome"), seg=10, M=xf((x, y, z0 + h), (0, 0, ang)) @ xf((0, 0, 0), (0, 90, 0)))
    for k in range(4):
        if open_front and k == 3:
            continue
        T = xf(rot=(0, 0, 90 * k))
        for h, m in zip(heights, rope_mats):
            pts = sag((-half + 0.2, half - 0.06, z0 + h), (half - 0.2, half - 0.06, z0 + h), 0.018, 20)
            p.tube(pts, 0.019, M(m), seg=10, M=T)
        for fx in (-S / 6, S / 6):
            p.strip([(fx, half - 0.06, z0 + heights[0] - 0.02), (fx, half - 0.06, z0 + heights[-1] + 0.02)], 0.03, 0.045, M("canvas_white"), side=(1, 0, 0), M=T)
    if platform > 0.5:                                       # steps at the red and the blue corner
        for (sx, sy), color in corners[:2]:
            if open_front and sy < 0:
                continue
            ang = math.degrees(math.atan2(sy, sx))
            T = xf((sx * (out + 0.02), sy * (out + 0.02), 0), (0, 0, ang - 90)) @ xf((0, 0.38, 0))
            n = 3
            for i in range(n):
                hh = platform * (n - i) / (n + 0.0) - 0.02
                p.box((0.9, 0.27, 0.04), (0, -0.30 + i * 0.27, hh - 0.02), mat=M("wood_black"), bevel=0.004, M=T)
                p.box((0.9, 0.022, 0.012), (0, -0.30 + i * 0.27 + 0.12, hh + 0.004), mat=M("paint_" + color), bevel=0.002, M=T)
            for sxx in (-0.44, 0.44):
                p.box((0.03, 0.85, platform), (sxx, -0.02, platform / 2 - 0.02), (0, 0, 0), M("paint_black"), bevel=0.004, M=T)
    return p.finish(coll)


@item()
def chair(coll=None, name="FM_Chair"):
    """Folding chair facing -Y."""
    p = Part(name)
    k = M("paint_black")
    p.box((0.40, 0.38, 0.03), (0, 0, 0.45), mat=M("leather_black"), bevel=0.012, seg=3)
    p.box((0.40, 0.03, 0.22), (0, 0.20, 0.78), (-8, 0, 0), M("leather_black"), bevel=0.012, seg=3)
    for sx in (-0.2, 0.2):
        p.rod((sx, -0.2, 0), (sx, 0.22, 0.9), 0.011, k, seg=8)
        p.rod((sx, 0.2, 0), (sx, -0.17, 0.45), 0.011, k, seg=8)
    return p.finish(coll)


@item()
def judges_table(coll=None, name="FM_JudgesTable"):
    """Ringside table with cloth, a monitor, a bell and papers; faces +Y (towards the ring)."""
    p = Part(name)
    p.box((2.4, 0.7, 0.04), (0, 0, 0.74), mat=M("canvas_black"), bevel=0.008)
    p.box((2.38, 0.02, 0.72), (0, 0.34, 0.36), mat=M("canvas_black"), bevel=0.002)
    for sx in (-1.19, 1.19):
        p.box((0.02, 0.68, 0.72), (sx, 0, 0.36), mat=M("canvas_black"), bevel=0.002)
    p.sign(1.9, 0.24, (0, 0.352, 0.38), (0, 0, 180), P("apron.png", rough=0.6))
    p.box((0.5, 0.03, 0.3), (-0.6, 0.05, 0.96), (8, 0, 0), M("plastic_black"), bevel=0.006)
    p.sign(0.46, 0.26, (-0.6, 0.032, 0.96), (8, 0, 0), P("led_versus.png", rough=0.2, emission=1.6))
    p.box((0.18, 0.14, 0.05), (-0.6, 0.06, 0.785), mat=M("plastic_black"), bevel=0.006)
    T = xf((0.25, 0.0, 0.76))
    p.lathe([(0, 0), (0.07, 0), (0.075, 0.01), (0.05, 0.03), (0.012, 0.035), (0.01, 0.055), (0.03, 0.062), (0.06, 0.08), (0.066, 0.095), (0.05, 0.09), (0, 0.075)], M("brass"), seg=24, M=T)
    for x, rz in ((0.7, 8), (0.95, -12)):
        p.box((0.21, 0.297, 0.004), (x, -0.05, 0.763), (0, 0, rz), M("plastic_white"), bevel=0.0005)
    return p.finish(coll)


@item()
def barrier(coll=None, length=2.3, name="FM_Barrier"):
    """Steel crowd barrier along X."""
    p = Part(name)
    st = M("galvanised")
    pts = [(-length / 2, 0, 0.12), (-length / 2, 0, 1.0)] + [(v.x, 0, v.z) for v in arc((-length / 2 + 0.08, 0, 1.0), 0.08, 180, 90, 4, 'Y')]
    pts += [(v.x, 0, v.z) for v in arc((length / 2 - 0.08, 0, 1.0), 0.08, 90, 0, 4, 'Y')] + [(length / 2, 0, 1.0), (length / 2, 0, 0.12)]
    p.tube(pts, 0.019, st, seg=10)
    p.rod((-length / 2, 0, 0.2), (length / 2, 0, 0.2), 0.017, st, seg=10)
    n = int(length / 0.13)
    for i in range(1, n):
        x = -length / 2 + i * length / n
        p.rod((x, 0, 0.2), (x, 0, 1.08), 0.008, st, seg=6)
    for sx in (-length / 2 + 0.12, length / 2 - 0.12):
        p.box((0.05, 0.6, 0.012), (sx, 0, 0.006), mat=st, bevel=0.003)
        p.rod((sx, 0, 0.012), (sx, 0, 0.2), 0.016, st, seg=8)
    return p.finish(coll)


@item()
def tv_camera(coll=None, name="FM_TVCamera"):
    """Broadcast camera on a tripod, lens to +Y."""
    p = Part(name)
    k = M("plastic_black")
    for i in range(3):
        a = math.radians(90 + 120 * i)
        p.rod((0.05 * math.cos(a), 0.05 * math.sin(a), 1.18), (0.55 * math.cos(a), 0.55 * math.sin(a), 0), 0.018, M("paint_black"), seg=8)
        p.rod((0.3 * math.cos(a), 0.3 * math.sin(a), 0.6), (0, 0, 0.5), 0.008, M("chrome"), seg=6)
    p.cyl(0.07, 0.1, (0, 0, 1.16), mat=M("paint_black"), seg=16, bevel=0.01)
    p.box((0.2, 0.46, 0.24), (0, 0, 1.4), mat=k, bevel=0.02, seg=3)
    p.cyl(0.07, 0.24, mat=k, seg=20, bevel=0.01, M=xf((0, 0.23, 1.4), (-90, 0, 0)))
    p.cyl(0.085, 0.07, mat=M("plastic_grey"), seg=20, bevel=0.008, M=xf((0, 0.44, 1.4), (-90, 0, 0)))
    p.cyl(0.066, 0.004, mat=M("glass_dark"), seg=20, M=xf((0, 0.512, 1.4), (-90, 0, 0)))
    p.box((0.2, 0.03, 0.14), (0, -0.26, 1.56), (12, 0, 0), k, bevel=0.008)
    p.sign(0.17, 0.11, (0, -0.2765, 1.557), (12, 0, 0), P("led_versus.png", rough=0.2, emission=1.2))
    p.rod((0.12, -0.05, 1.3), (0.34, -0.5, 1.12), 0.011, M("chrome"), seg=8)
    p.sphere(0.012, (0.085, 0.2, 1.53), M("led_red"), seg=8, rings=6)
    return p.finish(coll)


@item("hang")
def truss(coll=None, length=8.0, side=0.3, name=None):
    """Box truss along X, centred, hanging with its top chord on z = 0."""
    p = Part(name or "FM_Truss%d" % round(length * 10))
    al = M("galvanised")
    h = side / 2
    for sy in (-h, h):
        for sz in (0.0, -side):
            p.rod((-length / 2, sy, sz), (length / 2, sy, sz), 0.024, al, seg=8)
    n = max(2, round(length / (side * 1.6)))
    for i in range(n + 1):
        x = -length / 2 + i * length / n
        for a, b in (((x, -h, 0), (x, h, 0)), ((x, -h, -side), (x, h, -side)), ((x, -h, 0), (x, -h, -side)), ((x, h, 0), (x, h, -side))):
            p.rod(a, b, 0.012, al, seg=6)
        if i < n:
            x2 = x + length / n
            for sy in (-h, h):
                p.rod((x, sy, 0 if i % 2 else -side), (x2, sy, -side if i % 2 else 0), 0.01, al, seg=6)
            for sz in (0.0, -side):
                p.rod((x, -h if i % 2 else h, sz), (x2, h if i % 2 else -h, sz), 0.01, al, seg=6)
    return p.finish(coll)


def _can(p, T, lens="lens"):
    """Stage light hanging from the frame origin, beam along local -Z after the tilt in T."""
    k = M("paint_black")
    p.lathe([(0.03, 0.0), (0.09, -0.02), (0.105, -0.06), (0.105, -0.30), (0.112, -0.31), (0.112, -0.33), (0.098, -0.33), (0.098, -0.30)], k, seg=20, M=T)
    p.cyl(0.097, 0.004, mat=M(lens), seg=20, M=T @ xf((0, 0, -0.318)))
    p.cyl(0.03, 0.03, mat=k, seg=10, M=T)


@item("hang")
def stage_light(coll=None, tilt=25.0, lens="lens", name=None):
    """One can on a clamp; origin on the truss chord."""
    p = Part(name or "FM_StageLight_%s" % lens)
    p.box((0.05, 0.07, 0.07), (0, 0, -0.01), mat=M("steel_dark"), bevel=0.006)
    p.tube([(-0.13, 0, -0.22), (-0.13, 0, -0.09), (-0.08, 0, -0.05), (0.08, 0, -0.05), (0.13, 0, -0.09), (0.13, 0, -0.22)], 0.008, M("steel_dark"), seg=6)
    _can(p, xf((0, 0, -0.14), (tilt, 0, 0)), lens)
    return p.finish(coll)


@item("hang")
def lighting_rig(coll=None, size=8.0, name="FM_LightingRig"):
    """Square truss with stage lights aimed at the centre; hangs with its top on z = 0."""
    p = Part(name)
    al = M("galvanised")
    s, h = 0.3, size / 2
    for k in range(4):
        T = xf(rot=(0, 0, 90 * k)) @ xf((0, h, 0))
        for sy in (-s / 2, s / 2):
            for sz in (0.0, -s):
                p.rod((-h - s / 2, sy, sz), (h + s / 2, sy, sz), 0.024, al, seg=8, )if False else p.tube([(-h - s / 2, sy, sz), (h + s / 2, sy, sz)], 0.024, al, seg=8, M=T)
        n = round(size / 0.5)
        for i in range(n + 1):
            x = -h + i * size / n
            p.tube([(x, -s / 2, 0), (x, s / 2, 0), (x, s / 2, -s), (x, -s / 2, -s)], 0.011, al, seg=5, closed=True, M=T)
            if i < n:
                x2 = x + size / n
                p.tube([(x, -s / 2, 0 if i % 2 else -s), (x2, -s / 2, -s if i % 2 else 0)], 0.009, al, seg=5, M=T)
                p.tube([(x, s / 2, -s if i % 2 else 0), (x2, s / 2, 0 if i % 2 else -s)], 0.009, al, seg=5, M=T)
        for j in range(5):
            x = -h * 0.72 + j * h * 0.36
            lens = "lens" if j % 2 == 0 else ("lens_red" if k % 2 == 0 else "lens_blue")
            _can(p, T @ xf((x, -s / 2 - 0.02, -s - 0.02), (0, 0, 0)) @ xf(rot=(-38, 0, 0)) @ xf(rot=(0, 0, 0)), lens)
        p.chain((h, h, 0.0), (h, h, 0.9), M("steel")) if k == 0 else None
    for sx in (-h, h):
        for sy in (-h, h):
            p.rod((sx, sy, 0.0), (sx, sy, 1.6), 0.008, M("steel"), seg=6)
    return p.finish(coll)


@item("wall")
def led_screen(coll=None, w=5.0, file="led_main.png", glow=2.6, name=None):
    """Video wall, 16:9, back on y = 0, origin in its centre."""
    p = Part(name or "FM_Screen_%s" % file.split(".")[0])
    h = w * 9 / 16
    p.box((w + 0.16, 0.12, h + 0.16), (0, -0.06, 0), mat=M("paint_black"), bevel=0.01)
    p.sign(w, h, (0, -0.122, 0), mat=P(file, rough=0.25, emission=glow))
    return p.finish(coll)


@item()
def stands(coll=None, width=24.0, rows=7, seed=1, name="FM_Stands"):
    """Dark tiered seating along X rising towards +Y, with the small lights of a crowd (phones, exits)."""
    p = Part(name)
    k = M("plaster_dark")
    rnd = random.Random(seed)
    for r in range(rows):
        p.box((width, 0.85, 0.42 * (r + 1)), (0, r * 0.85, 0.21 * (r + 1)), mat=k, bevel=0)
        for i in range(int(width / 0.55)):
            x = -width / 2 + 0.3 + i * 0.55
            if rnd.random() < 0.78:                                   # a seated silhouette
                hgt = 0.62 + rnd.random() * 0.16
                p.box((0.42, 0.3, hgt), (x + rnd.uniform(-0.04, 0.04), r * 0.85 + 0.12, 0.42 * (r + 1) + hgt / 2), mat=M("foam"), bevel=0.09, seg=2)
                p.sphere(0.105, (x, r * 0.85 + 0.10, 0.42 * (r + 1) + hgt + 0.1), M("foam"), seg=8, rings=6)
                if rnd.random() < 0.10:
                    p.sphere(0.022, (x + 0.18, r * 0.85 - 0.02, 0.42 * (r + 1) + hgt * 0.9), M("neon_white"), seg=6, rings=4)
    p.box((width, 0.2, 1.1), (0, -0.5, 0.55), mat=k, bevel=0)
    return p.finish(coll, weighted=False)
