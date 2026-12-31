"""Fight Motion athlete - anatomical forms.

Every superficial muscle is a stroke on the skin: a path (origin -> insertion), a half width and a height along
it. Strokes are joined with a smooth maximum, so the grooves between neighbouring muscles appear where two
bellies meet, as they do on a lean body. The function depends on the position only, so the same anatomy can be
evaluated on the game mesh and on a much denser mesh for the normal map.

Limb coordinates: t along the bone (0 = upper joint, 1 = lower joint), angle around it (0 = front, 90 = outer
side, 180 = back, -90 = inner side). Trunk coordinates: x, z in metres on the front or back surface."""
import math

import numpy as np

from common import smooth01, smax, unit

# bone: [(points (t, angle)), half widths mm, heights mm]
LIMB = {
    "upperarm": [
        # deltoid: anterior, middle, posterior head
        ([(-0.10, 20), (0.10, 28), (0.30, 48), (0.47, 74)], (24, 34, 27, 8), (7, 20, 14, 1.5)),
        ([(-0.10, 88), (0.10, 88), (0.30, 86), (0.49, 84)], (24, 32, 24, 8), (7, 13.0, 10, 1.5)),
        ([(-0.08, 160), (0.10, 146), (0.30, 122), (0.47, 96)], (24, 34, 27, 8), (7, 20, 14, 1.5)),
        # biceps (two heads read as one long belly), brachialis
        ([(0.24, 4), (0.42, 4), (0.62, 0), (0.80, -4), (0.97, -8)], (13, 23, 28, 22, 8), (1, 8, 13, 8, 1)),
        ([(0.52, 58), (0.70, 58), (0.92, 48)], (9, 14, 8), (1, 5.5, 1)),
        # triceps: lateral, long, medial head
        ([(0.18, 146), (0.36, 137), (0.52, 138), (0.72, 156)], (11, 21, 21, 8), (1, 9, 9, 0)),
        ([(0.12, -158), (0.34, -160), (0.54, -160), (0.78, -172)], (13, 24, 25, 9), (1, 9, 9, 0)),
        ([(0.58, -122), (0.76, -128), (0.94, -140)], (9, 14, 8), (0, 5, 1)),
        ([(0.985, 180), (1.02, 180)], (14, 13), (5.5, 4.5)),                                     # olecranon
        ([(0.98, -95), (1.0, -98)], (10, 9), (4, 3.5)),                                          # medial epicondyle
    ],
    "lowerarm": [
        ([(-0.22, 72), (-0.06, 58), (0.14, 36), (0.32, 20), (0.60, 8)], (9, 16, 22, 19, 7), (0.5, 8, 11, 8, 0)),   # brachioradialis
        ([(-0.05, 86), (0.12, 76), (0.32, 58), (0.62, 40)], (9, 17, 17, 6), (1, 8, 6.5, 0)),                      # ext. carpi radialis
        ([(0.02, 118), (0.20, 112), (0.42, 102), (0.72, 92)], (9, 17, 16, 6), (1, 7, 5.5, 0)),                    # ext. digitorum
        ([(0.05, 150), (0.24, 146), (0.46, 136), (0.72, 128)], (8, 13, 12, 6), (1, 5, 4, 0)),                     # ext. carpi ulnaris
        ([(-0.04, -78), (0.14, -66), (0.32, -48), (0.62, -24)], (12, 25, 23, 8), (2, 10, 8, 0)),                  # flexors
        ([(0.02, -122), (0.18, -122), (0.40, -112), (0.72, -96)], (10, 20, 18, 7), (1, 8, 6.5, 0)),               # flexor carpi ulnaris
        ([(0.95, 172), (0.98, 168)], (8, 8), (3, 3)),                                                             # ulnar head
    ],
    "thigh": [
        ([(0.06, 6), (0.26, 3), (0.48, 1), (0.70, 0), (0.88, 0)], (15, 28, 32, 24, 11), (1, 7, 9, 7, 1)),          # rectus femoris
        ([(0.14, 72), (0.36, 62), (0.58, 52), (0.78, 44), (0.92, 36)], (24, 40, 42, 32, 12), (2, 8, 10, 9, 1)),    # vastus lateralis
        ([(0.46, -34), (0.64, -38), (0.80, -42), (0.91, -40), (0.985, -34)], (12, 24, 32, 30, 11), (1, 8, 13.5, 12.5, 1)),   # vastus medialis
        ([(0.00, 34), (0.18, -4), (0.36, -46), (0.60, -82), (0.86, -104)], (11, 13, 13, 12, 9), (1.5, 3, 3.5, 3, 1)),       # sartorius
        ([(0.06, -70), (0.24, -72), (0.44, -76), (0.62, -92)], (28, 40, 34, 12), (1, 6, 5, 0)),                    # adductors
        ([(0.20, 172), (0.42, 160), (0.66, 146), (0.92, 124), (1.05, 116)], (18, 30, 27, 13, 6), (2, 8, 8, 4, 1)),  # biceps femoris
        ([(0.20, -172), (0.42, -162), (0.66, -148), (0.92, -126), (1.05, -120)], (18, 30, 27, 13, 6), (2, 8, 8, 4, 1)),  # semitendinosus
        ([(0.955, 0), (0.995, 0), (1.03, 0)], (24, 29, 21), (4, 7.0, 3)),                                          # patella
        ([(0.97, 46), (1.03, 44)], (16, 16), (3, 3)), ([(0.985, -46), (1.04, -44)], (17, 17), (3.5, 3.5)),
    ],
    "calf": [
        ([(0.05, 0), (0.12, 0), (0.17, 0)], (13, 13, 16), (3, 3, 4)),                                              # patellar tendon, tuberosity
        ([(-0.03, -158), (0.12, -148), (0.25, -146), (0.38, -152), (0.47, -164)], (14, 32, 37, 27, 9), (1, 10, 14, 9, 0)),   # gastrocnemius med.
        ([(-0.03, 158), (0.11, 148), (0.23, 146), (0.34, 152), (0.42, 164)], (14, 30, 34, 25, 9), (1, 9, 12, 8, 0)),        # gastrocnemius lat.
        ([(0.20, 112), (0.40, 118), (0.58, 130), (0.76, 152)], (9, 15, 15, 7), (1, 5.5, 4.5, 0)),                  # soleus
        ([(0.20, -108), (0.40, -112), (0.58, -126), (0.76, -150)], (9, 15, 15, 7), (1, 5.5, 4.5, 0)),
        ([(0.06, 34), (0.22, 27), (0.42, 21), (0.72, 8)], (10, 18, 16, 7), (1, 7, 5.5, 0)),                        # tibialis anterior
        ([(0.06, 74), (0.24, 72), (0.46, 80), (0.76, 104)], (9, 14, 13, 6), (1, 4.5, 3.5, 0)),                     # peroneus
        ([(0.66, 180), (0.84, 180), (0.99, 180)], (8, 8, 11), (1.5, 3.5, 2)),                                      # Achilles tendon
    ],
}
# relief relative to the tables, tuned against the reference sheet (the girths are solved afterwards)
GAIN = {"upperarm": 1.30, "lowerarm": 1.15, "thigh": 1.85, "calf": 1.25, "front": 1.75, "back": 1.50}
# grooves cut after the union: bone: (points, half width mm, depth mm)
LIMB_CUTS = {
    "upperarm": [([(0.36, 62), (0.62, 64), (0.90, 66)], 6, 2.5), ([(0.36, -58), (0.62, -62), (0.92, -66)], 7, 3.0)],
    "thigh": [([(0.30, 30), (0.55, 24), (0.82, 18)], 7, 2.2), ([(0.50, -17), (0.70, -18), (0.88, -15)], 7, 2.2),
              ([(0.30, 108), (0.55, 104), (0.86, 92)], 8, 3.0)],
    "calf": [([(0.08, 180), (0.24, 180), (0.40, 180)], 7, 2.2)],
}
# trunk: (side, points (x, z), half widths mm, heights mm)
TRUNK = [
    ("front", [(0.182, 1.432), (0.140, 1.450), (0.085, 1.464), (0.026, 1.472)], (24, 42, 44, 22), (3, 8, 9, 3)),       # pectoralis: three fibre groups
    ("front", [(0.186, 1.412), (0.142, 1.420), (0.086, 1.420), (0.024, 1.424)], (24, 48, 50, 24), (3, 11, 12, 4)),
    ("front", [(0.184, 1.400), (0.146, 1.391), (0.092, 1.383), (0.028, 1.388)], (22, 34, 36, 20), (3, 9, 9.5, 3.5)),
    ("front", [(0.014, 1.302), (0.040, 1.304), (0.066, 1.300)], (18, 26, 18), (3, 6, 3)),                               # rectus abdominis: rows
    ("front", [(0.014, 1.249), (0.040, 1.250), (0.067, 1.248)], (17, 24, 17), (3, 6.5, 3)),
    ("front", [(0.014, 1.197), (0.040, 1.197), (0.066, 1.196)], (17, 24, 17), (3, 6.5, 3)),
    ("front", [(0.033, 1.140), (0.032, 1.085), (0.024, 1.020), (0.012, 0.965)], (25, 27, 20, 9), (5, 5.5, 4, 1)),
    ("front", [(0.128, 1.225), (0.120, 1.160), (0.108, 1.100), (0.082, 1.040)], (20, 28, 28, 14), (2, 6, 6.5, 2)),      # external oblique
    ("front", [(0.166, 1.335), (0.138, 1.322), (0.112, 1.300)], (9, 11, 7), (2, 5, 1)),                                # serratus
    ("front", [(0.166, 1.303), (0.140, 1.290), (0.114, 1.268)], (9, 11, 7), (2, 5, 1)),
    ("front", [(0.160, 1.272), (0.138, 1.258), (0.114, 1.236)], (8, 10, 7), (1, 4, 1)),
    ("front", [(0.020, 1.497), (0.075, 1.507), (0.130, 1.517), (0.185, 1.512)], (8, 8, 8, 9), (2, 4, 4, 2)),           # clavicle
    ("front", [(0.054, 1.640), (0.042, 1.602), (0.027, 1.566), (0.014, 1.535)], (9, 11, 10, 7), (1.5, 3.2, 3.2, 2)),            # sternocleidomastoid
    ("back", [(0.178, 1.395), (0.158, 1.330), (0.120, 1.240), (0.060, 1.150), (0.022, 1.095)], (24, 44, 46, 30, 10), (3, 10, 10, 6, 1)),   # latissimus
    ("back", [(0.018, 1.585), (0.060, 1.562), (0.110, 1.538), (0.165, 1.518)], (22, 32, 30, 18), (4, 9, 9, 3)),         # trapezius: upper, middle, lower
    ("back", [(0.022, 1.505), (0.070, 1.500), (0.130, 1.498)], (24, 32, 16), (5, 7, 2)),
    ("back", [(0.026, 1.440), (0.028, 1.370), (0.016, 1.285)], (26, 24, 9), (6, 5, 1)),
    ("back", [(0.168, 1.445), (0.130, 1.432), (0.085, 1.418)], (18, 30, 18), (3, 8, 3)),                                # infraspinatus
    ("back", [(0.178, 1.408), (0.140, 1.382), (0.098, 1.362)], (14, 20, 13), (3, 7, 2)),                                # teres major
    ("back", [(0.036, 1.250), (0.036, 1.170), (0.034, 1.090), (0.030, 1.035)], (14, 21, 22, 13), (2, 8, 8.5, 3)),       # erector spinae
]
TRUNK_CUTS = [
    ("front", [(0.0, 1.465), (0.0, 1.41), (0.0, 1.362)], 12, 3.6), ("front", [(0.0, 1.32), (0.0, 1.20), (0.0, 1.10)], 10, 2.0),
    ("back", [(0.0, 1.50), (0.0, 1.30), (0.0, 1.06)], 15, 3.8),
]


def spline(P, n=22):
    """Catmull-Rom through the rows of P (any dimension), n samples."""
    P = np.asarray(P, float)
    if len(P) == 2:
        u = np.linspace(0, 1, n)[:, None]
        return P[0] * (1 - u) + P[1] * u
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for u in np.linspace(0, len(P) - 1 - 1e-9, n):
        i = int(u); f = u - i
        p0, p1, p2, p3 = Q[i], Q[i + 1], Q[i + 2], Q[i + 3]
        out.append(0.5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3))
    return np.array(out)


def path_distance(X, C):
    """Distance of points X to the polyline C and the parameter (0..len-1) of the nearest point."""
    best = np.full(len(X), 1e9); par = np.zeros(len(X))
    for i in range(len(C) - 1):
        a, d = C[i], C[i + 1] - C[i]
        L2 = max(float(d @ d), 1e-12)
        t = np.clip(((X - a) @ d) / L2, 0, 1)
        q = np.linalg.norm(X - a - t[:, None] * d, axis=1)
        m = q < best
        best[m] = q[m]; par[m] = i + t[m]
    return best, par


class Anatomy:
    """Strokes placed on a smooth body (cast = function(origin, direction) -> surface point or None)."""

    def __init__(self, H, T, cast, mirror=True):
        self.strokes, self.cuts = [], []
        for bone, specs in LIMB.items():
            for side, sx in (("l", 1.0), ("r", -1.0)):
                place = self._limb(H, T, bone, side, sx, cast)
                for pts, w, h in specs:
                    self._add([place(t, a) for t, a in pts], w, h, bone + "_" + side)
                for pts, w, d in LIMB_CUTS.get(bone, []):
                    self.cuts.append((spline([place(t, a) for t, a in pts]), w * 1e-3, GAIN[bone] * d * 1e-3, bone + "_" + side))
        for where, pts, w, h in TRUNK:
            for sx in (1.0, -1.0):
                self._add([self._trunk(cast, where, sx * x, z) for x, z in pts], w, h, where)
        for where, pts, w, d in TRUNK_CUTS:
            self.cuts.append((spline([self._trunk(cast, where, x, z) for x, z in pts]), w * 1e-3, GAIN[where] * d * 1e-3, where))

    @staticmethod
    def _trunk(cast, where, x, z):
        y0, dy = (-0.6, 1.0) if where == "front" else (0.6, -1.0)
        p = cast(np.array([x, y0, z]), np.array([0.0, dy, 0.0]))
        if p is None:
            raise RuntimeError("trunk stroke misses the body at %s %.3f %.3f" % (where, x, z))
        return p

    @staticmethod
    def _limb(H, T, bone, side, sx, cast):
        o = np.array(H["%s_%s" % (bone, side)]); a = np.array(T["%s_%s" % (bone, side)]) - o
        L = float(np.linalg.norm(a)); a = a / L
        f = np.array([0.0, -1.0, 0.0]); f = unit(f - a * float(f @ a))
        lat = np.cross(a, f)
        if lat[0] * sx < 0:
            lat = -lat

        def place(t, ang):
            c = o + a * (L * t)
            d = f * math.cos(math.radians(ang)) + lat * math.sin(math.radians(ang))
            p = cast(c, d)
            if p is None or np.linalg.norm(p - c) > 0.16:
                p = c + d * 0.05
            return p
        return place

    def _add(self, P, w, h, tag):
        k = np.linspace(0, 1, len(w)); u = np.linspace(0, 1, 22)
        self.strokes.append((spline(P), np.interp(u, k, w) * 1e-3, np.interp(u, k, h) * 1e-3 * GAIN[tag.split("_")[0]], tag))

    def height(self, X, N, region, amount=1.0, k=0.0045):
        """Displacement (m) along the normal. region(tag) -> per point weight 0..1 of that body part."""
        disp = np.zeros(len(X))
        for C, w, h, tag in self.strokes:
            r = 1.7 * w.max() + 0.01
            m = np.where(((X > C.min(0) - r) & (X < C.max(0) + r)).all(1))[0]
            if tag in ("front", "back"):
                m = m[(N[m, 1] < 0.30) if tag == "front" else (N[m, 1] > -0.30)]
            if len(m) == 0:
                continue
            d, par = path_distance(X[m], C)
            i = np.arange(22)
            ww, hh = np.interp(par, i, w), np.interp(par, i, h)
            q = d / ww
            g = region(tag)[m]
            bell = hh * np.where(q < 1, (1 - q * q) * (1 + 0.25 * q * q), -2.2 * (q - 1))      # full belly, crisp edge
            bell = bell * g - (1 - g) * 0.02
            disp[m] = smax(disp[m], bell, k * (1.7 if tag in ("front", "back") else 1.0))
        for C, w, dep, tag in self.cuts:
            r = 3 * w
            m = np.where(((X > C.min(0) - r) & (X < C.max(0) + r)).all(1))[0]
            if tag in ("front", "back"):
                m = m[(N[m, 1] < 0.1) if tag == "front" else (N[m, 1] > -0.1)]
            if len(m) == 0:
                continue
            d, par = path_distance(X[m], C)
            ends = smooth01(0, 4, par) * (1 - smooth01(17, 21, par))
            disp[m] -= dep * np.exp(-(d / w) ** 2) * ends * region(tag)[m]
        return disp * amount
