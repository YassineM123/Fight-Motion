"""UV report from the painter exports: texels covered by more than one triangle, islands outside 0..1.   python check_uv.py [parts]"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import WORK

N = 2048
for key in (sys.argv[1:] or ["Body", "Shirt", "Shorts", "Gloves", "ShinGuards"]):
    D = np.load(os.path.join(WORK, "paint_%s.npz" % key)); uv, tri = D["uv"].astype(float), D["tri"]; P = uv[tri] * N - 0.5
    cnt = np.zeros(N * N, np.uint8); lo = np.floor(P.min(1)).astype(int); size = (np.ceil(P.max(1)).astype(int) - lo + 1).max(1)
    a, b, c = P[:, 0], P[:, 1], P[:, 2]; det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1]); prev = 0
    for k in (6, 12, 24, 48, 100, 200, 400):
        sel = np.where((np.abs(det) > 1e-9) & (size > prev) & (size <= k))[0]; prev = k; gx, gy = [g.ravel() for g in np.meshgrid(np.arange(k), np.arange(k))]
        step = max(1, int(4e6 // (k * k)))
        for s in range(0, len(sel), step):
            t = sel[s:s + step]; x = lo[t, 0][:, None] + gx; y = lo[t, 1][:, None] + gy; dx, dy = x - a[t, 0][:, None], y - a[t, 1][:, None]
            w1 = (dx * (c[t, 1] - a[t, 1])[:, None] - dy * (c[t, 0] - a[t, 0])[:, None]) / det[t][:, None]; w2 = (dy * (b[t, 0] - a[t, 0])[:, None] - dx * (b[t, 1] - a[t, 1])[:, None]) / det[t][:, None]
            m = (w1 > 1e-3) & (w2 > 1e-3) & (w1 + w2 < 0.999) & (x >= 0) & (y >= 0) & (x < N) & (y < N); np.add.at(cnt, (y * N + x)[m], 1)
    flip = float(np.minimum((det > 0).mean(), (det < 0).mean()))
    print("FM_UVCHECK %-10s coverage %.1f%%  overlap %.3f%% of used texels  flipped triangles %.3f%%  outside 0..1: %d" % (key, 100 * (cnt > 0).mean(), 100 * (cnt > 1).sum() / (cnt > 0).sum(), 100 * flip, int(((uv < 0) | (uv > 1)).any(1).sum())))
    if "--where" in os.environ.get("FM_UV", ""):
        bad = np.where(det * np.sign(np.median(det)) < 0)[0]; co = D["co"][D["lv"][tri]].mean(1); p0 = D["p0"][D["lv"][tri]].mean(1) if "p0" in D else co
        for t in bad[:14]: print("  flipped at", np.round(co[t], 3), "p0", np.round(p0[t], 3))
        hit = (cnt > 1); t_ = []
        for t in np.where(size < 60)[0]:
            x0, y0 = np.maximum(lo[t], 0); q = hit[y0 * N + x0:y0 * N + x0 + 1]
            cx, cy = np.clip(np.round(P[t].mean(0)).astype(int), 0, N - 1)
            if hit[cy * N + cx]: t_.append(t)
        for t in t_[:16]: print("  overlap at", np.round(co[t], 3), "p0", np.round(p0[t], 3))
