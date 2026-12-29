"""Fight Motion - character palette from a reference image.

A photo or render of the user's character cannot be turned into a rigged 3D
model on this hardware, but its colours can be carried over to the Fight
Motion athlete: body colour, equipment colour and accent colour.
"""
import numpy as np


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(int(max(0, min(255, round(c)))) for c in rgb)


def from_image(path):
    import cv2
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit("Cannot read image: %s" % path)
    h, w = img.shape[:2]
    k = 320.0 / max(h, w)
    img = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)
    # the subject is normally in the central part of the picture
    hh, ww = img.shape[:2]
    c = img[int(hh * 0.08):int(hh * 0.95), int(ww * 0.2):int(ww * 0.8)]
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.float32)
    rgb = c[:, :, ::-1].reshape(-1, 3).astype(np.float32)
    H, S, V = hsv[:, 0], hsv[:, 1] / 255.0, hsv[:, 2] / 255.0
    out = {}
    body = (V > 0.62) & (S < 0.22)
    if body.mean() > 0.01:
        col = np.median(rgb[body], axis=0)
        out["skin"] = _hex(np.clip(col * 1.04, 0, 240))          # keep a little headroom so highlights do not clip
    sat = (S > 0.5) & (V > 0.28)
    if sat.mean() > 0.004:
        hist = np.bincount((H[sat] / 6).astype(int), minlength=30)
        b = int(hist.argmax())
        sel = sat & ((H / 6).astype(int) == b)
        out["gear_accent"] = _hex(np.percentile(rgb[sel], 60, axis=0))
    dark = V < 0.2
    if dark.mean() > 0.02:
        out["gear_primary"] = _hex(np.clip(np.median(rgb[dark], axis=0), 6, 40))
    return out
