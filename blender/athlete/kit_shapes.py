"""Fight Motion athlete - panel layout of gloves and shin guards.

The same signed-distance functions drive the geometry (padding steps) and the textures (seams, piping, stitching),
so every painted seam sits exactly on its modelled edge. Units: metres. Negative = inside a panel."""
import numpy as np

from common import smooth01, smin


def box(u, v, u0, u1, v0, v1, r):
    qx = np.abs(u - 0.5 * (u0 + u1)) - 0.5 * (u1 - u0) + r
    qy = np.abs(v - 0.5 * (v0 + v1)) - 0.5 * (v1 - v0) + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


# ------------------------------------------------------------------ gloves
# hand frame of the left hand: u = wrist -> knuckles, v = little finger (-) -> index finger (+), s = back (+1) / palm (-1)
class Glove:
    def __init__(self, k):
        self.k = k                                   # wrist joint -> middle knuckle (m)

    def panels(self, u, v, s):
        """dict of signed distances of all panels at the given hand coordinates."""
        K = self.k
        c = -0.012                                   # the back of the hand is wider towards the little finger
        fan = 1 + 0.16 * (u / K - 0.6)
        vv = (v - c) / fan
        d = {}
        d["back"] = box(u, vv, 0.375 * K, 1.045 * K, -0.0465, 0.0445, 0.015)
        d["low1"] = box(u, vv, 0.055 * K, 0.330 * K, 0.0015, 0.0350, 0.006)
        d["low2"] = box(u, vv, 0.055 * K, 0.330 * K, -0.0380, -0.0015, 0.006)
        d["cuff"] = np.abs(u - self.cuff_mid) - 0.5 * self.cuff_len
        d["palm_top"] = box(u, vv, 0.70 * K, 0.97 * K, -0.042, 0.043, 0.012)
        d["palm_heel"] = box(u, vv, 0.10 * K, 0.63 * K, -0.045, -0.014, 0.012)
        d["hole"] = np.hypot((u - 0.41 * K) / 1.42, (vv - 0.0070 - 0.24 * (u - 0.41 * K))) - 0.0182
        return d

    cuff_len, cuff_mid = 0.062, -0.040

    def thickness(self, u, v, s, finger_t, finger_dorsal, thumb):
        """Material thickness (m). finger_t: position along the first phalanx (<0 = not on a finger)."""
        P = self.panels(u, v, s)
        on = lambda d, w=0.0045: smooth01(0.0010, -w, d)            # noqa: E731
        back, palm = smooth01(-0.05, 0.42, s), smooth01(0.05, -0.45, s)
        fin = finger_t >= 0
        t = np.full(len(u), 0.0026)
        t = np.where((~finger if False else (finger_t < 0)) & (~thumb) & (u > 0.02), 0.0026 + 0.0026 * smooth01(0.30, 0.05, np.abs(s)), t)       # fuller edge of the hand
        hand = (~fin) & (~thumb) & (u > -0.006)
        t = np.where(hand, t + 0.0168 * on(P["back"]) * back + 0.0076 * np.maximum(on(P["low1"], .003), on(P["low2"], .003)) * back, t)
        t = np.where(hand, t + (0.0040 * on(P["palm_top"]) + 0.0036 * on(P["palm_heel"])) * palm, t)
        # one pad over the first joint of each finger
        fp = smooth01(0.06, 0.20, finger_t) * smooth01(0.97, 0.84, finger_t)
        t = np.where(fin, 0.0021 + 0.0084 * fp * smooth01(-0.10, 0.60, finger_dorsal), t)
        t = np.where(thumb, 0.0028 + 0.0022 * smooth01(0.0, 0.6, s), t)
        cuff = on(P["cuff"], 0.003)
        t = np.where(u < 0.012, np.maximum(t, 0.0034 + 0.0092 * cuff), t)
        t = np.where(hand, t * (1 - on(P["hole"], 0.0020) * palm) + 0.0003 * on(P["hole"], 0.0020) * palm, t)
        return t


SLEEVE_T = 0.450                      # sleeve length along the upper arm, read from the sheet


# ------------------------------------------------------------------ shin guards
# shin frame: s = arc length from the front ridge (+ = outer side), m = distance below the knee joint, both in metres
SHIN = dict(top=0.062, side_top=0.096, bottom=0.402, panel_bottom=0.374, panel_half_top=0.060, panel_half_bot=0.043, edge_deg=104.0)
STRAPS = ((0.176, 0.232), (0.358, 0.402))         # upper and lower elastic strap


def panel_half(m):
    """Half width (arc length) of the raised centre panel."""
    return np.interp(m, [SHIN["top"], 0.12, 0.25, SHIN["panel_bottom"]], [0.0580, 0.0595, 0.0520, 0.0415])


def shin_panel(s, m):
    """Signed distance to the raised centre panel."""
    dx = np.abs(s) - panel_half(m)
    dy = m - SHIN["panel_bottom"]
    r = 0.012
    return np.hypot(np.maximum(dx + r, 0), np.maximum(dy + r, 0)) + np.minimum(np.maximum(dx + r, dy + r), 0) - r


def shin_top(s):
    """Upper edge of the guard: high over the shin, stepping down to the side wings."""
    a = np.abs(s)
    return SHIN["top"] + 0.0045 * np.cos(np.clip(a / 0.05, 0, 1) * np.pi) * -1 + 0.0035 + 0.030 * smooth01(0.050, 0.074, a) + 0.012 * smooth01(0.08, 0.14, a)
