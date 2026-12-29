"""Regenerate the Fight Motion ComfyUI workflows.

  python comfy/build_workflows.py [--url http://127.0.0.1:8188] [--install DIR]

Reads the node definitions of the running ComfyUI (read-only GET /object_info),
stores the subset that the workflows use in comfy/node_defs.json, and writes

  comfy/workflows/*.json   importable on the canvas (drag & drop / Workflows > Open)
  comfy/api/*.json         API-format prompts (what fm.py queues)

Every workflow is validated against the installation: node types, input
names, option values, link types and model files.  --install also copies the
canvas workflows into ComfyUI's own workflow folder (existing files are kept).
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from fm_core import comfy  # noqa: E402

WORKFLOWS = [
    ("FM_01_text_to_video_wan22_5B", "t2v", {}),
    ("FM_02_image_to_video_wan22_5B", "i2v", {}),
    ("FM_03_video_to_video_wan22_5B", "v2v", {}),
    ("FM_04_scene_extension_wan22_5B", "extend", {}),
    ("FM_05_pose_control_wan22_fun_5B", "control", {}),
    ("FM_06_finish_upscale", "finish", {}),
    ("FM_07_multi_scene_assembly", "assemble", {}),
]

CHARACTER = ("A muscular white faceless 3D humanoid athlete, smooth blank featureless head with no face and no hair, matte white "
             "skin, wearing black and red Fight Motion MMA training equipment: black compression shirt with red accents, black "
             "shorts with red side stripes, black MMA gloves, black and red shin guards. Premium black MMA arena, black "
             "octagon cage, red neon light strips, glossy dark floor with soft reflections, realistic shadows. Full body in "
             "frame, static camera at hip height, professional 3D sports animation, clean studio render, sharp focus.")
ACTION = ("In an orthodox boxing stance he throws a fast jab and a straight cross, hips and shoulders rotating, rear heel "
          "lifting, hands returning to the guard. Smooth, anatomically correct, realistic boxing biomechanics.")
NEGATIVE_EN = ("face, eyes, mouth, hair, beard, text, subtitles, watermark, logo artifacts, extra limbs, extra fingers, fused "
               "fingers, deformed hands, morphing body, flickering, jitter, blurry, low quality, jpeg artifacts, static image, "
               "crowd, second person, camera shake")


def bundled_negative(install_dir):
    """The official Wan negative prompt, taken from the template that ships with this ComfyUI."""
    p = os.path.join(os.path.dirname(install_dir), "python_embeded", "Lib", "site-packages", "comfyui_workflow_templates_json",
                     "templates", "video_wan2_2_5B_ti2v.json")
    try:
        with open(p, "r", encoding="utf-8") as fh:
            w = json.load(fh)
        for n in w["nodes"]:
            if n["type"] == "CLIPTextEncode" and "Negative" in (n.get("title") or ""):
                return n["widgets_values"][0]
        cands = [n["widgets_values"][0] for n in w["nodes"] if n["type"] == "CLIPTextEncode"]
        cands = [c for c in cands if any(ord(ch) > 0x2E80 for ch in c)]
        return cands[0] if cands else None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=None)
    ap.add_argument("--install", default=None, help="ComfyUI folder: copy the workflows to user/default/workflows/FightMotion")
    ap.add_argument("--comfy-dir", default=None)
    a = ap.parse_args()
    from fm_core import project
    cfg = project.load_local()
    url = a.url or cfg["comfy_url"]
    try:
        full = comfy.load_defs(url)
        print("node definitions: live from %s (%d node types)" % (url, len(full)))
    except Exception as exc:
        full = comfy.load_defs()
        print("ComfyUI not reachable (%s) - using the stored snapshot" % exc)
    neg = bundled_negative(a.comfy_dir or cfg["comfy_dir"])
    prompts = {"character": CHARACTER, "action_example": ACTION,
               "negative": (neg + ", " if neg else "") + NEGATIVE_EN}
    os.makedirs(HERE, exist_ok=True)
    with open(comfy.PROMPTS_PATH, "w", encoding="utf-8") as fh:
        json.dump(prompts, fh, indent=2, ensure_ascii=False)

    used, failed = set(), 0
    for sub in ("workflows", "api"):
        os.makedirs(os.path.join(HERE, sub), exist_ok=True)
    for name, mode, params in WORKFLOWS:
        g = comfy.build(mode, params, defs=full)
        problems = g.validate()
        missing_models = [p for p in problems if "MODEL FILE NOT INSTALLED" in p]
        real = [p for p in problems if p not in missing_models]
        used.update(n.class_type for n in g.nodes)
        with open(os.path.join(HERE, "workflows", name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(g.to_ui(), fh, indent=1, ensure_ascii=False)
        with open(os.path.join(HERE, "api", name + "_api.json"), "w", encoding="utf-8") as fh:
            json.dump(g.to_api(), fh, indent=1, ensure_ascii=False)
        status = "OK" if not problems else ("NEEDS MODEL" if not real else "INVALID")
        failed += bool(real)
        print("  %-38s %-11s %2d nodes  %s" % (name, status, len(g.nodes), "; ".join(problems)))
    with open(comfy.DEFS_PATH, "w", encoding="utf-8") as fh:
        json.dump({k: full[k] for k in sorted(used)}, fh)
    print("node types used (all core): %s" % ", ".join(sorted(used)))
    if a.install:
        dest = os.path.join(a.install, "user", "default", "workflows", "FightMotion")
        os.makedirs(dest, exist_ok=True)
        for name, _, _ in WORKFLOWS:
            target = os.path.join(dest, name + ".json")
            if os.path.exists(target):
                print("  kept existing", target)
                continue
            shutil.copy2(os.path.join(HERE, "workflows", name + ".json"), target)
            print("  installed", target)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
