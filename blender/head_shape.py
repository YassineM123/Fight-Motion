"""Fight Motion - mannequin head and neck as one implicit surface (numpy only).

The faceless head of the character sheet is not an egg: it has a wide cranium,
a narrower jaw with a chin, a flat face plane and a thick neck that leaves the
skull almost flush at the back.  The shape is described here as a smooth union
of three simple volumes (cranium, jaw, neck); build_base.py moves the head and
neck vertices of the body mesh onto its surface.

All sizes are metres for the 1.8 m athlete and were measured on the silhouettes
of the character sheet (front and side view).  Axes as in the base scene:
x = athlete's left, -y = forward (face), z = up.
"""
import numpy as np

DEFAULTS = {
    "cranium_depth": 0.085,     # centre of the cranium below the crown
    "cranium_r": (0.084, 0.0985, 0.085),
    "cranium_lean": 0.10,       # the crown sits further back than the face (m per m)
    "jaw_depth": 0.162,         # centre of the jaw volume below the crown
    "jaw_forward": 0.044,
    "jaw_r": (0.058, 0.056, 0.069),
    "jaw_blend": 0.055,         # fillet between cranium and jaw (this is the face plane)
    "neck_rx": 0.0625,
    "neck_ry": 0.061,           # at the level of the chin
    "neck_flare": 0.36,         # the neck gets deeper towards the shoulders (m per m)
    "neck_blend": 0.034,        # fillet under the jaw and at the nape
    "scale": 1.0,
}


def _smin(a, b, k):
    h = np.clip(k - np.abs(a - b), 0.0, None) / k
    return np.minimum(a, b) - h * h * k * 0.25


def _ellipsoid(P, c, r):
    q = (P - c) / r
    k0 = np.linalg.norm(q, axis=1)
    k1 = np.linalg.norm(q / r, axis=1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


class HeadShape:
    """crown = top of the head (x, y of the cranium centre, z of the crown);
    neck_a / neck_b = two points on the neck axis (the neck bone)."""

    def __init__(self, crown, neck_a, neck_b, params=None):
        p = dict(DEFAULTS)
        p.update(params or {})
        self.p = p
        s = float(p["scale"])
        self.crown = np.asarray(crown, float)
        self.cc = self.crown - np.array([0.0, 0.0, p["cranium_depth"] * s])
        self.cr = np.asarray(p["cranium_r"], float) * s
        self.jc = self.crown + np.array([0.0, -p["jaw_forward"] * s, -p["jaw_depth"] * s])
        self.jr = np.asarray(p["jaw_r"], float) * s
        a, b = np.asarray(neck_a, float), np.asarray(neck_b, float)
        self.na = a
        self.nd = (b - a) / np.linalg.norm(b - a)          # points up the neck
        self.chin_z = self.crown[2] - 0.22 * s
        self.s = s

    def sdf(self, P):
        p, s = self.p, self.s
        Q = P.copy()
        Q[:, 1] -= p["cranium_lean"] * (P[:, 2] - self.cc[2])
        d = _smin(_ellipsoid(Q, self.cc, self.cr), _ellipsoid(P, self.jc, self.jr), p["jaw_blend"] * s)
        # neck: an elliptical column around the neck bone, deeper towards the shoulders
        rel = P - self.na
        t = rel @ self.nd
        rad = rel - np.outer(t, self.nd)
        below = np.clip(self.chin_z - P[:, 2], 0.0, 0.12)
        ry = (p["neck_ry"] + p["neck_flare"] * below) * s
        rx = (p["neck_rx"] + 0.5 * p["neck_flare"] * below) * s
        k = np.sqrt((rad[:, 0] / rx) ** 2 + (rad[:, 1] ** 2 + rad[:, 2] ** 2) / ry ** 2)
        neck = (k - 1.0) * np.minimum(rx, ry)
        neck = -_smin(-neck, self.jc[2] + 0.035 * s - P[:, 2], 0.03 * s)      # the column ends inside the skull
        return _smin(d, neck, p["neck_blend"] * s)

    def grad(self, P, e=5e-4):
        g = np.empty_like(P)
        for i in range(3):
            d = np.zeros(3); d[i] = e
            g[:, i] = (self.sdf(P + d) - self.sdf(P - d)) / (2 * e)
        n = np.linalg.norm(g, axis=1, keepdims=True)
        return g / np.maximum(n, 1e-9)

    def project(self, P, iters=4):
        """Nearest point on the surface (a few Newton steps along the gradient)."""
        P = np.array(P, float)
        for _ in range(iters):
            P = P - self.grad(P) * self.sdf(P)[:, None]
        return P
