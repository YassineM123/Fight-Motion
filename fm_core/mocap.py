"""Fight Motion - motion capture from an ordinary video (CPU only).

Pose extraction / skeleton tracking with MediaPipe Pose (33 landmarks with
metric 3D "world" coordinates, hip-centred).  The landmarks are filtered,
normalised to the character's proportions and converted into the same pose
description the technique library uses, so the analytic rig solver plays the
captured motion on the Fight Motion character:

    video -> landmarks (2D + 3D) -> temporal filter -> retarget -> track.json
          -> motion builder "track" -> Blender render

Why MediaPipe and not DWPose here: DWPose gives (better) 2D keypoints, which
is what pose-conditioned diffusion needs, but driving a 3D rig requires depth.
MediaPipe's world landmarks provide it without a GPU.  A 2D OpenPose-style
control video for diffusion is produced by fm_core/control.py instead.
"""
import json
import math
import os

import numpy as np

# MediaPipe landmark indices
NOSE, L_EAR, R_EAR = 0, 7, 8
L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK, L_HEEL, R_HEEL, L_TOE, R_TOE = 23, 24, 25, 26, 27, 28, 29, 30, 31, 32

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task"
MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "models", "pose_landmarker_heavy.task")

# rig proportions of the 1.80 m character (metres), used to normalise any performer
RIG = {"hip_h": 0.955, "hip_w": 0.20, "sh_w": 0.39, "arm": 0.575, "leg": 0.86}


def ensure_model(log=print):
    if os.path.exists(MODEL_PATH):
        return MODEL_PATH
    import urllib.request
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    log("  downloading pose model (30 MB, one time) ...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


def extract_landmarks(video_path, max_seconds=None, log=print):
    """Returns fps, list of per-frame dicts {world: (33,3) | None, image: (33,3) | None, vis: (33,)}."""
    import cv2
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise SystemExit("Cannot open video: %s" % video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    opts = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ensure_model(log)),
        running_mode=vision.RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5, min_tracking_confidence=0.5)
    frames = []
    with vision.PoseLandmarker.create_from_options(opts) as lm:
        i = 0
        while True:
            ok, bgr = cap.read()
            if not ok or (max_seconds and i / fps >= max_seconds):
                break
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(i * 1000.0 / fps))
            if res.pose_world_landmarks:
                w = np.array([[p.x, p.y, p.z] for p in res.pose_world_landmarks[0]], dtype=np.float64)
                im = np.array([[p.x, p.y, p.z] for p in res.pose_landmarks[0]], dtype=np.float64)
                vis = np.array([p.visibility for p in res.pose_landmarks[0]], dtype=np.float64)
                frames.append({"world": w, "image": im, "vis": vis})
            else:
                frames.append({"world": None, "image": None, "vis": np.zeros(33)})
            i += 1
            if i % 150 == 0:
                log("  tracked %d frames" % i)
    cap.release()
    return fps, frames


def _fill_and_filter(arr, valid, fps, cutoff_hz=7.0):
    """Linear gap fill + zero-phase low-pass (removes jitter, keeps punches)."""
    n = len(arr)
    idx = np.arange(n)
    good = np.nonzero(valid)[0]
    if len(good) == 0:
        raise SystemExit("No person was detected in the video.")
    flat = arr.reshape(n, -1).copy()
    for c in range(flat.shape[1]):
        flat[:, c] = np.interp(idx, good, flat[good, c])
    flat = _median5(flat)                                # single-frame spikes
    sigma = fps / (2 * math.pi * cutoff_hz)
    r = max(1, int(sigma * 3))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(flat, ((r, r), (0, 0)), mode="edge")
    out = np.stack([np.convolve(pad[:, c], k, mode="valid") for c in range(flat.shape[1])], axis=1)
    return out.reshape(arr.shape)


BONES = ((L_SH, L_EL), (L_EL, L_WR), (R_SH, R_EL), (R_EL, R_WR), (L_HIP, L_KNEE), (L_KNEE, L_ANK),
         (R_HIP, R_KNEE), (R_KNEE, R_ANK), (L_SH, R_SH), (L_HIP, R_HIP))


def depth_scale(P):
    """A rigid limb must keep its length whatever direction it points in.  Find
    the depth-axis scale kz that makes the tracked bone lengths most constant:
    (dx^2 + dz^2) + kz^2 * dy^2 = L_b^2   (least squares over all frames / bones)."""
    rows, rhs = [], []
    nb = len(BONES)
    for bi, (a_, b_) in enumerate(BONES):
        d = P[:, a_] - P[:, b_]
        for i in range(0, len(d), max(1, len(d) // 300)):
            r = np.zeros(nb + 1)
            r[0] = d[i, 1] ** 2
            r[1 + bi] = -1.0
            rows.append(r)
            rhs.append(-(d[i, 0] ** 2 + d[i, 2] ** 2))
    sol, *_ = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)
    kz2 = float(sol[0])
    return float(min(1.25, max(0.5, math.sqrt(kz2)))) if kz2 > 0 else 1.0


def reject_outliers(world, valid, fps):
    """Frames whose skeleton jumps implausibly from the last good frame (fades,
    cuts, occlusions) are dropped and later re-filled by interpolation."""
    core = [L_SH, R_SH, L_HIP, R_HIP, L_KNEE, R_KNEE, L_EL, R_EL]
    out = valid.copy()
    last = None
    gap = 0
    for i in range(len(world)):
        if not out[i]:
            gap += 1
            continue
        if last is not None:
            jump = float(np.median(np.linalg.norm(world[i, core] - world[last, core], axis=1)))
            if jump > 0.10 * (1 + min(gap, 4)) * (30.0 / fps):
                out[i] = False
                gap += 1
                if gap > int(fps * 0.6):     # it stayed different: accept the new pose (a real cut)
                    out[i] = True
                    last, gap = i, 0
                continue
        last, gap = i, 0
    return out


def _median5(arr):
    pad = np.pad(arr, ((2, 2),) + ((0, 0),) * (arr.ndim - 1), mode="edge")
    stack = np.stack([pad[k:k + len(arr)] for k in range(5)], axis=0)
    return np.median(stack, axis=0)


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def _deg(x):
    return float(math.degrees(x))


def retarget(world, fps, mirror=False, guard_yaw=-36.0):
    """world: (N,33,3) MediaPipe world landmarks (x to image right, y down, z away from the camera).
    Returns per-frame pose overrides in the technique-library convention
    ((left, forward, up) metres, degrees) for the analytic rig solver."""
    N = world.shape[0]
    P = np.stack([world[:, :, 0], world[:, :, 2], -world[:, :, 1]], axis=2)      # z-up, Y = camera depth
    kz = depth_scale(P)
    P[:, :, 1] *= kz                                     # monocular depth is the least reliable axis: calibrate it
    if mirror:
        P[:, :, 0] *= -1
        for a_, b_ in ((L_SH, R_SH), (L_EL, R_EL), (L_WR, R_WR), (L_HIP, R_HIP), (L_KNEE, R_KNEE), (L_ANK, R_ANK),
                       (L_HEEL, R_HEEL), (L_TOE, R_TOE), (L_EAR, R_EAR)):
            P[:, [a_, b_]] = P[:, [b_, a_]]
    # body frame from the median pose
    hips_l = np.median(P[:, L_HIP] - P[:, R_HIP], axis=0)
    left0 = _unit(np.array([hips_l[0], hips_l[1], 0.0]))
    up0 = np.array([0.0, 0.0, 1.0])
    fwd0 = np.cross(left0, up0)                         # right-handed, z-up: forward = left x up
    # the library stance is bladed (pelvis yaw = guard_yaw towards the opponent line); orient the capture the same way
    g = math.radians(-guard_yaw)
    Lax = math.cos(g) * left0 - math.sin(g) * fwd0
    Fax = math.sin(g) * left0 + math.cos(g) * fwd0
    Q = P @ np.stack([Lax, Fax, up0], axis=0).T          # (N,33,3) in (left, forward, up)
    hip_c = 0.5 * (Q[:, L_HIP] + Q[:, R_HIP])
    sh_c = 0.5 * (Q[:, L_SH] + Q[:, R_SH])

    def seg(a_, b_):
        return np.linalg.norm(Q[:, a_] - Q[:, b_], axis=1)
    leg = np.median(seg(L_HIP, L_KNEE) + seg(L_KNEE, L_ANK) + seg(R_HIP, R_KNEE) + seg(R_KNEE, R_ANK)) / 2
    arm = np.median(seg(L_SH, L_EL) + seg(L_EL, L_WR) + seg(R_SH, R_EL) + seg(R_EL, R_WR)) / 2
    k_leg, k_arm = RIG["leg"] / max(leg, 1e-3), RIG["arm"] / max(arm, 1e-3)
    foot_low = np.minimum.reduce([Q[:, L_HEEL, 2], Q[:, R_HEEL, 2], Q[:, L_TOE, 2], Q[:, R_TOE, 2]])
    hip_h = np.clip((hip_c[:, 2] - foot_low) * k_leg, 0.55, RIG["hip_h"] + 0.03)

    def yaw_of(lvec):                                    # yaw of a left-pointing body axis, + = turn left
        return math.atan2(-lvec[1], lvec[0])

    # ---- root reconstruction by foot locking (world landmarks are hip-centred)
    FEET = (("l", L_ANK, L_HEEL, L_TOE), ("r", R_ANK, R_HEEL, R_TOE))
    rel, lift, fyaw, heel = {}, {}, {}, {}
    for s, ank, he, toe in FEET:
        ball = Q[:, toe] * 0.75 + Q[:, ank] * 0.25
        rel[s] = (ball - hip_c)[:, :2] * k_leg
        lift[s] = np.maximum(0.0, (np.minimum(Q[:, toe, 2], Q[:, he, 2]) - foot_low) * k_leg - 0.02)
        d = Q[:, toe] - Q[:, he]
        fyaw[s] = np.degrees(np.arctan2(-d[:, 0], d[:, 1]))
        heel[s] = np.degrees(np.arcsin(np.clip((Q[:, he, 2] - Q[:, toe, 2]) * k_leg / 0.2, 0.0, 0.85)))
    # planted = low and not travelling (relative to the other foot / hips)
    planted = {}
    for s in ("l", "r"):
        sp = np.zeros(N)
        sp[1:] = np.linalg.norm(np.diff(rel[s], axis=0), axis=1)
        low = lift[s] < 0.035
        planted[s] = low.copy()
        # runs shorter than 4 frames are not real ground contacts
        i = 0
        while i < N:
            if planted[s][i]:
                j = i
                while j < N and planted[s][j]:
                    j += 1
                if j - i < 4:
                    planted[s][i:j] = False
                i = j
            else:
                i += 1
    pelvis = np.zeros((N, 2))
    pelvis[0] = -0.5 * (rel["l"][0] + rel["r"][0])
    for i in range(1, N):
        d = [-(rel[s][i] - rel[s][i - 1]) for s in ("l", "r") if planted[s][i] and planted[s][i - 1]]
        v = np.mean(d, axis=0) if d else np.zeros(2)
        n = np.linalg.norm(v)
        if n > 0.06:                                    # 1.8 m/s at 30 fps: faster hips are tracking noise
            v *= 0.06 / n
        pelvis[i] = pelvis[i - 1] + v
    foot = {}
    idx = np.arange(N)
    for s in ("l", "r"):
        raw = pelvis + rel[s]
        corr = np.zeros((N, 2))
        mask = planted[s].copy()
        i = 0
        while i < N:
            if mask[i]:
                j = i
                while j < N and mask[j]:
                    j += 1
                corr[i:j] = np.median(raw[i:j], axis=0) - raw[i:j]      # exact lock while planted
                i = j
            else:
                i += 1
        if mask.any() and not mask.all():
            for c in range(2):
                corr[~mask, c] = np.interp(idx[~mask], idx[mask], corr[mask, c])   # continuous in between
        foot[s] = raw + corr
        lift[s] = np.where(mask, 0.0, np.maximum(lift[s], 0.008))
    centre = np.median(0.5 * (foot["l"] + foot["r"]), axis=0)        # keep the athlete on his mark
    pelvis -= centre
    for s in ("l", "r"):
        foot[s] -= centre

    frames = []
    for i in range(N):
        q = Q[i]
        hc, sc = hip_c[i], sh_c[i]
        pel_yaw = yaw_of(_unit(q[L_HIP] - q[R_HIP]))
        ch_yaw = yaw_of(_unit(q[L_SH] - q[R_SH]))
        spine = _unit(sc - hc)
        pitch = _deg(math.atan2(spine[1], spine[2]))      # + = lean towards the opponent
        roll = _deg(math.atan2(spine[0], spine[2]))       # + = lean to the athlete's left
        v = q[NOSE] - 0.5 * (q[L_EAR] + q[R_EAR])
        head_yaw = _deg(math.atan2(v[0], max(v[1], 1e-3)))
        head_pitch = min(35.0, max(-20.0, _deg(math.atan2(-v[2], math.hypot(v[0], v[1]))) - 4.0))
        pose = {
            "pelvis": {"pos": [float(pelvis[i][0]), float(pelvis[i][1]), float(hip_h[i] - RIG["hip_h"])],
                       "yaw": _deg(pel_yaw), "pitch": pitch * 0.35, "roll": roll * 0.35},
            "chest": {"yaw": _deg(ch_yaw - pel_yaw), "pitch": pitch * 0.65, "roll": roll * 0.65},
            "head": {"yaw": min(60.0, max(-80.0, 0.6 * head_yaw + 0.4 * _deg(ch_yaw))), "pitch": head_pitch, "roll": roll * 0.5},
        }
        for s, sh, el, wr in (("l", L_SH, L_EL, L_WR), ("r", R_SH, R_EL, R_WR)):
            w_rel = (q[wr] - q[sh]) * k_arm
            e_rel = (q[el] - q[sh]) * k_arm
            fore = _unit(q[wr] - q[el])
            pose["arm_" + s] = {
                "targets": [[1.0, {"space": "shoulder", "pos": [float(w_rel[0]), float(w_rel[1]), float(w_rel[2])]}]],
                "elbow_dir": [float(e_rel[0]), float(-e_rel[1]), float(e_rel[2])],
                # palm turns down as the forearm drives forward (straight punches); thumb-up in guard
                "pron": float(12.0 + 72.0 * max(0.0, fore[1]) ** 2), "elbow": 0.0, "shrug": 6.0,
                "protract": float(14.0 * max(0.0, fore[1])), "wrist": 0.0,
            }
        for s in ("l", "r"):
            pose["leg_" + s] = {"pos": [float(foot[s][i][0]), float(foot[s][i][1]), float(lift[s][i])],
                                "yaw": float(fyaw[s][i]), "heel": float(heel[s][i]), "knee": 0.0}
        frames.append(pose)
    # a cut / fade in the source leaves a pose discontinuity: bridge it with a short eased transition
    head = np.concatenate([pelvis, hip_h[:, None]], axis=1) + (Q[:, NOSE] - hip_c) * k_leg
    step = np.zeros(N)
    step[1:] = np.linalg.norm(np.diff(head, axis=0), axis=1) * (fps / 30.0)
    healed = heal_cuts(frames, np.nonzero(step > 0.13)[0])
    return frames, {"healed_cuts": healed, "scale_leg": float(k_leg), "scale_arm": float(k_arm), "depth_scale": float(kz),
                    "stance_length": float(np.median(np.linalg.norm(foot["l"] - foot["r"], axis=1))),
                    "standing_hip_height": float(np.percentile(hip_h, 90))}


def heal_cuts(frames, cut_frames, half=6):
    from .motion import _lerp_track
    n, done, last = len(frames), 0, -100
    for i in cut_frames:
        if i - last <= half:
            continue
        a_, b_ = max(0, i - half), min(n - 1, i + half)
        A, B = json.loads(json.dumps(frames[a_])), json.loads(json.dumps(frames[b_]))
        for j in range(a_ + 1, b_):
            u = (j - a_) / float(b_ - a_)
            u = u * u * (3 - 2 * u)
            f = _lerp_track(A, B, u)
            for s_ in ("l", "r"):
                la, lb = A["leg_" + s_]["pos"], B["leg_" + s_]["pos"]
                if math.hypot(la[0] - lb[0], la[1] - lb[1]) > 0.02:      # the foot has to travel: lift it
                    f["leg_" + s_]["pos"][2] = max(f["leg_" + s_]["pos"][2], 0.008 + 0.04 * math.sin(math.pi * u))
            frames[j] = f
        last, done = i, done + 1
    return done


def _stabilise_feet(frames, fps):
    """Planted feet keep their direction unless they really pivot (removes yaw jitter)."""
    for s in ("l", "r"):
        held = None
        for f in frames:
            leg = f["leg_" + s]
            if leg["pos"][2] < 0.004:
                if held is None or abs(leg["yaw"] - held) > 10.0:
                    held = leg["yaw"] if held is None else held + (leg["yaw"] - held) * 0.5
                leg["yaw"] = held
                leg["pos"][2] = 0.0
            else:
                held = None
    return frames


def video_to_track(video_path, out_path, log=print, preview=None, max_seconds=None, mirror=False, target_fps=30.0):
    fps, raw = extract_landmarks(video_path, max_seconds=max_seconds, log=log)
    n = len(raw)
    valid = np.array([r["world"] is not None and float(np.mean(r["vis"][[L_SH, R_SH, L_HIP, R_HIP]])) > 0.5 for r in raw])
    coverage = float(valid.mean()) if n else 0.0
    if coverage < 0.3:
        raise SystemExit("Pose was only detected in %.0f%% of the frames - use a clearer reference video "
                         "(one person, full body visible)." % (coverage * 100))
    world = np.stack([r["world"] if r["world"] is not None else np.zeros((33, 3)) for r in raw])
    valid = reject_outliers(world, valid, fps)
    world = _fill_and_filter(world, valid, fps)
    lower = [L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK, L_HEEL, R_HEEL, L_TOE, R_TOE]
    world[:, lower] = _fill_and_filter(world[:, lower], np.ones(len(world), bool), fps, cutoff_hz=4.5)   # legs move slower than fists
    frames, meta = retarget(world, fps, mirror=mirror)
    frames = _stabilise_feet(frames, fps)
    track = {"source": os.path.basename(video_path), "fps": float(fps), "frames": frames, "coverage": coverage,
             "tracker": "mediapipe pose_landmarker_heavy (world landmarks)", "meta": meta, "loop": True,
             "rejected_frames": int((~valid).sum())}
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(track, fh)
    if preview:
        write_preview(video_path, raw, preview, fps)
    return {"frames": n, "fps": float(fps), "coverage": coverage}


EDGES = [(L_SH, R_SH), (L_SH, L_EL), (L_EL, L_WR), (R_SH, R_EL), (R_EL, R_WR), (L_SH, L_HIP), (R_SH, R_HIP),
         (L_HIP, R_HIP), (L_HIP, L_KNEE), (L_KNEE, L_ANK), (R_HIP, R_KNEE), (R_KNEE, R_ANK), (L_ANK, L_TOE), (R_ANK, R_TOE)]


def write_preview(video_path, raw, out_path, fps):
    """Source video with the tracked skeleton drawn on top (to judge tracking quality)."""
    import cv2
    from . import video as fmv
    import subprocess
    cap = cv2.VideoCapture(video_path)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cmd = [fmv.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (w, h),
           "-framerate", "%.5f" % fps, "-i", "pipe:0", "-vf", "scale=-2:720", "-crf", "20", "-preset", "veryfast"] + fmv.X264 + [out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for r in raw:
        ok, bgr = cap.read()
        if not ok:
            break
        if r["image"] is not None:
            pts = [(int(p[0] * w), int(p[1] * h)) for p in r["image"]]
            for a, b in EDGES:
                if r["vis"][a] > 0.4 and r["vis"][b] > 0.4:
                    cv2.line(bgr, pts[a], pts[b], (40, 40, 235), max(2, w // 240), cv2.LINE_AA)
            for j in (L_SH, R_SH, L_EL, R_EL, L_WR, R_WR, L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK):
                cv2.circle(bgr, pts[j], max(3, w // 160), (255, 255, 255), -1, cv2.LINE_AA)
        proc.stdin.write(bgr.tobytes())
    proc.stdin.close()
    proc.wait()
    cap.release()
    return out_path
