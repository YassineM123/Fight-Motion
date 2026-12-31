"""Checks the finished file: python qc.py part K N  (4 at a time), then python qc.py sum N"""
import json, os, re, subprocess, sys
import cv2, numpy as np
import edit as E
F = os.path.join(E.HERE, "output", "FightMotion_EP01_From_Zero_to_Boxer.mp4"); D = os.path.join(E.render.BUILD, "qc"); os.makedirs(D, exist_ok=True)
if sys.argv[1] == "part":
    k, n = int(sys.argv[2]), int(sys.argv[3]); a, b = E.NF * k // n, E.NF * (k + 1) // n; cv2.setNumThreads(2); w, h = 480, 270
    p = subprocess.Popen([E.video.FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", "%.6f" % (a / 30), "-i", F, "-frames:v", str(b - a), "-vf", "scale=%d:%d" % (w, h), "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"], stdout=subprocess.PIPE)
    prev, mean, diff, tiles, i = None, [], [], [], a
    while True:
        buf = p.stdout.read(w * h * 3)
        if len(buf) < w * h * 3: break
        im = np.frombuffer(buf, np.uint8).reshape(h, w, 3); mean.append(float(im.mean())); diff.append(float(np.abs(im.astype(np.int16) - prev).mean()) if prev is not None else 1.); prev = im.astype(np.int16)
        if i % 60 == 30: t = im.copy(); cv2.putText(t, "%.0f" % (i / 30), (4, 20), 0, .6, (0, 255, 255), 2); tiles.append(t)
        i += 1
    json.dump({"a": a, "n": i - a, "want": b - a, "mean": mean, "diff": diff}, open(D + "/%d.json" % k, "w")); print(k, i - a, "of", b - a)
    for s in range(0, len(tiles), 20): t = tiles[s:s + 20]; t += [np.zeros_like(t[0])] * (20 - len(t)); cv2.imwrite(D + "/sheet_%d_%d.jpg" % (k, s // 20), np.vstack([np.hstack(t[r:r + 4]) for r in range(0, 20, 4)]), [1, 88])
else:
    R = [json.load(open(D + "/%d.json" % k)) for k in range(int(sys.argv[2]))]; m = np.concatenate([r["mean"] for r in R]); d = np.concatenate([r["diff"] for r in R]); print("frames", len(m), "| darkest picture %.1f at %.2f s" % (m.min(), m.argmin() / 30))
    run = best = 0; at = 0
    for i, x in enumerate(d < .02): run = run + 1 if x else 0; best, at = (run, i) if run > best else (best, at)
    print("longest identical run %d frames, ends at %.2f s" % (best, at / 30)); cuts = np.where(d > 14)[0]; print("hard changes at", [round(c / 30, 2) for c in cuts])
    r = subprocess.run([E.video.FFMPEG, "-hide_banner", "-i", F, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    print("\n".join(l.strip() for l in r.splitlines() if re.search(r"Duration|Stream #", l))); print(" ".join(r[r.rfind("Summary"):].split()))
