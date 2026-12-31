"""Fight Motion athlete - shared helpers (runs inside Blender's Python, numpy only)."""
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "assets", "character")
WORK = os.path.join(OUT, "build")

# The specification of the character (centimetres), as given by the brief.
SPEC = {"height": 185.0, "shoulder": 53.0, "chest": 112.0, "waist": 82.0, "biceps": 41.0, "inseam": 87.0,
        "head": 23.0, "foot": 28.0, "span": 190.0}
HAND_WIDE = 1.13                      # breadth of the hand against the base body, from the gloves of the sheet
SPECULAR = {"Body": 0.35, "Shirt": 0.12, "Shorts": 0.12, "Gloves": 0.32, "ShinGuards": 0.30}      # material highlight strength (0.5 = plain plastic); black cloth stays black
PALETTE = {"black": "#080808", "charcoal": "#181818", "red": "#D50016", "white": "#FFFFFF", "skin": "#E5E5E5"}


def srgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def smooth01(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smin(a, b, k):
    h = np.clip(k - np.abs(a - b), 0.0, None) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


def unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def hull_perimeter(P2):
    """Perimeter of the convex hull of 2D points: what a tape measure reads."""
    P = P2[np.lexsort((P2[:, 1], P2[:, 0]))]
    if len(P) < 3:
        return 0.0

    def half(pts):
        h = []
        for p in pts:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    H = half(P)[:-1] + half(P[::-1])[:-1]
    H = np.array(H)
    return float(np.linalg.norm(H - np.roll(H, 1, 0), axis=1).sum())


def slice_points(co, edges, origin, normal):
    """Intersection points of mesh edges with a plane."""
    n = unit(normal)
    d = (co - np.asarray(origin)) @ n
    a, b = edges[:, 0], edges[:, 1]
    hit = (d[a] > 0) != (d[b] > 0)
    a, b = a[hit], b[hit]
    t = d[a] / (d[a] - d[b])
    return co[a] + (co[b] - co[a]) * t[:, None]


def plane_axes(normal):
    n = unit(normal)
    a = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    u = unit(np.cross(n, a))
    return u, np.cross(n, u)


def tape(co, edges, origin, normal):
    P = slice_points(co, edges, origin, normal)
    if len(P) < 3:
        return 0.0
    u, v = plane_axes(normal)
    return hull_perimeter(np.stack([P @ u, P @ v], 1))


def neighbours_mean(x, ed, deg):
    acc = np.zeros_like(x)
    np.add.at(acc, ed[:, 0], x[ed[:, 1]])
    np.add.at(acc, ed[:, 1], x[ed[:, 0]])
    return acc / (deg[:, None] if x.ndim == 2 else deg)


def degrees_of(ed, n):
    deg = np.zeros(n)
    np.add.at(deg, ed[:, 0], 1)
    np.add.at(deg, ed[:, 1], 1)
    return np.maximum(deg, 1)


def vertex_normals(co, tri):
    fn = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
    n = np.zeros_like(co)
    for k in range(3):
        np.add.at(n, tri[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
