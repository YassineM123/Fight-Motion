"""Thumbnail 1280 x 720.  python thumb.py render   (needs the GPU free)    python thumb.py compose A|B|C"""
import json, os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import render, shots as S
B = render.BUILD; D = os.path.join(B, "thumb")


def candidates():
    r = S.Act("pro", 0, S.G); g = S.Act("pro", 0, S.G); b = S.Act("beginner", 0, S.B); j = S.Act("pro", 0, S.JAB)
    for a in (r, g, b, j): a.hold(2)
    sh = lambda id, actors, c: {"id": id, "t0": 0, "t1": 2 / 30, "actors": actors, "cams": [(0, c), (2, c)]}
    return [sh("A", [("red", j, .46, 0, 14)], S.cam(1.45, 1.30, 24, -6, 0, up=-.12)), sh("B", [("red", g, .42, 0, 20)], S.cam(1.05, 1.38, 45, -8, 0, up=-.12)),
            sh("C", [("red", g, .62, 0, 24), ("blue", b, .05, .75, 18)], S.cam(1.35, 1.30, 40, -4, 0, up=-.12))]


def main():
    os.makedirs(D, exist_ok=True)
    if sys.argv[1] == "render":
        items = []
        for s in candidates():
            d = os.path.join(D, s["id"]); os.makedirs(d, exist_ok=True); json.dump(S.sample(s), open(d + "/shot.json", "w")); f = d + "/f_0001.png"
            if os.path.exists(f): os.remove(f)
            items.append({"file": d + "/shot.json", "dir": d, "frames": [1]})
        spec = D + "/spec.json"; json.dump({"width": 1920, "height": 1080, "fps": 30, "quality": dict(render.Q, samples=64), "textures": B + "/textures", "textures_blue": B + "/textures_blue", "shots": items}, open(spec, "w"))
        r = subprocess.run([render.project.load_local()["blender"], "-b", os.path.join(render.ROOT, "assets", "fm_base.blend"), "--python-exit-code", "7", "--python", os.path.join(render.ROOT, "blender", "render_episode.py"), "--", "--spec", spec], capture_output=True, text=True, errors="replace")
        print("\n".join(l for l in r.stdout.splitlines() if "FM_SHOT" in l or "Error" in l)); return r.returncode
    import cv2, edit as E
    im = cv2.imread(os.path.join(D, sys.argv[2], "f_0001.png")).astype(np.float32); x = np.linspace(0, 1, 1920)[None, :, None]
    im = 255 * np.clip(im / 255 * 1.18, 0, 1) ** .84; im *= .30 + .70 * np.clip((x - .22) / .30, 0, 1); im = np.clip(im, 0, 255).astype(np.uint8)
    for k, (s, c) in enumerate((("DON'T", E.WHITE), ("PUNCH", E.WHITE), ("YET", (255, 40, 48)))): E.blit(im, E.txt(s, "heavy", 330, c), 40, 215 + 272 * k, 1, 1, "l")
    E.blit(im, E.label("4 BOXING BASICS FIRST", "num"), 50, 985, 1, 1.45, "l"); E.blit(im, E.logo(54), 1870, 70, 1, 1, "r")
    out = os.path.join(HERE, "output", "thumbnail", "FightMotion_EP01_thumbnail.png"); os.makedirs(os.path.dirname(out), exist_ok=True); cv2.imwrite(out, cv2.resize(im, (1280, 720), interpolation=cv2.INTER_AREA)); print(out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__": sys.exit(main())
