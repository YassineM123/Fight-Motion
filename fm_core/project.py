"""Fight Motion - project planning and the render pipeline.

  prompt / technique list / motion video
      -> project.json (scenes, seeds, camera, branding)          plan
      -> per scene: 3D render (Blender) or diffusion clip (ComfyUI)   generate
      -> motion + image quality control                           qc
      -> upscale / interpolate where the source needs it          finish
      -> branding overlays (drawn separately, never diffused)     brand
      -> scene assembly -> final MP4 (H.264, exact fps)           assemble
"""
import copy
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

from . import brand_assets as ba
from . import motion

ROOT = ba.ROOT
PROJECTS = os.path.join(ROOT, "projects")
FORMATS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
STANDARD_DURATIONS = (5, 10, 20, 40, 60)
PRESET_ALIASES = {"fast": "fast", "quality": "quality", "motion": "motion_control", "motion_control": "motion_control",
                  "motion-control": "motion_control", "ultra": "ultra", "ultra_quality": "ultra", "ultra-quality": "ultra"}

# camera / tempo variations used when a long video is split into scenes
VARIATIONS = [
    {"name": "profile slow motion", "camera": {"azimuth": -30.0, "orbit": 8.0}, "combo_speed": 0.55, "badge": "SLOW MOTION"},
    {"name": "front push-in", "camera": {"azimuth": 24.0, "push": 0.10}, "combo_speed": 1.0, "badge": "FULL SPEED"},
    {"name": "orbit", "camera": {"azimuth": 0.0, "orbit": 46.0}, "combo_speed": 0.8, "badge": "REPEAT"},
    {"name": "low hero angle", "camera": {"azimuth": 10.0, "height": 0.62, "push": 0.06}, "combo_speed": 1.0, "badge": "FULL SPEED"},
]


def read_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def load_local():
    cfg = {"blender": os.path.join(os.path.dirname(ROOT), "tools", "blender", "blender.exe"),
           "frames_per_blender_run": 0,
           "comfy_url": "http://127.0.0.1:8188",
           "comfy_dir": os.path.join(os.path.dirname(ROOT), "ComfyUI_windows_portable", "ComfyUI")}
    path = os.path.join(ROOT, "config", "local.json")
    if os.path.exists(path):
        cfg.update({k: v for k, v in read_json(path).items() if not k.startswith("_")})
    return cfg


def load_presets():
    return {k: v for k, v in read_json(os.path.join(ROOT, "config", "presets.json")).items() if not k.startswith("_")}


def preset_name(name):
    key = PRESET_ALIASES.get(str(name).lower().replace(" ", "_"))
    if not key:
        raise SystemExit("Unknown preset '%s'. Use: fast, quality, motion_control, ultra" % name)
    return key


def slugify(text):
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return s[:48] or "project"


def project_dir(name):
    return name if os.path.isabs(name) and os.path.isdir(name) else os.path.join(PROJECTS, slugify(name))


def auto_title(lib, techniques):
    defence = {"slip_left", "slip_right", "duck"}
    kicks = {"teep", "knee"}
    if len(techniques) == 1:
        return lib["techniques"][techniques[0]].get("label", techniques[0].upper())
    if any(t in defence for t in techniques):
        return "%d-MOVE COMBO DRILL" % len(techniques)
    if any(t in kicks for t in techniques):
        return "%d-STRIKE COMBO DRILL" % len(techniques)
    return "%d-PUNCH COMBO DRILL" % len(techniques)


# --------------------------------------------------------------------------- planning
def plan_scenes(lib, techniques, duration, seed, stance="orthodox", track=None, max_scene=20.0):
    """Split the requested duration into scenes. The first scene teaches the
    techniques one by one (when there is room) and then repeats the combo;
    further scenes repeat it from other angles / tempos."""
    scenes = []
    remaining = float(duration)
    i = 0
    breakdown_time = sum(motion._estimate(lib, [t], 0.55) + 0.8 for t in techniques) + 0.8
    while remaining > 0.01:
        if i == 0:
            d = min(remaining, max_scene)
            if 0 < remaining - d < 5.0:      # never leave a scene shorter than 5 s
                d = remaining if remaining <= max_scene + 5 else remaining - 5.0
        else:
            d = min(remaining, 10.0)
            if 0 < remaining - d < 5.0:
                d = remaining
        sc = {"id": "s%02d" % (i + 1), "engine": "blender", "duration": round(d, 3), "seed": int(seed) + i}
        if track:
            sc["motion"] = {"builder": "track", "file": track, "stance": stance}
            sc["camera"] = copy.deepcopy(VARIATIONS[(i - 1) % len(VARIATIONS)]["camera"]) if i else {}
        elif i == 0:
            sc["motion"] = {"builder": "drill", "techniques": list(techniques), "stance": stance,
                            "breakdown": breakdown_time <= d * 0.6}
            sc["camera"] = {"orbit": 8.0, "push": 0.05}      # slow drift: parallax instead of a locked-off frame
        else:
            var = VARIATIONS[(i - 1) % len(VARIATIONS)]
            sc["motion"] = {"builder": "drill", "techniques": list(techniques), "stance": stance, "breakdown": False,
                            "combo_speed": var["combo_speed"], "intro": 0.4}
            sc["camera"] = copy.deepcopy(var["camera"])
            sc["badge"] = var["badge"]
            sc["note"] = var["name"]
        scenes.append(sc)
        remaining -= d
        i += 1
    return scenes


def new_project(name, prompt="", techniques=None, duration=20, fmt="9:16", preset="quality", title=None, number="01",
                seed=None, stance=None, track=None, engine="blender", brand=None, image=None, video=None, fps=30,
                overwrite=False, comfy_mode=None):
    lib = motion.load_library()
    techs = list(techniques or motion.parse_prompt(prompt, lib))
    low = (prompt or "").lower()
    if stance is None:
        stance = "southpaw" if "southpaw" in low else "orthodox"
    if engine == "blender" and not techs and not track:
        raise SystemExit("No technique recognised in the prompt. Known techniques: %s\n(or pass --techniques / --motion-video)"
                         % ", ".join(sorted(lib["techniques"])))
    if fmt not in FORMATS:
        raise SystemExit("Unknown format %s (use %s)" % (fmt, ", ".join(FORMATS)))
    pdir = os.path.join(PROJECTS, slugify(name))
    if os.path.exists(os.path.join(pdir, "project.json")) and not overwrite:
        raise SystemExit("Project already exists: %s (use --overwrite or another name)" % pdir)
    if seed is None:
        seed = int(hashlib.sha1((name + "|" + prompt).encode("utf-8")).hexdigest()[:6], 16) % 100000
    w, h = FORMATS[fmt]
    proj = {
        "name": slugify(name), "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "prompt": prompt, "format": fmt, "width": w, "height": h, "fps": int(fps), "duration": float(duration),
        "preset": preset_name(preset), "seed": int(seed), "stance": stance,
        "title": title or (auto_title(lib, techs) if techs else "TECHNIQUE DRILL"), "number": number,
        "techniques": techs, "reference_image": image, "reference_video": video, "audio": None, "brand": brand or {},
    }
    if engine == "blender":
        proj["scenes"] = plan_scenes(lib, techs, duration, seed, stance, track)
    else:
        mode = comfy_mode or ("v2v" if video else "i2v" if image else "t2v")
        proj["scenes"] = [{"id": "s01", "engine": "comfy", "duration": float(duration), "seed": int(seed),
                           "comfy": {"mode": mode, "prompt": prompt, "image": image, "video": video}}]
    write_json(os.path.join(pdir, "project.json"), proj)
    for sub in ("scenes", "output", "logs"):
        os.makedirs(os.path.join(pdir, sub), exist_ok=True)
    return pdir, proj


# --------------------------------------------------------------------------- scene generation
def scene_spec(proj, scene, sdir, quality):
    spec = {"scene_id": scene["id"], "width": proj["width"], "height": proj["height"], "fps": proj["fps"],
            "duration": scene["duration"], "seed": scene.get("seed", proj["seed"]),
            "facing": scene.get("facing", 70.0), "motion": scene["motion"], "camera": scene.get("camera", {}),
            "quality": quality, "character": scene.get("character", proj.get("character", {})),
            "frames_dir": os.path.join(sdir, "frames"), "report": os.path.join(sdir, "motion.json")}
    override = os.path.join(ROOT, "assets", "character_override.blend")
    if os.path.exists(override):
        spec["character_asset"] = override
    return spec


def spec_hash(spec):
    s = copy.deepcopy(spec)
    for k in ("frames_dir", "report", "force", "frames", "frame_range", "bake_only", "save_blend"):
        s.pop(k, None)
    extra = "planner:%s;" % motion.PLANNER_VERSION     # a new planner changes the timing of the same spec
    m = s.get("motion", {})
    for path in (m.get("file"), m.get("library") or motion.DEFAULT_LIBRARY,
                 os.path.join(ROOT, "assets", "fm_base.blend"), s.get("character_asset")):
        if path and os.path.exists(path):
            extra += "%s:%d:%d;" % (os.path.basename(path), os.path.getsize(path), int(os.path.getmtime(path)))
    return hashlib.sha1((json.dumps(s, sort_keys=True) + extra).encode("utf-8")).hexdigest()[:16]


def count_frames(frames_dir):
    if not os.path.isdir(frames_dir):
        return 0
    return len([f for f in os.listdir(frames_dir) if f.startswith("f_") and f.endswith(".png")])


def run_blender(spec_path, log_path, n_expected, log=print, done_before=0, total=None):
    cfg = load_local()
    if not os.path.exists(cfg["blender"]):
        raise SystemExit("Blender not found at %s - run install.ps1 or set config/local.json" % cfg["blender"])
    base = os.path.join(ROOT, "assets", "fm_base.blend")
    if not os.path.exists(base):
        raise SystemExit("Character/arena asset missing - run:  fm.py build")
    cmd = [cfg["blender"], "-b", base, "--python", os.path.join(ROOT, "blender", "render_scene.py"), "--", "--spec", spec_path]
    t0 = time.time()
    done, last, info = 0, 0.0, {}
    with open(log_path, "a", encoding="utf-8", errors="replace") as lf:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for line in proc.stdout:
            lf.write(line)
            if line.startswith("Saved:"):
                done += 1
                now = time.time()
                if now - last > 20 or done == n_expected:
                    rate = (now - t0) / max(done, 1)
                    tot = total or n_expected
                    log("      frame %d/%d  %.2f s/frame  ETA %s" % (done_before + done, tot, rate,
                        str(datetime.timedelta(seconds=int(rate * (tot - done_before - done))))))
                    last = now
            elif line.startswith("FM_"):
                log("      " + line.strip())
                if line.startswith("FM_RENDERED"):
                    info["rendered"] = line.strip()
            elif "Error" in line or "Traceback" in line:
                log("      ! " + line.strip())
        proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("Blender failed (exit %d) - see %s" % (proc.returncode, log_path))
    info["seconds"] = time.time() - t0
    return info


def scene_variant(scene, preset):
    """Short key of the render settings of a scene. Frames and clips are stored per variant, so a draft
    or a different preset never destroys the frames of a finished full-quality render."""
    if scene["engine"] != "blender":
        return "comfy"
    quality = dict(preset["blender"])
    quality.update(scene.get("quality", {}))
    override = os.path.join(ROOT, "assets", "character_override.blend")
    if os.path.exists(override):
        quality["character_asset"] = [os.path.getsize(override), int(os.path.getmtime(override))]
    return hashlib.sha1(json.dumps(quality, sort_keys=True).encode("utf-8")).hexdigest()[:6]


def generate_blender_scene(proj, scene, sdir, preset, force=False, log=print):
    quality = dict(preset["blender"])
    quality.update(scene.get("quality", {}))
    spec = scene_spec(proj, scene, sdir, quality)
    variant = scene_variant(scene, preset)
    frames_dir = spec["frames_dir"] = os.path.join(sdir, "frames_" + variant)
    n = int(round(scene["duration"] * proj["fps"]))
    h = spec_hash(spec)
    state_path = os.path.join(sdir, "state_%s.json" % variant)
    legacy_dir, legacy_state = os.path.join(sdir, "frames"), os.path.join(sdir, "state.json")
    if (os.path.isdir(legacy_dir) and not os.path.isdir(frames_dir) and os.path.exists(legacy_state)
            and read_json(legacy_state).get("hash") == h):
        os.rename(legacy_dir, frames_dir)              # frames written by an older layout of this folder
        os.replace(legacy_state, state_path)
    state = read_json(state_path) if os.path.exists(state_path) else {}
    if force or state.get("hash") != h:
        if os.path.isdir(frames_dir):
            shutil.rmtree(frames_dir)
        state = {"hash": h}
    have = count_frames(frames_dir)
    write_json(os.path.join(sdir, "spec.json"), spec)
    write_json(state_path, state)
    if have >= n and os.path.exists(spec["report"]):
        log("    frames up to date (%d) - skipping 3D render" % have)
    else:
        log("    rendering %d frames (%d already done) ..." % (n, have))
        # Optional (config/local.json "frames_per_blender_run"): restart Blender every N frames, so a crash or
        # a driver reset in a very long scene costs at most N frames. 0 = one Blender run per scene.
        chunk = int(load_local().get("frames_per_blender_run", 0) or 0)
        log_path = os.path.join(sdir, "blender.log")
        if os.path.exists(log_path):
            os.remove(log_path)
        seconds, runs, info = 0.0, 0, {}
        while runs <= n // max(chunk, 1) + 3:
            missing = [f for f in range(1, n + 1) if not os.path.exists(os.path.join(frames_dir, "f_%04d.png" % f))]
            if not missing and os.path.exists(spec["report"]):
                break
            run_spec = dict(spec)
            todo = len(missing)
            if chunk > 0 and missing:
                last = min(n, missing[0] + chunk - 1)          # existing frames inside the range are skipped
                run_spec["frame_range"] = [missing[0], last]
                todo = len([f for f in missing if f <= last])
                if runs:
                    log("      restarting Blender (%d frames left)" % len(missing))
            write_json(os.path.join(sdir, "spec.json"), run_spec)
            info = run_blender(os.path.join(sdir, "spec.json"), log_path, todo, log, done_before=n - len(missing), total=n)
            seconds += info["seconds"]
            runs += 1
            if chunk <= 0:
                break
        state.update({"render_seconds": round(state.get("render_seconds", 0.0) + seconds, 1), "rendered": info.get("rendered")})
        write_json(state_path, state)
        if count_frames(frames_dir) < n:
            raise RuntimeError("Render incomplete: %d of %d frames - see %s" % (count_frames(frames_dir), n,
                                                                                os.path.join(sdir, "blender.log")))
    return {"frames_dir": frames_dir, "n_frames": n, "motion_report": read_json(spec["report"]), "spec": spec}


def generate_comfy_scene(proj, scene, sdir, preset, force=False, log=print):
    """Diffusion clip via the user's ComfyUI (Wan 2.2 TI2V 5B), then the finish
    chain: deflicker -> frame interpolation to the delivery fps -> upscale."""
    from . import comfy, video
    c = dict(preset["comfy"])
    c.update({k: v for k, v in scene["comfy"].items() if v is not None})
    portrait = proj["height"] > proj["width"]
    if portrait and c["width"] > c["height"]:
        c["width"], c["height"] = c["height"], c["width"]
    c["seed"] = scene.get("seed", proj["seed"])
    c["width"], c["height"] = max(64, int(round(c["width"] / 32.0)) * 32), max(64, int(round(c["height"] / 32.0)) * 32)
    c["frames"] = max(5, ((int(c["frames"]) - 1) // 4) * 4 + 1)          # Wan: 4n+1 frames, sizes in steps of 32
    if not c.get("raw_prompt"):
        fixed = comfy.load_prompts()
        action = (c.get("prompt") or "").strip() or fixed["action_example"]
        c["prompt"] = action if c["mode"] == "i2v" else fixed["character"] + " " + action   # same athlete in every clip
        c["negative"] = c.get("negative") or fixed["negative"]
    raw = os.path.join(sdir, "raw.mp4")
    h = hashlib.sha1(json.dumps(c, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    state_path = os.path.join(sdir, "state.json")
    state = read_json(state_path) if os.path.exists(state_path) else {}
    if force or state.get("hash") != h or not os.path.exists(raw):
        log("    ComfyUI %s  %dx%d  %d frames  %d steps (this is slow on 4 GB VRAM)" % (
            c["mode"], c["width"], c["height"], c["frames"], c["steps"]))
        t0 = time.time()
        comfy.generate(c, raw, log=log)
        state = {"hash": h, "render_seconds": round(time.time() - t0, 1)}
        write_json(state_path, state)
    fin = os.path.join(sdir, "finished.mp4")
    step = raw
    if c.get("deflicker", True):
        step = video.deflicker(step, os.path.join(sdir, "p1_deflicker.mp4"))
    src = video.probe(step)
    if abs(src["fps"] - proj["fps"]) > 0.01:
        log("    interpolating %.3f -> %d fps" % (src["fps"], proj["fps"]))
        step = video.interpolate(step, os.path.join(sdir, "p2_interp.mp4"), fps=proj["fps"])
    if (src["width"], src["height"]) != (proj["width"], proj["height"]):
        log("    upscaling %dx%d -> %dx%d" % (src["width"], src["height"], proj["width"], proj["height"]))
        step = video.upscale(step, fin, proj["width"], proj["height"])
    frames_dir = os.path.join(sdir, "frames")
    if os.path.isdir(frames_dir):
        shutil.rmtree(frames_dir)
    n = video.extract_frames(step, frames_dir)
    want = int(round(scene["duration"] * proj["fps"]))
    return {"frames_dir": frames_dir, "n_frames": min(n, want), "motion_report": None, "spec": {"duration": min(n, want) / proj["fps"]}}


# --------------------------------------------------------------------------- pipeline
def render_project(name, only=None, force=False, preset_override=None, overlays=True, log=print, draft=None):
    from . import overlays as ov, qc, video
    pdir = project_dir(name)
    proj = read_json(os.path.join(pdir, "project.json"))
    presets = load_presets()
    pkey = preset_name(preset_override or proj.get("preset", "quality"))
    preset = copy.deepcopy(presets[pkey])
    if draft:
        preset["blender"].update({"render_scale": int(draft), "samples": 4, "raytracing": False, "motion_blur": False})
    brand = ba.load_brand(proj.get("brand"))
    lib = motion.load_library()
    total = sum(s["duration"] for s in proj["scenes"])
    log("Project %s  |  %s %dx%d @ %d fps  |  %.1f s in %d scene(s)  |  preset %s" % (
        proj["name"], proj["format"], proj["width"], proj["height"], proj["fps"], total, len(proj["scenes"]), preset["label"]))
    t_all = time.time()
    clips, reports, offset = [], [], 0.0
    for scene in proj["scenes"]:
        sdir = os.path.join(pdir, "scenes", scene["id"])
        os.makedirs(sdir, exist_ok=True)
        clip = os.path.join(sdir, "scene_%s.mp4" % scene_variant(scene, preset))
        log("  scene %s  (%s, %.1f s, seed %s)%s" % (scene["id"], scene["engine"], scene["duration"],
                                                     scene.get("seed", proj["seed"]),
                                                     "  - " + scene["note"] if scene.get("note") else ""))
        skip = only and scene["id"] not in only and os.path.exists(clip)
        if scene["engine"] == "blender":
            if skip:
                gen = {"n_frames": int(round(scene["duration"] * proj["fps"])),
                       "motion_report": read_json(os.path.join(sdir, "motion.json")) if os.path.exists(os.path.join(sdir, "motion.json")) else None,
                       "frames_dir": os.path.join(sdir, "frames_" + scene_variant(scene, preset)),
                       "spec": read_json(os.path.join(sdir, "spec.json"))}
            else:
                gen = generate_blender_scene(proj, scene, sdir, preset, force=force, log=log)
        else:
            gen = generate_comfy_scene(proj, scene, sdir, preset, force=force, log=log)
        n = gen["n_frames"]
        dur = n / float(proj["fps"])
        if not skip or not os.path.exists(clip):
            overlay = None
            if overlays:
                events, techs, repeat_start = [], [], None
                if scene["engine"] == "blender":
                    baked = (gen.get("motion_report") or {}).get("timeline")
                    if baked:                           # the timing the frames were actually rendered with
                        events, repeat_start, order = baked["events"], baked.get("repeat_start"), baked.get("order")
                    else:
                        tl = motion.timeline_from_spec(gen["spec"], lib if not scene["motion"].get("library") else None)
                        events, repeat_start, order = tl.events, getattr(tl, "repeat_start", None), getattr(tl, "order", None)
                    order = order or proj.get("techniques", [])
                    techs = [(t, lib["techniques"][t].get("label", t.upper())) for t in order if t in lib["techniques"]]
                texts = {"exercise_number": scene.get("number", proj.get("number")),
                         "exercise_title": scene.get("title", proj.get("title")), "badge": scene.get("badge")}
                overlay = ov.OverlayRenderer(brand, proj["width"], proj["height"], proj["fps"], dur, events, techs, texts,
                                             repeat_start=repeat_start, t_offset=offset, total_duration=total)
            enc = preset["encode"]
            log("    compositing overlays + encoding ...")
            video.compose(os.path.join(gen["frames_dir"], "f_%04d.png"), clip, proj["width"], proj["height"], proj["fps"], n,
                          overlay=overlay, crf=enc["crf"], preset=enc["preset"], sharpen=enc.get("sharpen", 0.0),
                          grade=video.grade_filter(brand.get("grade")) if scene["engine"] == "blender" else None)
        if preset.get("control_video") and scene["engine"] == "blender":
            from . import control
            portrait = proj["height"] > proj["width"]
            cw, ch = (352, 640) if portrait else (640, 352)
            cpath = os.path.join(pdir, "output", "control_%s_pose.mp4" % scene["id"])
            if not skip or not os.path.exists(cpath):
                control.export(sdir, cpath, kind="pose", width=cw, height=ch, fps=24, max_frames=41)
                log("    pose-control video for diffusion -> %s" % cpath)
        clips.append(clip)
        reports.append(gen.get("motion_report"))
        offset += dur
    out = os.path.join(pdir, "output", "%s_%s_%s%s.mp4" % (proj["name"], proj["format"].replace(":", "x"), pkey,
                                                            "_draft%d" % int(draft) if draft else ""))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    audio = proj.get("audio")
    video.concat(clips, out, audio=audio, silent_audio=bool(proj.get("silent_audio", False)))
    log("  assembled %d scene(s) -> %s" % (len(clips), out))
    engine = "blender" if all(s["engine"] == "blender" for s in proj["scenes"]) else "comfy"
    rep = qc.run_qc(out, {"width": proj["width"], "height": proj["height"], "fps": proj["fps"], "duration": offset,
                          "allowed_cuts": len(clips) - 1}, motion_reports=reports, engine=engine)
    log(qc.format_report(rep))
    log("  total time %s" % str(datetime.timedelta(seconds=int(time.time() - t_all))))
    return out, rep
