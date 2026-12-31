"""Fight Motion - production command line.

  fm doctor                                   inspect hardware / software / models
  fm build                                    (re)build character + arena + cards from config/brand.json
  fm new NAME --prompt "jab, cross, ..."      plan a project (scenes, seeds, camera)
  fm render NAME                              generate -> QC -> finish -> overlays -> final MP4
  fm make NAME --prompt "..."                 new + render in one step
  fm regen NAME s02 [--seed N]                regenerate one scene, reassemble
  fm rebrand NAME                             redo overlays / assembly only (no 3D re-render)
  fm batch FILE.json                          run many jobs
  fm track VIDEO --out track.json             motion capture from a reference video
  fm control NAME                             export pose-control video(s) for ComfyUI
  fm qc VIDEO --width .. --height ..          validate any MP4
  fm list                                     techniques, presets, projects

Run through fm.bat (uses the project's own Python environment).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from fm_core import motion, project  # noqa: E402


def log(msg=""):
    print(msg, flush=True)


# --------------------------------------------------------------------------- doctor
def cmd_doctor(a):
    import platform
    import urllib.request
    cfg = project.load_local()
    ok = True

    def line(name, good, detail):
        nonlocal ok
        ok = ok and (good is not False)
        log("  [%s] %-22s %s" % ("ok" if good else ("--" if good is None else "!!"), name, detail))

    log("Fight Motion - system check")
    log("  OS: %s %s | Python %s" % (platform.system(), platform.release(), platform.python_version()))
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version",
                              "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout.strip()
        vram = int(out.split(",")[1].strip().split()[0]) if out else 0
        line("GPU", bool(out), out + ("   -> diffusion video is impractical below 12 GB; 3D engine is used" if vram < 12000 else ""))
    except Exception as exc:
        line("GPU", False, "nvidia-smi not available (%s)" % exc)
    try:
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                       [(n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile",
                                                          "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual", "x")]
        ms = MS()
        ms.dwLength = ctypes.sizeof(ms)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        line("RAM", True, "%.1f GB total, %.1f GB free" % (ms.ullTotalPhys / 2 ** 30, ms.ullAvailPhys / 2 ** 30))
    except Exception:
        line("RAM", None, "unknown")
    line("CPU", True, "%s (%d threads)" % (platform.processor() or "unknown", os.cpu_count() or 0))
    free = shutil.disk_usage(ROOT).free / 2 ** 30
    line("Disk (project drive)", free > 5, "%.0f GB free" % free)
    bl = cfg["blender"]
    if os.path.exists(bl):
        v = subprocess.run([bl, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
        line("Blender", True, "%s  (%s)" % (v, bl))
    else:
        line("Blender", False, "missing: %s  -> run install.ps1" % bl)
    try:
        from fm_core import video
        v = subprocess.run([video.FFMPEG, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
        line("ffmpeg", True, v[:70])
    except Exception as exc:
        line("ffmpeg", False, str(exc))
    for mod in ("PIL", "numpy", "cv2", "av", "mediapipe"):
        try:
            m = __import__(mod)
            line("python: " + mod, True, getattr(m, "__version__", "installed"))
        except Exception as exc:
            line("python: " + mod, None if mod == "mediapipe" else False, "missing (%s)" % exc)
    base = os.path.join(ROOT, "assets", "fm_base.blend")
    line("character + arena", os.path.exists(base), base if os.path.exists(base) else "missing -> fm build")
    cards = os.path.join(ROOT, "assets", "cards")
    n_cards = len([f for f in os.listdir(cards)]) if os.path.isdir(cards) else 0
    line("illustration cards", n_cards > 0, "%d cards" % n_cards)
    try:
        with urllib.request.urlopen(cfg["comfy_url"].rstrip("/") + "/api/system_stats", timeout=4) as r:
            st = json.load(r)
        dev = st["devices"][0]
        line("ComfyUI (optional)", True, "v%s, %s, %.1f GB VRAM" % (st["system"].get("comfyui_version", "?"),
                                                                 dev["name"][:40], dev["vram_total"] / 2 ** 30))
    except Exception:
        line("ComfyUI (optional)", None, "not running at %s (only needed for the diffusion workflows)" % cfg["comfy_url"])
    mdir = os.path.join(cfg["comfy_dir"], "models")
    for sub, fn, need in (("diffusion_models", "wan2.2_ti2v_5B_fp16.safetensors", "T2V / I2V / V2V / extension"),
                          ("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "all Wan workflows"),
                          ("vae", "wan2.2_vae.safetensors", "all Wan 2.2 5B workflows"),
                          ("diffusion_models", "wan2.2_fun_control_5B_bf16.safetensors", "pose-control workflow (optional download)")):
        p = os.path.join(mdir, sub, fn)
        line("model: " + fn[:28], True if os.path.exists(p) else None,
             ("present" if os.path.exists(p) else "not installed") + "  - " + need)
    log("Result: %s" % ("ready" if ok else "problems found (see !! lines)"))
    return 0 if ok else 1


# --------------------------------------------------------------------------- build
def blender_run(script, args, quiet=True):
    cfg = project.load_local()
    base = os.path.join(ROOT, "assets", "fm_base.blend")
    cmd = [cfg["blender"], "-b"] + ([base] if script != "build_base.py" else []) + \
          ["--python", os.path.join(ROOT, "blender", script), "--"] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    for ln in proc.stdout.splitlines():
        if ln.startswith("FM_") or "Error" in ln or "Traceback" in ln:
            log("  " + ln)
    if proc.returncode != 0:
        log(proc.stdout[-3000:])
        raise SystemExit("Blender step failed: %s" % script)


def cmd_build(a):
    from fm_core import brand_assets as ba
    brand = ba.load_brand()
    log("Generating brand textures ...")
    ba.generate_all()
    resolved = os.path.join(ROOT, "assets", "_brand_resolved.json")
    project.write_json(resolved, brand)
    if not a.cards_only:
        log("Building character + arena (assets/fm_base.blend) ...")
        blender_run("build_base.py", ["--out", os.path.join(ROOT, "assets", "fm_base.blend"), "--brand", resolved,
                                      "--textures", os.path.join(ROOT, "assets", "textures")])
    log("Rendering illustration cards ...")
    blender_run("pose_sheet.py", ["--mode", "cards", "--out", os.path.join(ROOT, "assets", "cards"), "--size", "360"])
    log("Done.")


def cmd_sheet(a):
    """Four views of the 3D athlete, placed under the reference character sheet for a direct comparison."""
    from PIL import Image
    work = os.path.join(ROOT, "assets", "reference", "_views")
    log("Rendering front / back / left / right ...")
    blender_run("character_sheet.py", ["--out", work])
    views = [Image.open(os.path.join(work, "view_%s.png" % v)).convert("RGB") for v in ("front", "back", "left", "right")]
    rows = [views]
    ref = a.reference or os.path.join(ROOT, "assets", "reference", "character_sheet.png")
    if os.path.exists(ref):
        im = Image.open(ref).convert("RGB")
        k = im.width / 1254.0                 # the four body views of the 1254 px sheet
        rows.insert(0, [im.crop(tuple(int(round(c * k)) for c in box))
                        for box in ((0, 40, 306, 790), (306, 40, 636, 790), (636, 40, 940, 790), (940, 40, 1254, 790))])
    h = 900
    rows = [[p.resize((max(1, int(p.width * h / p.height)), h), Image.LANCZOS) for p in r] for r in rows]
    sheet = Image.new("RGB", (max(sum(p.width for p in r) for r in rows), h * len(rows)), (20, 20, 22))
    for i, r in enumerate(rows):
        x = 0
        for p in r:
            sheet.paste(p, (x, i * h))
            x += p.width
    out = a.out or os.path.join(ROOT, "assets", "reference", "character_3d_vs_sheet.jpg")
    sheet.save(out, quality=90)
    log("Character sheet: %s" % out)


# --------------------------------------------------------------------------- projects
def brand_overrides(a):
    b = {}
    ov = {}
    for key in (a.disable or "").split(","):
        if key.strip():
            ov[key.strip()] = {"enabled": False}
    if getattr(a, "main_title", None):
        ov["main_title"] = {"enabled": True, "text": a.main_title}
    if getattr(a, "outro", False):
        ov["outro"] = {"enabled": True}
    if ov:
        b["overlay"] = ov
    if getattr(a, "brand", None):
        b = motion.deep_merge(project.read_json(a.brand), b)
    return b


def cmd_new(a):
    track = None
    if a.motion_video:
        from fm_core import mocap
        name = project.slugify(a.name)
        track = os.path.join(project.PROJECTS, name, "motion", "track.json")
        log("Tracking motion in %s ..." % a.motion_video)
        info = mocap.video_to_track(a.motion_video, track, log=log)
        log("  %d frames tracked (%.0f%% with a confident pose)" % (info["frames"], info["coverage"] * 100))
    techs = [t.strip() for t in a.techniques.split(",")] if a.techniques else None
    preset = a.preset or ("motion_control" if track else "quality")
    pdir, proj = project.new_project(a.name, prompt=a.prompt or "", techniques=techs, duration=a.duration, fmt=a.format,
                                     preset=preset, title=a.title, number=a.number, seed=a.seed, stance=a.stance,
                                     track=track, engine=a.engine, brand=brand_overrides(a), image=a.image,
                                     video=a.video or a.motion_video, overwrite=a.overwrite, comfy_mode=a.mode)
    if a.engine == "blender" and a.image:
        if not os.path.exists(a.image):
            raise SystemExit("Reference image not found: %s" % a.image)
        from fm_core import palette
        pal = palette.from_image(a.image)
        proj["character"] = pal
        project.write_json(os.path.join(pdir, "project.json"), proj)
        log("Character colours taken from the reference image: %s" % (pal or "none found - brand defaults kept"))
    log("Project created: %s" % pdir)
    log("  techniques: %s" % (", ".join(proj["techniques"]) or "(from motion video)"))
    for s in proj["scenes"]:
        log("  %s  %-7s %5.1f s  seed %-6s %s" % (s["id"], s["engine"], s["duration"], s.get("seed"), s.get("note", "")))
    return proj


def cmd_render(a):
    only = a.scene.split(",") if getattr(a, "scene", None) else None
    out, rep = project.render_project(a.name, only=only, force=a.force, preset_override=a.preset,
                                      overlays=not a.no_overlays, log=log, draft=a.draft)
    log("\nFinal video: %s" % out)
    return 0 if rep["verdict"] == "PASS" else 2


def cmd_make(a):
    cmd_new(a)
    a.scene, a.force, a.no_overlays = None, False, False
    return cmd_render(a)


def cmd_regen(a):
    pdir = project.project_dir(a.name)
    path = os.path.join(pdir, "project.json")
    proj = project.read_json(path)
    hit = [s for s in proj["scenes"] if s["id"] == a.scene]
    if not hit:
        raise SystemExit("No scene %s in %s" % (a.scene, a.name))
    sc = hit[0]
    old = sc.get("seed")
    sc["seed"] = a.seed if a.seed is not None else int(old or 0) + 1000
    if a.speed and sc.get("motion", {}).get("builder") == "drill":
        sc["motion"]["combo_speed"] = a.speed
    if a.azimuth is not None:
        sc.setdefault("camera", {})["azimuth"] = a.azimuth
    project.write_json(path, proj)
    log("Scene %s: seed %s -> %s" % (a.scene, old, sc["seed"]))
    out, rep = project.render_project(a.name, only=[a.scene], force=True, preset_override=a.preset, log=log, draft=a.draft)
    log("\nFinal video: %s" % out)
    return 0 if rep["verdict"] == "PASS" else 2


def cmd_rebrand(a):
    pdir = project.project_dir(a.name)
    path = os.path.join(pdir, "project.json")
    proj = project.read_json(path)
    over = brand_overrides(a)
    if over:
        proj["brand"] = motion.deep_merge(proj.get("brand", {}), over)
    if a.title:
        proj["title"] = a.title
    if a.number:
        proj["number"] = a.number
    project.write_json(path, proj)
    for s in proj["scenes"]:
        sdir = os.path.join(pdir, "scenes", s["id"])
        for f in (os.listdir(sdir) if os.path.isdir(sdir) else []):
            if f.startswith("scene") and f.endswith(".mp4"):       # encoded clips only; rendered frames are kept
                os.remove(os.path.join(sdir, f))
    out, rep = project.render_project(a.name, preset_override=a.preset, log=log, overlays=not a.no_overlays, draft=a.draft)
    log("\nFinal video: %s" % out)
    return 0 if rep["verdict"] == "PASS" else 2


def cmd_batch(a):
    jobs = project.read_json(a.file)
    jobs = jobs["jobs"] if isinstance(jobs, dict) else jobs
    results = []
    for i, job in enumerate(jobs):
        log("\n=== batch job %d/%d: %s ===" % (i + 1, len(jobs), job["name"]))
        try:
            pdir = os.path.join(project.PROJECTS, project.slugify(job["name"]))
            if not os.path.exists(os.path.join(pdir, "project.json")) or job.get("overwrite"):
                kw = {k: job[k] for k in ("prompt", "techniques", "duration", "title", "number", "seed", "stance", "brand") if k in job}
                project.new_project(job["name"], fmt=job.get("format", "9:16"), preset=job.get("preset", a.preset or "quality"),
                                    overwrite=True, **kw)
            out, rep = project.render_project(job["name"], preset_override=a.preset, log=log, draft=a.draft)
            results.append((job["name"], rep["verdict"], out))
        except (Exception, SystemExit) as exc:     # keep going with the remaining jobs
            results.append((job["name"], "ERROR: %s" % exc, ""))
    log("\nBatch summary")
    for name, verdict, out in results:
        log("  %-28s %-8s %s" % (name, verdict, out))
    return 0 if all(v == "PASS" for _, v, _ in results) else 2


def cmd_track(a):
    from fm_core import mocap
    info = mocap.video_to_track(a.video, a.out, log=log, preview=a.preview, max_seconds=a.max_seconds)
    log("Track written: %s  (%d frames @ %.2f fps, %.0f%% confident)" % (a.out, info["frames"], info["fps"], info["coverage"] * 100))


def cmd_control(a):
    from fm_core import control
    pdir = project.project_dir(a.name)
    proj = project.read_json(os.path.join(pdir, "project.json"))
    if proj["height"] > proj["width"] and a.width > a.height:      # portrait project -> portrait control video
        a.width, a.height = a.height, a.width
    for s in proj["scenes"]:
        sdir = os.path.join(pdir, "scenes", s["id"])
        rep = os.path.join(sdir, "motion.json")
        if s["engine"] != "blender":
            continue
        if not os.path.exists(rep):
            log("  %s: not rendered yet - run fm render first" % s["id"])
            continue
        out = os.path.join(pdir, "output", "control_%s_%s.mp4" % (s["id"], a.kind))
        control.export(sdir, out, kind=a.kind, width=a.width, height=a.height, fps=a.fps, max_frames=a.frames)
        log("  %s -> %s" % (s["id"], out))


def cmd_duo(a):
    from fm_core import duo_render
    out, rep = duo_render.render(a.preset, a.scale, a.character, log=log)
    return 0 if rep["verdict"] == "PASS" else 2


def cmd_drive(a):
    from fm_core import hybrid
    out, meta = hybrid.export_drive(a.name, scene_id=a.scene, zoom=a.zoom, long_side=a.size, out=a.out, log=log)
    if a.kaggle:
        dest = os.path.join(ROOT, "kaggle", "inputs")
        os.makedirs(dest, exist_ok=True)
        for f in (out, os.path.splitext(out)[0] + ".json"):
            shutil.copyfile(f, os.path.join(dest, os.path.basename(f)))
        log("  copied to %s - upload that folder to Kaggle and set DRIVING_VIDEO = \"%s\"" % (dest, os.path.basename(out)))
    return 0


def cmd_adopt(a):
    from fm_core import hybrid
    out, rep = hybrid.adopt(a.name, a.clip, scene_id=a.scene, start_frame=a.start_frame, deflicker=a.deflicker,
                            sharpen=a.sharpen, overlays=not a.no_overlays, log=log)
    log("\nFinal video: %s" % out)
    return 0 if rep["verdict"] == "PASS" else 2


def cmd_qc(a):
    from fm_core import qc, video
    info = video.probe(a.video)
    exp = {"width": a.width or info["width"], "height": a.height or info["height"], "fps": a.fps,
           "duration": a.duration or round(info["frames"] / float(a.fps), 3), "allowed_cuts": a.cuts}
    rep = qc.run_qc(a.video, exp, engine=a.engine)
    log(qc.format_report(rep))
    if a.reference:
        log("")
        log(qc.format_comparison(qc.compare_to_reference(a.video, a.reference)))
    return 0 if rep["verdict"] == "PASS" else 2


def cmd_list(a):
    lib = motion.load_library()
    log("Techniques (motions/techniques.json):")
    for tid, t in lib["techniques"].items():
        log("  %-14s %-14s aliases: %s" % (tid, t.get("label", ""), ", ".join(t.get("aliases", []))))
    log("\nPresets (config/presets.json):")
    for k, p in project.load_presets().items():
        log("  %-15s %s" % (k, p["purpose"]))
    log("\nFormats: %s   Durations: any (standard: %s s)" % (", ".join(project.FORMATS), ", ".join(map(str, project.STANDARD_DURATIONS))))
    if os.path.isdir(project.PROJECTS):
        log("\nProjects:")
        for name in sorted(os.listdir(project.PROJECTS)):
            pj = os.path.join(project.PROJECTS, name, "project.json")
            if os.path.exists(pj):
                p = project.read_json(pj)
                log("  %-28s %s %4.0f s  %d scene(s)  %s" % (name, p["format"], p["duration"], len(p["scenes"]), p["title"]))


# --------------------------------------------------------------------------- argparse
def add_plan_args(p):
    p.add_argument("name")
    p.add_argument("--prompt", help='movement description, e.g. "jab, cross, lead hook, then a liver shot"')
    p.add_argument("--techniques", help="explicit comma list instead of a prompt (see: fm list)")
    p.add_argument("--duration", type=float, default=20, help="seconds: 5, 10, 20, 40, 60 (any value works)")
    p.add_argument("--format", default="9:16", choices=list(project.FORMATS))
    p.add_argument("--preset", help="fast | quality | motion_control | ultra")
    p.add_argument("--title", help="exercise title shown at the bottom")
    p.add_argument("--number", default="01", help="exercise number badge")
    p.add_argument("--seed", type=int)
    p.add_argument("--stance", choices=["orthodox", "southpaw"])
    p.add_argument("--motion-video", help="reference video: its motion is tracked and transferred to the character")
    p.add_argument("--engine", default="blender", choices=["blender", "comfy"],
                   help="blender = 3D engine (default); comfy = Wan 2.2 diffusion through ComfyUI")
    p.add_argument("--image", help="reference image (ComfyUI image-to-video)")
    p.add_argument("--video", help="source video (ComfyUI video-to-video / scene extension)")
    p.add_argument("--mode", choices=["t2v", "i2v", "v2v", "extend"], help="ComfyUI mode (default: by inputs)")
    p.add_argument("--brand", help="JSON file with brand overrides for this project")
    p.add_argument("--disable", help="comma list of overlay elements to switch off, e.g. illustrations,progress")
    p.add_argument("--main-title", help="text of the top banner")
    p.add_argument("--outro", action="store_true", help="end on the logo card (last 1.8 s)")
    p.add_argument("--overwrite", action="store_true")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fm", description="Fight Motion production pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(fn=cmd_doctor)
    p = sub.add_parser("build"); p.add_argument("--cards-only", action="store_true"); p.set_defaults(fn=cmd_build)
    p = sub.add_parser("new"); add_plan_args(p); p.set_defaults(fn=cmd_new)
    p = sub.add_parser("make"); add_plan_args(p); p.add_argument("--draft", type=int); p.set_defaults(fn=cmd_make)
    p = sub.add_parser("render"); p.add_argument("name"); p.add_argument("--scene"); p.add_argument("--force", action="store_true")
    p.add_argument("--preset"); p.add_argument("--no-overlays", action="store_true")
    p.add_argument("--draft", type=int, help="quick look: render scale in percent with minimum samples")
    p.set_defaults(fn=cmd_render)
    p = sub.add_parser("regen"); p.add_argument("name"); p.add_argument("scene"); p.add_argument("--seed", type=int)
    p.add_argument("--speed", type=float); p.add_argument("--azimuth", type=float); p.add_argument("--preset")
    p.add_argument("--draft", type=int); p.set_defaults(fn=cmd_regen)
    p = sub.add_parser("rebrand"); p.add_argument("name"); p.add_argument("--title"); p.add_argument("--number")
    p.add_argument("--brand"); p.add_argument("--disable"); p.add_argument("--main-title"); p.add_argument("--preset")
    p.add_argument("--outro", action="store_true", help="end on the logo card")
    p.add_argument("--draft", type=int, help="rebrand the draft version rendered with the same --draft value")
    p.add_argument("--no-overlays", action="store_true"); p.set_defaults(fn=cmd_rebrand)
    p = sub.add_parser("batch"); p.add_argument("file"); p.add_argument("--preset"); p.add_argument("--draft", type=int)
    p.set_defaults(fn=cmd_batch)
    p = sub.add_parser("track"); p.add_argument("video"); p.add_argument("--out", required=True)
    p.add_argument("--preview", help="write a side-by-side tracking preview MP4"); p.add_argument("--max-seconds", type=float)
    p.set_defaults(fn=cmd_track)
    p = sub.add_parser("control"); p.add_argument("name"); p.add_argument("--kind", default="pose", choices=["pose", "canny"])
    p.add_argument("--width", type=int, default=640); p.add_argument("--height", type=int, default=352)
    p.add_argument("--fps", type=int, default=24); p.add_argument("--frames", type=int, default=41)
    p.set_defaults(fn=cmd_control)
    p = sub.add_parser("qc"); p.add_argument("video"); p.add_argument("--width", type=int); p.add_argument("--height", type=int)
    p.add_argument("--fps", type=int, default=30); p.add_argument("--duration", type=float); p.add_argument("--cuts", type=int, default=0)
    p.add_argument("--engine", default="any")
    p.add_argument("--reference", help="reference clip: adds a side-by-side frame sheet and a look comparison (picture only)")
    p.set_defaults(fn=cmd_qc)
    p = sub.add_parser("duo", help="BEGINNER VS PRO: 40 s comparison video with two athletes (continues an interrupted render)")
    p.add_argument("--preset", default="quality"); p.add_argument("--scale", type=int, help="render size in percent, for tests")
    p.add_argument("--character", default="athlete", choices=["athlete", "classic"],
                   help="athlete = reference-matched character, 60 fps (projects/beginner_vs_pro_v2); classic = first version, 30 fps")
    p.set_defaults(fn=cmd_duo)
    p = sub.add_parser("drive", help="driving video (3D motion, no graphics) for the Kaggle / Wan Animate 2 notebook")
    p.add_argument("name"); p.add_argument("--scene"); p.add_argument("--out")
    p.add_argument("--zoom", type=float, default=1.25, help="enlarge the athlete (1.0 = the frame as rendered)")
    p.add_argument("--size", type=int, default=1280, help="long side of the driving video in pixels")
    p.add_argument("--kaggle", action="store_true", help="also copy the result to kaggle/inputs")
    p.set_defaults(fn=cmd_drive)
    p = sub.add_parser("adopt", help="bring a generated clip back: upscale, overlays in sync, quality checks")
    p.add_argument("name"); p.add_argument("--clip", required=True); p.add_argument("--scene")
    p.add_argument("--start-frame", type=int, help="scene frame the clip starts at (default: read from the clip's .json)")
    p.add_argument("--deflicker", action="store_true"); p.add_argument("--sharpen", type=float, default=0.5)
    p.add_argument("--no-overlays", action="store_true"); p.set_defaults(fn=cmd_adopt)
    p = sub.add_parser("sheet", help="four views of the 3D athlete under the reference character sheet")
    p.add_argument("--reference", help="reference sheet (default: assets/reference/character_sheet.png)")
    p.add_argument("--out"); p.set_defaults(fn=cmd_sheet)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    a = ap.parse_args(argv)
    rc = a.fn(a)
    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    sys.exit(main())
