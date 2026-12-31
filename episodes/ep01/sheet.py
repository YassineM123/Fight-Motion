"""Contact sheet of preview stills: python sheet.py OUT shot ids..."""
import glob, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render
out, ids = sys.argv[1], sys.argv[2:]
rows = [(s["id"], sorted(glob.glob(f.replace("frames", "preview", 1) + "/f_*.png"))) for s, d, f in render.folders() if s["id"] in ids]
W, H = 440, 248; im = Image.new("RGB", (W * 5, H * len(rows)))
for y, (i, fs) in enumerate(rows):
    for x, f in enumerate(fs[:5]): im.paste(Image.open(f).convert("RGB").resize((W, H)), (x * W, y * H))
    ImageDraw.Draw(im).text((6, y * H + 4), i, fill=(255, 255, 0), font_size=22)
im.save(out, quality=88)
