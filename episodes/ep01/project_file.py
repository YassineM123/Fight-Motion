"""Writes the editable Blender project: python project_file.py  -> output/blender/FightMotion_EP01.blend"""
import json, os, subprocess, sys
import render
from render import ROOT, HERE, BUILD, Q, project
items = []
for s, d, folder in render.folders():
    b = folder.replace("frames", "bake", 1); b = b if os.path.exists(b + "/track.json") else folder; json.dump(d, open(os.path.join(b, "shot.json"), "w")); items.append({"id": s["id"], "t0": s["t0"], "file": b + "/shot.json", "track": b + "/track.json"})
if sys.argv[1:]: items = [i for i in items if i["id"] in sys.argv[1:]]
ch = os.path.join(ROOT, "assets", "character")
spec = {"width": 1920, "height": 1080, "fps": 30, "quality": Q, "textures": os.path.join(ch, "textures"), "textures_blue": os.path.join(ch, "textures_blue"), "shots": items}
p = os.path.join(BUILD, "spec_project.json"); json.dump(spec, open(p, "w")); out = os.path.join(HERE, "output", "blender", "FightMotion_EP01.blend") if not sys.argv[1:] else os.path.join(BUILD, "project_test.blend")
r = subprocess.run([project.load_local()["blender"], "-b", os.path.join(ROOT, "assets", "fm_base.blend"), "--python-exit-code", "7", "--python", os.path.join(ROOT, "blender", "episode_project.py"), "--", "--spec", p, "--out", out], capture_output=True, text=True, errors="replace")
print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if "FM_PROJECT" in l or "Error" in l or "line " in l)); sys.exit(r.returncode)
