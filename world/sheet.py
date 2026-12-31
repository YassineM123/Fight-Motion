"""Fight Motion world - contact sheets of the preview pictures.

  .venv/Scripts/python.exe world/sheet.py [items|maps] [--cols 6] [--tile 384] [name ...]
"""
import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
R = os.path.join(ROOT, "assets", "world", "renders")


def sheet(kind="items", cols=6, tile=384, names=None, out=None):
    files = sorted(glob.glob(os.path.join(R, kind, "*.png")))
    if names:
        files = [f for f in files if os.path.basename(f)[:-4] in names]
    if not files:
        return None
    w0, h0 = Image.open(files[0]).size
    th = round(tile * h0 / w0)
    f = ImageFont.truetype(os.path.join(ROOT, "assets", "fonts", "BarlowCondensed-Bold.ttf"), max(14, tile // 14))
    rows = (len(files) + cols - 1) // cols
    im = Image.new("RGB", (cols * tile, rows * th), (12, 12, 14))
    d = ImageDraw.Draw(im)
    for i, p in enumerate(files):
        x, y = (i % cols) * tile, (i // cols) * th
        im.paste(Image.open(p).convert("RGB").resize((tile, th), Image.LANCZOS), (x, y))
        d.text((x + 8, y + 4), os.path.basename(p)[:-4].replace("_", " ").upper(), font=f, fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
    out = out or os.path.join(R, kind + "_sheet.jpg")
    im.save(out, quality=88)
    print(out, im.size, len(files))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = {k: int(a[a.index("--" + k) + 1]) for k in ("cols", "tile") if "--" + k in a}
    skip = {a[a.index("--" + k) + 1] for k in ("cols", "tile", "out") if "--" + k in a}
    pos = [x for x in a if not x.startswith("--") and x not in skip]
    sheet(pos[0] if pos else "items", names=pos[1:] or None, out=a[a.index("--out") + 1] if "--out" in a else None, **opt)
