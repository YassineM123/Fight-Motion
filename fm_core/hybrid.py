"""Fight Motion - hybrid path: exact motion from the 3D engine, final look from a cloud diffusion model.

    export_drive()   rendered scene frames (no graphics) -> driving video for Wan Animate 2 (kaggle/ notebook)
    adopt()          the generated clip -> project resolution and fps + branded overlays + quality checks

The two halves share one timeline: frame k of the generated clip is frame `first_frame + k` of the scene,
so the technique cards, the highlight and the progress bar stay in sync with the punches.
"""
import datetime
import glob
import os
import shutil
import time

from . import brand_assets as ba
from . import motion, project, video

# Vertical band (fractions of the frame height) that the graphics leave free for the athlete.
SAFE_TOP = {True: 0.285, False: 0.10}      # portrait: below the technique cards; landscape: below the title
SAFE_MARGIN = 0.03


def _scene(proj, scene_id):
    for s in proj["scenes"]:
        if scene_id in (None, s["id"]):
            return s
    raise SystemExit("scene %s not found (have: %s)" % (scene_id, ", ".join(s["id"] for s in proj["scenes"])))


def _frames_dir(sdir, n_expected):
    """The rendered frame folder of a scene: complete beats partial, then the larger frame size (a
    full-quality render wins over a draft), then the most recent render (after a look change the frames of
    the older quality settings stay on disk next to the new ones)."""
    best = None
    for d in sorted(glob.glob(os.path.join(sdir, "frames_*"))):
        if os.path.basename(d) == "frames_ai":
            continue
        n = project.count_frames(d)
        first = os.path.join(d, "f_0001.png")
        if n and os.path.exists(first):
            from PIL import Image
            with Image.open(first) as im:
                key = (n >= n_expected, im.size[0] * im.size[1], min(n, n_expected), os.path.getmtime(first))
            if best is None or key > best[0]:
                best = (key, d, n)
    if best is None:
        raise SystemExit("no rendered frames in %s - run  fm render  first" % sdir)
    return best[1], best[2]


def drive_crop(framing, width, height, zoom):
    """Crop rectangle (x, y, w, h) that enlarges the athlete by `zoom`, keeps the feet line where it is and
    never cuts the motion envelope. The zoom is reduced automatically when the envelope would not fit."""
    portrait = height > width
    lo_u, hi_u, lo_v, hi_v = framing["min_u"], framing["max_u"], framing["min_v"], framing["max_v"]
    while True:
        cw, ch = width / zoom, height / zoom
        x = (lo_u + hi_u) / 2.0 * (width - cw)            # zoom about the middle of the envelope ...
        y = hi_v * (height - ch)                          # ... and about the feet line
        m = SAFE_MARGIN
        left, right = (lo_u * width - x) / cw, (hi_u * width - x) / cw
        top = (lo_v * height - y) / ch
        if zoom <= 1.0 or (left >= m and right <= 1.0 - m and top >= SAFE_TOP[portrait]):
            break
        zoom = max(1.0, round(zoom - 0.01, 2))
    cw, ch = int(cw) // 2 * 2, int(ch) // 2 * 2
    x, y = min(max(0, int(round(x))), width - cw), min(max(0, int(round(y))), height - ch)
    return (x, y, cw, ch), zoom


def export_drive(name, scene_id=None, zoom=1.25, long_side=1280, out=None, log=print):
    from PIL import Image
    pdir = project.project_dir(name)
    proj = project.read_json(os.path.join(pdir, "project.json"))
    scene = _scene(proj, scene_id)
    if scene["engine"] != "blender":
        raise SystemExit("scene %s is not a 3D scene" % scene["id"])
    sdir = os.path.join(pdir, "scenes", scene["id"])
    n_want = int(round(scene["duration"] * proj["fps"]))
    frames_dir, n = _frames_dir(sdir, n_want)
    if n < n_want:
        log("  note: only %d of %d frames are rendered - the driving video covers those" % (n, n_want))
    report_path = os.path.join(sdir, "motion.json")
    report = project.read_json(report_path) if os.path.exists(report_path) else {}
    with Image.open(os.path.join(frames_dir, "f_0001.png")) as im:
        W, H = im.size
    crop, used = (0, 0, W, H), 1.0
    if zoom > 1.0 and report.get("framing"):
        crop, used = drive_crop(report["framing"], W, H, zoom)
    k = long_side / float(max(crop[2], crop[3]))
    ow, oh = int(round(crop[2] * k)) // 2 * 2, int(round(crop[3] * k)) // 2 * 2
    out = out or os.path.join(pdir, "output", "%s_drive_%s.mp4" % (proj["name"], scene["id"]))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    vf = "crop=%d:%d:%d:%d,scale=%d:%d:flags=lanczos+accurate_rnd" % (crop[2], crop[3], crop[0], crop[1], ow, oh)
    video.run([video.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(proj["fps"]), "-start_number", "1",
               "-i", os.path.join(frames_dir, "f_%04d.png"), "-frames:v", str(n), "-vf", vf, "-r", str(proj["fps"]),
               "-crf", "14", "-preset", "slow"] + video.X264 + ["-an", out])
    meta = {"project": proj["name"], "scene": scene["id"], "fps": proj["fps"], "frames": n, "zoom": used,
            "crop": list(crop), "source_size": [W, H], "size": [ow, oh], "frames_dir": frames_dir}
    project.write_json(os.path.splitext(out)[0] + ".json", meta)
    log("  driving video: %s  (%dx%d, %d frames, athlete enlarged x%.2f)" % (out, ow, oh, n, used))
    return out, meta


class _Shifted:
    """Overlay renderer that starts `first` frames into the scene."""

    def __init__(self, renderer, first):
        self.renderer, self.first = renderer, first

    def frame(self, i):
        return self.renderer.frame(i + self.first)


def adopt(name, clip, scene_id=None, start_frame=None, deflicker=False, sharpen=0.5, overlays=True, log=print):
    """Brings an externally generated clip (Kaggle notebook, any image-to-video service) into a project."""
    from . import overlays as ov, qc
    if not os.path.exists(clip):
        raise SystemExit("clip not found: %s" % clip)
    pdir = project.project_dir(name)
    proj = project.read_json(os.path.join(pdir, "project.json"))
    scene = _scene(proj, scene_id)
    sdir = os.path.join(pdir, "scenes", scene["id"])
    W, H, fps = proj["width"], proj["height"], proj["fps"]
    t_all = time.time()

    side = os.path.splitext(clip)[0] + ".json"
    meta = project.read_json(side) if os.path.exists(side) else {}
    first = int(start_frame if start_frame is not None else meta.get("first_frame", 0))
    src = video.probe(clip)
    log("Adopting %s  (%dx%d, %.3f fps, %d frames) into %s / %s from frame %d" % (
        os.path.basename(clip), src["width"], src["height"], src["fps"], src["frames"], proj["name"], scene["id"], first))

    work = os.path.join(sdir, "ai")
    os.makedirs(work, exist_ok=True)
    step = clip
    if deflicker:
        step = video.deflicker(step, os.path.join(work, "p1_deflicker.mp4"))
    if abs(src["fps"] - fps) > 0.01:
        log("  the clip is %.3f fps - interpolating to %d fps (the graphics follow the clock, not the frame count)" % (src["fps"], fps))
        step = video.interpolate(step, os.path.join(work, "p2_interp.mp4"), fps=fps)
        first = int(round(first * fps / src["fps"]))
    frames_dir = os.path.join(sdir, "frames_ai")
    if os.path.isdir(frames_dir):
        shutil.rmtree(frames_dir)
    os.makedirs(frames_dir)
    vf = "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd,crop=%d:%d" % (W, H, W, H)
    if sharpen > 0 and (src["width"] < W or src["height"] < H):
        vf += ",unsharp=5:5:%.2f:5:5:0.0" % sharpen
    video.run([video.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", step, "-vf", vf, "-start_number", "1",
               os.path.join(frames_dir, "f_%04d.png")])
    n_scene = int(round(scene["duration"] * fps))
    n = min(project.count_frames(frames_dir), max(1, n_scene - first))
    dur = n / float(fps)
    log("  %d frames at %dx%d (upscale x%.2f)" % (n, W, H, W / float(src["width"])))

    overlay = None
    if overlays:
        brand = ba.load_brand(proj.get("brand"))
        lib = motion.load_library()
        events, techs, repeat_start, order = [], [], None, None
        report_path = os.path.join(sdir, "motion.json")
        if os.path.exists(report_path):
            baked = project.read_json(report_path).get("timeline")
            if baked:
                events, repeat_start, order = baked["events"], baked.get("repeat_start"), baked.get("order")
        order = order or proj.get("techniques", [])
        techs = [(t, lib["techniques"][t].get("label", t.upper())) for t in order if t in lib["techniques"]]
        texts = {"exercise_number": scene.get("number", proj.get("number")),
                 "exercise_title": scene.get("title", proj.get("title")), "badge": scene.get("badge")}
        offset = 0.0
        for s in proj["scenes"]:
            if s["id"] == scene["id"]:
                break
            offset += s["duration"]
        total = sum(s["duration"] for s in proj["scenes"])
        renderer = ov.OverlayRenderer(brand, W, H, fps, scene["duration"], events, techs, texts,
                                      repeat_start=repeat_start, t_offset=offset, total_duration=total)
        overlay = _Shifted(renderer, first) if first else renderer

    enc = project.load_presets()[project.preset_name(proj.get("preset", "quality"))]["encode"]
    scene_clip = os.path.join(work, "scene_ai.mp4")
    log("  compositing overlays + encoding ...")
    video.compose(os.path.join(frames_dir, "f_%04d.png"), scene_clip, W, H, fps, n, overlay=overlay,
                  crf=enc["crf"], preset=enc["preset"])
    part = "" if (first == 0 and n >= n_scene) else "_f%04d-%04d" % (first, first + n - 1)
    out = os.path.join(pdir, "output", "%s_%s_ai%s.mp4" % (proj["name"], proj["format"].replace(":", "x"), part))
    video.concat([scene_clip], out, audio=proj.get("audio"), silent_audio=bool(proj.get("silent_audio", False)))
    rep = qc.run_qc(out, {"width": W, "height": H, "fps": fps, "duration": dur, "allowed_cuts": 0}, engine="comfy")
    log(qc.format_report(rep))
    log("  total time %s" % str(datetime.timedelta(seconds=int(time.time() - t_all))))
    return out, rep
