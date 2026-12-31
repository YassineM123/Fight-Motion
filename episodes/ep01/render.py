"""Renders the shots. Every shot has its own folder, named after its content: changing one shot re-renders only that one.
  python render.py [preview] [shot ids...]     preview = quarter-size stills, 5 per shot"""
import hashlib, json, os, subprocess, sys, time
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, ROOT]
import shots
from fm_core import duo_render, project
BUILD = os.path.join(HERE, "build")
Q = {"samples": 16, "motion_blur": False, "blur_speed": 1.2, "shutter": 0.5, "trace_max_roughness": 0.3, "fill_shadows": False, "duo_lights": {"key": 0.75, "fill": 0.8}, "look": 1}


def folders():
    """[(shot, sampled, frame folder)]"""
    out = []
    for s in shots.build():
        d = shots.sample(s); key = hashlib.sha1(json.dumps([{k: v for k, v in d.items() if k != "t0"}, Q], sort_keys=True).encode()).hexdigest()[:8]
        out.append((s, d, os.path.join(BUILD, "frames", s["id"] + "_" + key)))
    return out


def main(argv):
    prev = "preview" in argv; ids = [a for a in argv if a not in ("preview", "bake")]
    tex = duo_render.video_textures(os.path.join(BUILD, "textures")); blue = os.path.join(BUILD, "textures_blue"); os.makedirs(blue, exist_ok=True)
    src = os.path.join(ROOT, "assets", "character", "textures_blue")
    for f in os.listdir(src):
        if not os.path.exists(os.path.join(blue, f)): Image.open(os.path.join(src, f)).convert("RGB").resize((2048, 2048), Image.LANCZOS).save(os.path.join(blue, f))
    items = []
    for s, d, folder in folders():
        if ids and s["id"] not in ids: continue
        n = d["n"]; have = len([f for f in os.listdir(folder) if f.startswith("f_")]) if os.path.isdir(folder) else 0
        if "bake" in argv: folder = folder.replace("frames", "bake", 1)
        elif prev: folder = folder.replace("frames", "preview", 1)
        elif have >= n and "bake" not in argv: continue
        os.makedirs(folder, exist_ok=True); json.dump(d, open(os.path.join(folder, "shot.json"), "w"))
        it = {"file": os.path.join(folder, "shot.json"), "dir": folder}
        if prev: it["frames"] = sorted({max(1, min(n, int(n * u))) for u in (.04, .28, .52, .76, .98)})
        items.append(it)
    if not items: print("everything is rendered"); return 0
    q = dict(Q, **({"render_scale": 34, "samples": 8, "raytracing": False} if prev else {}))
    spec = {"width": 1920, "height": 1080, "fps": 30, "quality": q, "textures": tex, "textures_blue": blue, "shots": items, "bake_only": "bake" in argv}
    p = os.path.join(BUILD, "spec_%s.json" % ("preview" + "_".join(ids)[:20] if prev else "render")); json.dump(spec, open(p, "w"))
    cmd = [project.load_local()["blender"], "-b", os.path.join(ROOT, "assets", "fm_base.blend"), "--python-exit-code", "7", "--python", os.path.join(ROOT, "blender", "render_episode.py"), "--", "--spec", p]
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    with open(os.path.join(BUILD, "blender.log"), "a", encoding="utf-8") as lf:
        for line in pr.stdout:
            lf.write(line)
            if line.startswith("FM_SHOT") or "Error" in line or "Traceback" in line: print(line.strip(), flush=True)
    return pr.wait()


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
