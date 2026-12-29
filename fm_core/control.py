"""Fight Motion - control videos for pose-guided diffusion.

The 3D engine knows the exact skeleton of every frame, so the conditioning
video for a pose-controlled diffusion model (Wan 2.2 Fun Control: pose /
canny) can be drawn from ground truth instead of being estimated with a pose
detector (DWPose / OpenPose) from pixels - no detection errors, no flicker.

  pose  : OpenPose-style coloured skeleton on black (BODY-18 layout)
  canny : edge map of the rendered frames
"""
import os
import subprocess

import numpy as np

from . import project, video

# OpenPose BODY-18: 0 nose 1 neck 2 Rsho 3 Relb 4 Rwri 5 Lsho 6 Lelb 7 Lwri 8 Rhip 9 Rkne 10 Rank 11 Lhip 12 Lkne 13 Lank
LIMBS = [(1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7), (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13), (1, 0)]
COLORS = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
          (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
          (255, 0, 255), (255, 0, 170), (255, 0, 85)]
RIG_TO_BODY = {0: "nose", 2: "upperarm_r", 3: "lowerarm_r", 4: "hand_r", 5: "upperarm_l", 6: "lowerarm_l", 7: "hand_l",
               8: "thigh_r", 9: "calf_r", 10: "foot_r", 11: "thigh_l", 12: "calf_l", 13: "foot_l"}


def keypoints(uv):
    """Rig joints (u, v in the full frame) -> BODY-18 list of (u, v) or None."""
    pts = [None] * 14
    for i, name in RIG_TO_BODY.items():
        if name in uv:
            pts[i] = (uv[name][0], uv[name][1])
    if pts[2] and pts[5]:
        pts[1] = ((pts[2][0] + pts[5][0]) / 2, (pts[2][1] + pts[5][1]) / 2)
    return pts


def draw_pose(pts, width, height, src_aspect):
    """Centre-crop mapping from the scene aspect to the control aspect, OpenPose drawing style."""
    import cv2
    canvas = np.zeros((height, width, 3), np.uint8)
    dst_aspect = width / float(height)

    def to_px(p):
        u, v = p
        if src_aspect < dst_aspect:        # source is taller: crop top/bottom
            k = src_aspect / dst_aspect
            v = (v - 0.5) / k + 0.5
        else:                               # source is wider: crop the sides
            k = dst_aspect / src_aspect
            u = (u - 0.5) / k + 0.5
        return int(round(u * width)), int(round(v * height))
    stick = max(2, int(round(min(width, height) / 90.0)))
    for i, (a, b) in enumerate(LIMBS):
        if pts[a] is None or pts[b] is None:
            continue
        pa, pb = to_px(pts[a]), to_px(pts[b])
        mx, my = (pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0
        length = float(np.hypot(pa[0] - pb[0], pa[1] - pb[1]))
        angle = float(np.degrees(np.arctan2(pa[1] - pb[1], pa[0] - pb[0])))
        poly = cv2.ellipse2Poly((int(mx), int(my)), (int(length / 2), stick), int(angle), 0, 360, 1)
        layer = canvas.copy()
        cv2.fillConvexPoly(layer, poly, COLORS[i][::-1])
        canvas = cv2.addWeighted(canvas, 0.4, layer, 0.6, 0)
    for i, p in enumerate(pts):
        if p is not None:
            cv2.circle(canvas, to_px(p), stick, COLORS[i][::-1], -1, cv2.LINE_AA)
    return canvas


def export(scene_dir, out_path, kind="pose", width=640, height=352, fps=24, max_frames=41, start=0.0):
    """Writes the control clip for one rendered scene. Frame count is forced to 4n+1 (Wan requirement)."""
    import cv2
    spec = project.read_json(os.path.join(scene_dir, "spec.json"))
    rep = project.read_json(os.path.join(scene_dir, "motion.json"))
    src_fps = float(spec["fps"])
    n_src = len(rep["joints_uv"])
    count = int(min(max_frames, (n_src / src_fps - start) * fps))
    count = max(5, ((count - 1) // 4) * 4 + 1)
    src_aspect = spec["width"] / float(spec["height"])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = [video.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "%dx%d" % (width, height), "-framerate", str(fps), "-i", "pipe:0", "-crf", "10", "-preset", "medium"] + video.X264 + [out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(count):
        j = min(n_src - 1, int(round((start + i / float(fps)) * src_fps)))
        if kind == "pose":
            frame = draw_pose(keypoints(rep["joints_uv"][j]), width, height, src_aspect)
        elif kind == "canny":
            img = cv2.imread(os.path.join(spec["frames_dir"], "f_%04d.png" % (j + 1)))
            if img is None:
                raise SystemExit("Scene frames are missing - render the project first")
            h, w = img.shape[:2]
            k = max(width / w, height / h)
            img = cv2.resize(img, (int(round(w * k)), int(round(h * k))), interpolation=cv2.INTER_AREA)
            y0, x0 = (img.shape[0] - height) // 2, (img.shape[1] - width) // 2
            edges = cv2.Canny(cv2.cvtColor(img[y0:y0 + height, x0:x0 + width], cv2.COLOR_BGR2GRAY), 60, 160)
            frame = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
        else:
            raise SystemExit("unknown control kind: %s" % kind)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while writing the control video")
    return out_path
