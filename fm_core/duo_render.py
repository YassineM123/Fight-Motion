"""Fight Motion - production pipeline of the two-athlete comparison video (fm duo)."""
import copy
import hashlib
import json
import os
import subprocess
import time

from . import brand_assets as ba, duo, project, qc, video
from .duo_overlay import DuoOverlay

ROOT = project.ROOT
NAME = "beginner_vs_pro"
SIZE = (1920, 1080)


def _signature(quality):
    """Frames are stored per look: a change of character, choreography, set or quality starts a new folder."""
    h = hashlib.sha1(json.dumps(quality, sort_keys=True).encode())
    for p in ("fm_core/duo.py", "fm_core/motion.py", "blender/render_duo.py", "blender/fm_rig.py", "motions/techniques.json"):
        with open(os.path.join(ROOT, p), "rb") as fh:
            h.update(fh.read())
    base = os.path.join(ROOT, "assets", "fm_base.blend")
    h.update(("%d:%d" % (os.path.getsize(base), int(os.path.getmtime(base)))).encode())
    return h.hexdigest()[:6]


def render(preset="quality", scale=None, log=print):
    pdir = os.path.join(ROOT, "projects", NAME)
    out_dir = os.path.join(pdir, "output")
    os.makedirs(out_dir, exist_ok=True)
    cfg = copy.deepcopy(project.load_presets()[project.preset_name(preset)])
    quality = cfg["blender"]
    if scale:
        quality["render_scale"] = int(scale)
    sig = _signature(quality)
    frames = os.path.join(pdir, "frames_" + sig)
    spec = {"width": SIZE[0], "height": SIZE[1], "fps": duo.FPS, "quality": quality, "frames_dir": frames,
            "report": os.path.join(pdir, "motion_%s.json" % sig)}
    spec_path = os.path.join(pdir, "spec_%s.json" % sig)
    project.write_json(spec_path, spec)
    n = int(duo.DURATION * duo.FPS)
    have = project.count_frames(frames)
    log("BEGINNER VS PRO  |  %dx%d @ %d fps  |  %d frames, %d already rendered  |  %s" % (*SIZE, duo.FPS, n, have, frames))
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
    return assemble(frames, spec["report"], out_dir, cfg["encode"], log)


def assemble(frames, report, out_dir, enc, log=print):
    brand = ba.load_brand()
    n = int(duo.DURATION * duo.FPS)
    grade = video.grade_filter(brand.get("grade"))
    clean, final = (os.path.join(out_dir, f) for f in ("beginner_vs_pro_clean.mp4", "beginner_vs_pro.mp4"))
    pattern = os.path.join(frames, "f_%04d.png")
    log("  encoding the clean version (no titles) ...")
    video.compose(pattern, clean, *SIZE, duo.FPS, n, crf=enc["crf"], preset=enc["preset"], grade=grade)
    log("  encoding the version with titles ...")
    video.compose(pattern, final, *SIZE, duo.FPS, n, overlay=DuoOverlay(brand, *SIZE, duo.FPS, duo.DURATION),
                  crf=enc["crf"], preset=enc["preset"], grade=grade)
    motion_reports = list(project.read_json(report)["fighters"].values()) if os.path.exists(report) else None
    rep = qc.run_qc(final, {"width": SIZE[0], "height": SIZE[1], "fps": duo.FPS, "duration": duo.DURATION, "allowed_cuts": 0},
                    motion_reports=motion_reports, engine="blender")
    log(qc.format_report(rep))
    log("Final video: %s\nWithout titles: %s" % (final, clean))
    return final, rep
