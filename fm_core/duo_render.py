"""Fight Motion - production pipeline of the two-athlete comparison video (fm duo)."""
import copy
import hashlib
import json
import os
import subprocess
import time

from PIL import Image

from . import brand_assets as ba, duo, project, qc, video
from .duo_overlay import DuoOverlay

ROOT = project.ROOT
SIZE = (1920, 1080)
ATHLETE = os.path.join(ROOT, "assets", "character")
# athlete = the reference-matched character at 60 fps; classic = the first version of the video (old character, 30 fps)
VARIANTS = {
    "athlete": {"name": "beginner_vs_pro_v2", "fps": 60, "grade": False,      # the brand grade crushes the black kit and the cage
                "quality": {"samples": 16, "motion_blur": False, "blur_speed": 1.2, "shutter": 0.5, "trace_max_roughness": 0.3,
                            "fill_shadows": False, "duo_lights": {"key": 0.75, "fill": 0.8}}},
    "classic": {"name": "beginner_vs_pro", "fps": duo.FPS, "quality": {}},
}


def _signature(quality, character="athlete", fps=60):
    """Frames are stored per look: a change of character, choreography, set or quality starts a new folder."""
    h = hashlib.sha1(json.dumps([quality, character, fps], sort_keys=True).encode())
    for p in ("fm_core/duo.py", "fm_core/motion.py", "blender/render_duo.py", "blender/fm_rig.py", "blender/athlete_rig.py", "motions/techniques.json"):
        with open(os.path.join(ROOT, p), "rb") as fh:
            h.update(fh.read())
    for base in [os.path.join(ROOT, "assets", "fm_base.blend")] + ([os.path.join(ATHLETE, "FM_Athlete.blend")] if character == "athlete" else []):
        h.update(("%d:%d" % (os.path.getsize(base), int(os.path.getmtime(base)))).encode())
    return h.hexdigest()[:6]


def video_textures(out):
    """2K colour and normal maps, 1K for the rest: the athletes are ~650 px tall and the 4K set does not fit in 4 GB twice over."""
    src = os.path.join(ATHLETE, "textures")
    os.makedirs(out, exist_ok=True)
    for f in sorted(x for x in os.listdir(src) if x.endswith(".png")):
        a, b = os.path.join(src, f), os.path.join(out, f)
        if not os.path.exists(b) or os.path.getmtime(b) < os.path.getmtime(a):
            n, normal = (2048 if "BaseColor" in f or "Normal" in f else 1024), "Normal" in f
            Image.open(a).convert("RGB").resize((n, n), Image.BOX if normal else Image.LANCZOS).save(b)
    return out


def render(preset="quality", scale=None, character="athlete", log=print):
    var = VARIANTS[character]
    name, fps = var["name"], var["fps"]
    pdir = os.path.join(ROOT, "projects", name)
    out_dir = os.path.join(pdir, "output")
    os.makedirs(out_dir, exist_ok=True)
    cfg = copy.deepcopy(project.load_presets()[project.preset_name(preset)])
    quality = dict(cfg["blender"], **var["quality"])
    if scale:
        quality["render_scale"] = int(scale)
    sig = _signature(quality, character, fps)
    frames = os.path.join(pdir, "frames_" + sig)
    spec = {"width": SIZE[0], "height": SIZE[1], "fps": fps, "quality": quality, "frames_dir": frames,
            "character": character, "report": os.path.join(pdir, "motion_%s.json" % sig)}
    if character == "athlete":
        spec["textures"] = video_textures(os.path.join(pdir, "textures"))
    spec_path = os.path.join(pdir, "spec_%s.json" % sig)
    project.write_json(spec_path, spec)
    n = int(duo.DURATION * fps)
    have = project.count_frames(frames)
    log("BEGINNER VS PRO  |  %dx%d @ %d fps  |  %d frames, %d already rendered  |  %s" % (*SIZE, fps, n, have, frames))
    if have < n or not os.path.exists(spec["report"]):
        cmd = [project.load_local()["blender"], "-b", os.path.join(ROOT, "assets", "fm_base.blend"), "--python",
               os.path.join(ROOT, "blender", "render_duo.py"), "--", "--spec", spec_path]
        t0 = last = time.time()
        done = 0
        with open(os.path.join(pdir, "blender_%s.log" % sig), "a", encoding="utf-8", errors="replace") as lf:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            for line in proc.stdout:
                lf.write(line)
                if line.startswith("Saved:"):
                    done += 1
                    if time.time() - last > 60 or have + done >= n:
                        last = time.time()
                        rate = (last - t0) / done
                        log("  frame %d/%d  %.1f s/frame  about %.1f h left" % (have + done, n, rate, rate * (n - have - done) / 3600))
                elif line.startswith("FM_") or "Error" in line:
                    log("  " + line.strip())
            proc.wait()
        if project.count_frames(frames) < n:
            raise RuntimeError("Render incomplete: %d of %d frames. Run the command again to continue." % (project.count_frames(frames), n))
    return assemble(frames, spec["report"], out_dir, cfg["encode"], name, fps, log, var.get("grade", True))


def assemble(frames, report, out_dir, enc, name, fps, log=print, use_grade=True):
    brand = ba.load_brand()
    n = int(duo.DURATION * fps)
    grade = video.grade_filter(brand.get("grade")) if use_grade else None
    clean, final = (os.path.join(out_dir, f) for f in (name + "_clean.mp4", name + ".mp4"))
    pattern = os.path.join(frames, "f_%04d.png")
    log("  encoding the clean version (no titles) ...")
    video.compose(pattern, clean, *SIZE, fps, n, crf=enc["crf"], preset=enc["preset"], grade=grade)
    log("  encoding the version with titles ...")
    video.compose(pattern, final, *SIZE, fps, n, overlay=DuoOverlay(brand, *SIZE, fps, duo.DURATION),
                  crf=enc["crf"], preset=enc["preset"], grade=grade)
    motion_reports = list(project.read_json(report)["fighters"].values()) if os.path.exists(report) else None
    rep = qc.run_qc(final, {"width": SIZE[0], "height": SIZE[1], "fps": fps, "duration": duo.DURATION, "allowed_cuts": 0},
                    motion_reports=motion_reports, engine="blender")
    log(qc.format_report(rep))
    log("Final video: %s\nWithout titles: %s" % (final, clean))
    return final, rep
