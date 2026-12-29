"""Fight Motion - automatic quality control.

Checks a finished MP4 against the delivery spec (container, codec, exact
frame rate, resolution, duration) and inspects the decoded frames (black /
frozen frames, luminance flicker, sharpness, subject stability).  For
Blender-engine scenes it also folds in the motion report written by the
renderer (framing, foot contact, joint speeds, joint limits).  The result is
a JSON report + a contact sheet for human review, and a PASS / FAIL verdict.
"""
import json
import os

import cv2
import numpy as np

from . import video


def _check(checks, name, ok, value, expect, severe=True):
    checks.append({"check": name, "ok": bool(ok), "value": value, "expected": expect,
                   "severity": "fail" if severe else "warn"})


def analyse_frames(path, sample_every=1, max_frames=None):
    cap = cv2.VideoCapture(path)
    prev_small, prev_luma = None, None
    stats = {"n": 0, "black": 0, "frozen": 0, "max_frozen_run": 0, "luma": [], "diff": [], "sharp": [],
             "subject_area": [], "subject_cx": [], "subject_cy": []}
    run = 0
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        i += 1
        if (i - 1) % sample_every:
            continue
        if max_frames and stats["n"] >= max_frames:
            break
        small = cv2.resize(frame, (320, int(320 * frame.shape[0] / frame.shape[1])), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        luma = float(gray.mean())
        stats["luma"].append(luma)
        if luma < 4.0:
            stats["black"] += 1
        if prev_small is not None:
            d = float(cv2.absdiff(gray, prev_small).mean())
            stats["diff"].append(d)
            if d < 0.02:
                run += 1
                stats["frozen"] += 1
                stats["max_frozen_run"] = max(stats["max_frozen_run"], run)
            else:
                run = 0
        prev_small = gray
        if stats["n"] % 5 == 0:
            g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h, w = g.shape
            c = g[int(h * 0.3):int(h * 0.8), int(w * 0.25):int(w * 0.75)]
            stats["sharp"].append(float(cv2.Laplacian(c, cv2.CV_64F).var()))
        # subject = bright, unsaturated pixels (the white athlete) in the middle band
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        h, w = gray.shape
        band = np.zeros_like(gray, dtype=bool)
        band[int(h * 0.3):int(h * 0.82), int(w * 0.12):int(w * 0.88)] = True
        mask = (hsv[..., 2] > 150) & (hsv[..., 1] < 70) & band
        area = float(mask.mean())
        stats["subject_area"].append(area)
        if area > 0.002:
            ys, xs = np.nonzero(mask)
            stats["subject_cx"].append(float(xs.mean() / w))
            stats["subject_cy"].append(float(ys.mean() / h))
        stats["n"] += 1
    cap.release()
    return stats


def run_qc(path, expect, motion_reports=None, out_dir=None, engine="blender"):
    """expect: width, height, fps, duration, (optional) audio. Returns report dict."""
    out_dir = out_dir or os.path.dirname(path)
    info = video.probe(path)
    checks = []
    _check(checks, "container is MP4", "mp4" in info["format"], info["format"], "mp4")
    _check(checks, "video codec is H.264", info["codec"] == "h264", info["codec"], "h264")
    _check(checks, "pixel format yuv420p", info["pix_fmt"] == "yuv420p", info["pix_fmt"], "yuv420p")
    _check(checks, "resolution", (info["width"], info["height"]) == (expect["width"], expect["height"]),
           "%dx%d" % (info["width"], info["height"]), "%dx%d" % (expect["width"], expect["height"]))
    exact = "%d" % expect["fps"]
    _check(checks, "exact frame rate", info["fps_avg"] in (exact, exact + "/1"), info["fps_avg"], exact + "/1")
    exp_frames = int(round(expect["duration"] * expect["fps"]))
    _check(checks, "frame count", info["frames"] == exp_frames, info["frames"], exp_frames)
    _check(checks, "duration (s)", abs(info["duration"] - expect["duration"]) <= 1.0 / expect["fps"] + 1e-3,
           round(info["duration"], 3), expect["duration"])

    st = analyse_frames(path)
    luma = np.array(st["luma"]) if st["luma"] else np.zeros(1)
    diff = np.array(st["diff"]) if st["diff"] else np.zeros(1)
    _check(checks, "decoded frames == container frames", st["n"] == info["frames"], st["n"], info["frames"])
    _check(checks, "no black frames", st["black"] == 0, st["black"], 0)
    _check(checks, "no frozen runs (> 3 identical frames)", st["max_frozen_run"] <= 3, st["max_frozen_run"], "<= 3")
    # flicker: frame-to-frame global luminance jumps (overlay fades are slow, cuts are flagged separately)
    dl = np.abs(np.diff(luma)) if len(luma) > 1 else np.zeros(1)
    flicker = float(np.percentile(dl, 99))
    _check(checks, "luminance flicker (p99 jump, 0-255)", flicker < 3.0, round(flicker, 3), "< 3.0")
    spikes = int((diff > max(12.0, float(np.median(diff)) * 12 + 6)).sum())
    _check(checks, "no hard visual discontinuities", spikes <= expect.get("allowed_cuts", 0), spikes,
           "<= %d (scene cuts)" % expect.get("allowed_cuts", 0), severe=False)
    sharp = float(np.median(st["sharp"])) if st["sharp"] else 0.0
    _check(checks, "sharpness (Laplacian variance, subject crop)", sharp > expect.get("min_sharpness", 25.0),
           round(sharp, 1), "> %.0f" % expect.get("min_sharpness", 25.0), severe=False)
    area = np.array(st["subject_area"]) if st["subject_area"] else np.zeros(1)
    present = float((area > 0.004).mean())
    _check(checks, "subject visible in every frame", present > 0.995, round(present, 4), "> 0.995")
    if area.mean() > 0:
        cv = float(area.std() / max(area.mean(), 1e-6))
        _check(checks, "character consistency (visible-body area variation)", cv < 0.45, round(cv, 3), "< 0.45",
               severe=(engine != "blender"))
    if st["subject_cx"]:
        cx = np.array(st["subject_cx"])
        jump = float(np.abs(np.diff(cx)).max()) if len(cx) > 1 else 0.0
        _check(checks, "subject position stable (max centroid jump / frame)", jump < 0.08, round(jump, 4), "< 0.08",
               severe=False)

    motion = {}
    for rep in motion_reports or []:
        if not rep:
            continue
        sid = rep.get("scene", "scene")
        motion[sid] = {k: v for k, v in rep.items() if k not in ("bbox_per_frame", "joints_uv")}
        f = rep.get("framing", {})
        if f:
            inside = f["min_u"] >= 0.02 and f["max_u"] <= 0.98 and f["min_v"] >= 0.02 and f["max_v"] <= 0.98
            _check(checks, "[%s] full body inside frame" % sid, inside,
                   "u %.2f-%.2f, v %.2f-%.2f" % (f["min_u"], f["max_u"], f["min_v"], f["max_v"]), "0.02-0.98")
        _check(checks, "[%s] feet never below the floor" % sid, rep["min_foot_z"] > -0.012,
               round(rep["min_foot_z"], 4), "> -0.012 m")
        _check(checks, "[%s] planted feet do not slide" % sid, rep["max_planted_slide"] < 0.004,
               round(rep["max_planted_slide"], 5), "< 0.004 m/frame")
        _check(checks, "[%s] peak hand speed plausible" % sid, 2.0 < rep["peak_hand_speed"] < 16.0 or not rep.get("has_strikes", True),
               round(rep["peak_hand_speed"], 2), "2-16 m/s", severe=False)
        _check(checks, "[%s] no joint pops (hips, head, knees, ankles)" % sid, rep["max_joint_jump"] < 0.12,
               round(rep["max_joint_jump"], 4), "< 0.12 m between frames")
        if "max_solver_error" in rep:
            _check(checks, "[%s] baked animation matches the planned motion" % sid, rep["max_solver_error"] < 1e-3,
                   rep["max_solver_error"], "< 1e-3 m")
        _check(checks, "[%s] elbow / knee angles within anatomical range" % sid,
               rep["min_elbow_deg"] >= 20 and rep["max_elbow_deg"] <= 179.5 and rep["min_knee_deg"] >= 40 and rep["max_knee_deg"] <= 179.5,
               "elbow %.0f-%.0f, knee %.0f-%.0f" % (rep["min_elbow_deg"], rep["max_elbow_deg"], rep["min_knee_deg"], rep["max_knee_deg"]),
               "elbow 20-179.5, knee 40-179.5")
        _check(checks, "[%s] bone lengths constant (no morphing)" % sid, rep["max_bone_length_error"] < 1e-4,
               rep["max_bone_length_error"], "< 1e-4 m")

    failed = [c for c in checks if not c["ok"] and c["severity"] == "fail"]
    warned = [c for c in checks if not c["ok"] and c["severity"] == "warn"]
    report = {"file": path, "verdict": "PASS" if not failed else "FAIL", "failed": len(failed), "warnings": len(warned),
              "stream": info, "checks": checks, "motion": motion,
              "frame_stats": {"mean_luma": round(float(luma.mean()), 2), "median_frame_diff": round(float(np.median(diff)), 3),
                              "median_sharpness": round(sharp, 1), "frozen_frames": st["frozen"]}}
    base = os.path.splitext(os.path.basename(path))[0]
    try:
        report["contact_sheet"] = video.contact_sheet(path, os.path.join(out_dir, base + "_contact_sheet.jpg"))
    except Exception as exc:  # the sheet is a convenience, never a reason to fail
        report["contact_sheet_error"] = str(exc)
    with open(os.path.join(out_dir, base + "_qc.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    return report


def _look_stats(path):
    """Numbers that describe how a video looks, for a like-for-like comparison of two clips."""
    st = analyse_frames(path)
    luma = np.array(st["luma"]) if st["luma"] else np.zeros(1)
    diff = np.array(st["diff"]) if st["diff"] else np.zeros(1)
    dl = np.abs(np.diff(luma)) if len(luma) > 1 else np.zeros(1)
    area = np.array(st["subject_area"]) if st["subject_area"] else np.zeros(1)
    cap = cv2.VideoCapture(path)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or st["n"]
    sat, red, contrast = [], [], []
    for k in range(12):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (k + 0.5) / 12))
        ok, frame = cap.read()
        if not ok:
            continue
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        sat.append(float(hsv[..., 1].mean()))
        b, g, r = [float(c.mean()) for c in cv2.split(frame)]
        red.append(r / max(1.0, (r + g + b) / 3.0))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        contrast.append(float(np.percentile(gray, 99) - np.percentile(gray, 1)))
    cap.release()
    info = video.probe(path)
    return {"resolution": "%dx%d" % (info["width"], info["height"]), "fps": info["fps_avg"], "frames": info["frames"],
            "duration_s": round(info["duration"], 3), "codec": info["codec"],
            "mean_luma": round(float(luma.mean()), 2),
            "contrast_p1_p99": round(float(np.mean(contrast)), 1) if contrast else 0.0,
            "mean_saturation": round(float(np.mean(sat)), 1) if sat else 0.0,
            "red_dominance": round(float(np.mean(red)), 3) if red else 0.0,
            "median_sharpness": round(float(np.median(st["sharp"])), 1) if st["sharp"] else 0.0,
            "motion_energy": round(float(np.median(diff)), 3),
            "flicker_p99": round(float(np.percentile(dl, 99)), 3),
            "black_frames": st["black"], "frozen_frames": st["frozen"], "max_frozen_run": st["max_frozen_run"],
            "subject_area_median": round(float(np.median(area)), 4),
            "subject_area_variation": round(float(area.std() / max(area.mean(), 1e-6)), 3)}


def compare_to_reference(path, reference, out_dir=None, tiles=5):
    """Side-by-side look comparison of a finished video with a reference clip.

    Writes <name>_vs_reference.jpg (reference frames on top, this video below, taken at the same
    relative times) and <name>_vs_reference.json. Only image statistics are compared - the audio
    track of the reference is never read."""
    out_dir = out_dir or os.path.dirname(path)
    a, b = _look_stats(reference), _look_stats(path)
    rows = []

    def row(label, key, better, tol=0.0):
        """better: 'higher' | 'lower' | 'close' (within tol, relative) | None (information only)."""
        ra, rb = a[key], b[key]
        ok = None
        if better == "higher":
            ok = rb >= ra * (1.0 - tol)
        elif better == "lower":
            ok = rb <= ra * (1.0 + tol) + 1e-9
        elif better == "close":
            ok = abs(rb - ra) <= tol * max(abs(ra), 1e-6)
        rows.append({"metric": label, "reference": ra, "video": rb, "ok": ok})

    row("resolution", "resolution", None)
    row("frame rate", "fps", None)
    row("sharpness (Laplacian variance, subject crop)", "median_sharpness", "higher", 0.10)
    row("luminance flicker (p99 jump)", "flicker_p99", "lower", 0.10)
    row("frozen frames", "frozen_frames", "lower")
    row("black frames", "black_frames", "lower")
    row("character size stability (area variation)", "subject_area_variation", "lower", 0.25)
    row("athlete size in frame (median area)", "subject_area_median", None)
    row("mean brightness (0-255)", "mean_luma", "close", 0.50)
    row("contrast (p1-p99 range)", "contrast_p1_p99", "higher", 0.20)
    row("red dominance of the grade", "red_dominance", "close", 0.35)
    row("mean saturation", "mean_saturation", None)
    row("motion energy (median frame difference)", "motion_energy", None)

    def strip(p, h=560):
        cap = cv2.VideoCapture(p)
        n = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        out = []
        for k in range(tiles):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (0.08 + 0.80 * k / max(1, tiles - 1))))
            ok, frame = cap.read()
            if ok:
                w = int(round(frame.shape[1] * h / float(frame.shape[0])))
                out.append(cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA))
        cap.release()
        return np.hstack(out) if out else np.zeros((h, 10, 3), np.uint8)

    top, bottom = strip(reference), strip(path)
    w = max(top.shape[1], bottom.shape[1])
    pad = lambda im: cv2.copyMakeBorder(im, 34, 0, 0, w - im.shape[1], cv2.BORDER_CONSTANT, value=(18, 18, 18))
    top, bottom = pad(top), pad(bottom)
    cv2.putText(top, "REFERENCE", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(bottom, "THIS VIDEO", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
    base = os.path.splitext(os.path.basename(path))[0]
    sheet = os.path.join(out_dir, base + "_vs_reference.jpg")
    cv2.imwrite(sheet, np.vstack([top, bottom]), [cv2.IMWRITE_JPEG_QUALITY, 90])
    result = {"video": path, "reference": reference, "rows": rows, "sheet": sheet,
              "behind_reference": [r["metric"] for r in rows if r["ok"] is False]}
    with open(os.path.join(out_dir, base + "_vs_reference.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    return result


def format_comparison(result):
    lines = ["Comparison with the reference clip", "  %-48s %14s %14s" % ("", "reference", "this video")]
    for r in result["rows"]:
        mark = "    " if r["ok"] is None else ("ok  " if r["ok"] else "DIFF")
        lines.append("  [%s] %-42s %14s %14s" % (mark, r["metric"][:42], r["reference"], r["video"]))
    lines.append("  side-by-side frames: %s" % result["sheet"])
    return "\n".join(lines)


def format_report(report):
    lines = ["QC %s  -  %s" % (report["verdict"], report["file"])]
    s = report["stream"]
    lines.append("  %dx%d  %s fps  %d frames  %.3f s  %s/%s  audio=%s" % (
        s["width"], s["height"], s["fps_avg"], s["frames"], s["duration"], s["codec"], s["pix_fmt"], ",".join(s["audio"]) or "none"))
    for c in report["checks"]:
        mark = "ok  " if c["ok"] else ("FAIL" if c["severity"] == "fail" else "warn")
        lines.append("  [%s] %-58s %s   (expected %s)" % (mark, c["check"], c["value"], c["expected"]))
    return "\n".join(lines)
