"""Full-quality stills: python still.py shot:frame shot:frame ... -> build/stills"""
import json, os, subprocess, sys
import render
from fm_core import project
B = render.BUILD; want = [a.split(":") for a in sys.argv[1:]]; items = []; F = {s["id"]: d for s, d, f in render.folders()}
for i, f in want:
    d = os.path.join(B, "stills", i); os.makedirs(d, exist_ok=True); json.dump(F[i], open(d + "/shot.json", "w"))
    p = d + "/f_%04d.png" % int(f)
    if os.path.exists(p): os.remove(p)
    items.append({"file": d + "/shot.json", "dir": d, "frames": [int(f)]})
json.dump({"width": 1920, "height": 1080, "fps": 30, "quality": render.Q, "textures": B + "/textures", "textures_blue": B + "/textures_blue", "shots": items}, open(B + "/spec_still.json", "w"))
r = subprocess.run([project.load_local()["blender"], "-b", os.path.join(render.ROOT, "assets", "fm_base.blend"), "--python", os.path.join(render.ROOT, "blender", "render_episode.py"), "--", "--spec", B + "/spec_still.json"], capture_output=True, text=True, errors="replace")
print("\n".join(l for l in r.stdout.splitlines() if "FM_SHOT" in l or "Error" in l or "Time:" in l))
