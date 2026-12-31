"""Draft of the finished start of the episode: python draft.py K N SECONDS, then python draft.py join N SECONDS"""
import os, subprocess, sys
import edit as E
E.STILL = True; E.shots_table(); B = E.render.BUILD; X = ["-hide_banner", "-loglevel", "error", "-y"]; sec = float(sys.argv[3]); n = int(sys.argv[2])
if sys.argv[1] == "join":
    open(B + "/draft.txt", "w").write("".join("file 'draft_%d.mp4'\n" % k for k in range(n))); out = os.path.join(E.HERE, "output", "DRAFT_first_minute.mp4")
    subprocess.run([E.video.FFMPEG] + X + ["-f", "concat", "-safe", "0", "-i", B + "/draft.txt", "-i", "output/audio/mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-t", str(sec), "-movflags", "+faststart", out], check=True); print(E.video.probe(out))
else:
    k = int(sys.argv[1]); N = int(sec * 30); E.cv2.setNumThreads(1)
    p = subprocess.Popen([E.video.FFMPEG] + X + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1920x1080", "-framerate", "30", "-i", "pipe:0", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-crf", "20", "-preset", "veryfast", "-threads", "2"] + E.video.X264 + [B + "/draft_%d.mp4" % k], stdin=subprocess.PIPE)
    for i in range(N * k // n, N * (k + 1) // n): p.stdin.write(E.frame(i).tobytes())
    p.stdin.close(); assert p.wait() == 0
