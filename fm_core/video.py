"""Fight Motion - ffmpeg helpers: compositing, upscaling, interpolation, assembly."""
import os
import subprocess

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd, **kw):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg failed (%d):\n%s\n%s" % (proc.returncode, " ".join(map(str, cmd)),
                                                             proc.stderr.decode("utf-8", "replace")[-3000:]))
    return proc


X264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.2",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart"]


def grade_filter(g):
    """ffmpeg filter for the colour grade block of the brand file (None when it is switched off).
    contrast / saturation / gamma are multipliers around 1.0; `red` pushes shadows and midtones to red."""
    if not g or not g.get("enabled", True):
        return None
    red = float(g.get("red", 0.0))
    return "eq=contrast=%.3f:saturation=%.3f:gamma=%.3f,colorbalance=rs=%.3f:gs=%.3f:bs=%.3f:rm=%.3f:bm=%.3f" % (
        float(g.get("contrast", 1.0)), float(g.get("saturation", 1.0)), float(g.get("gamma", 1.0)),
        red, -red / 3.0, -red / 2.5, red / 2.0, -red / 3.0)


def compose(frames_pattern, out_path, width, height, fps, n_frames, overlay=None, crf=15, preset="slow",
            start_number=1, progress=None, sharpen=0.0, grade=None):
    """Scene frames (PNG sequence, any size) -> H.264 MP4 at width x height.
    `overlay` is an object with .frame(i) -> RGBA PIL image of the output size;
    it is piped to ffmpeg as raw video so no intermediate files are written.
    `grade` is an optional ffmpeg filter applied to the picture only (never to the graphics)."""
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
           "-framerate", str(fps), "-start_number", str(start_number), "-i", frames_pattern]
    vf = "[0:v]scale=%d:%d:flags=lanczos+accurate_rnd:out_color_matrix=bt709%s%s,format=gbrp[bg]" % (
        width, height, (",unsharp=5:5:%.2f:5:5:0.0" % sharpen) if sharpen > 0 else "", ("," + grade) if grade else "")
    if overlay is not None:
        cmd += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "%dx%d" % (width, height), "-framerate", str(fps), "-i", "pipe:0"]
        vf += ";[bg][1:v]overlay=0:0:format=gbrp:shortest=1[v]"
    else:
        vf += ";[bg]null[v]"
    vf += ";[v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[out]"
    cmd += ["-filter_complex", vf, "-map", "[out]", "-frames:v", str(n_frames), "-r", str(fps),
            "-crf", str(crf), "-preset", preset] + X264 + ["-an", out_path]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if overlay is None:
        run(cmd)
        return out_path
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(n_frames):
            proc.stdin.write(overlay.frame(i).tobytes())
            if progress and i % 30 == 0:
                progress(i, n_frames)
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    err = proc.stderr.read().decode("utf-8", "replace")
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg compose failed:\n" + err[-3000:])
    return out_path


def concat(paths, out_path, audio=None, silent_audio=True, fps=30):
    """Lossless assembly of scene MP4s (same codec settings), optional audio bed."""
    lst = out_path + ".txt"
    with open(lst, "w", encoding="utf-8") as fh:
        for p in paths:
            fh.write("file '%s'\n" % os.path.abspath(p).replace("\\", "/").replace("'", "'\\''"))
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst]
    if audio and os.path.exists(audio):
        cmd += ["-stream_loop", "-1", "-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    elif silent_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "96k", "-shortest"]
    else:
        cmd += ["-map", "0:v", "-an"]
    cmd += ["-c:v", "copy", "-movflags", "+faststart", out_path]
    run(cmd)
    os.remove(lst)
    return out_path


def extract_frames(video, out_dir, fps=None, pattern="f_%04d.png"):
    """Video -> PNG sequence (used for diffusion-engine clips)."""
    os.makedirs(out_dir, exist_ok=True)
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", video]
    if fps:
        cmd += ["-vf", "fps=%s" % fps]
    cmd += ["-start_number", "1", os.path.join(out_dir, pattern)]
    run(cmd)
    return len([f for f in os.listdir(out_dir) if f.endswith(".png")])


def interpolate(video, out_path, fps=30, mode="mci"):
    """Motion-compensated frame interpolation (CPU). Used when a diffusion clip
    was generated below the delivery frame rate (e.g. 16/24 -> 30 fps)."""
    vf = "minterpolate=fps=%d:mi_mode=%s:mc_mode=aobmc:me_mode=bidir:vsbmc=1" % (fps, mode)
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vf", vf, "-r", str(fps),
         "-crf", "12", "-preset", "medium"] + X264 + ["-an", out_path])
    return out_path


def upscale(video, out_path, width, height, sharpen=0.6):
    """High-quality Lanczos upscale + light unsharp, letterbox-free (cover + crop)."""
    vf = ("scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos+accurate_rnd,crop=%d:%d,"
          "unsharp=5:5:%.2f:5:5:0.0" % (width, height, width, height, sharpen))
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vf", vf,
         "-crf", "12", "-preset", "medium"] + X264 + ["-an", out_path])
    return out_path


def deflicker(video, out_path, size=5):
    """Temporal stabilisation of luminance flicker (diffusion clips)."""
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vf",
         "deflicker=size=%d:mode=pm,hqdn3d=1.5:1.5:6:6" % size, "-crf", "12", "-preset", "medium"] + X264 + ["-an", out_path])
    return out_path


def contact_sheet(video, out_path, columns=6, rows=2, tile_w=360):
    info = probe(video)
    n = columns * rows
    step = max(1, info["frames"] // n)
    vf = "select='not(mod(n\\,%d))',scale=%d:-1,tile=%dx%d" % (step, tile_w, columns, rows)
    run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vf", vf, "-frames:v", "1",
         "-q:v", "3", "-update", "1", out_path])
    return out_path


def probe(path):
    """Exact stream facts via PyAV (rational frame rate, frame count, codec)."""
    import av
    with av.open(path) as c:
        v = c.streams.video[0]
        frames = v.frames
        if not frames:
            frames = sum(1 for _ in c.decode(video=0))
        info = {
            "width": v.codec_context.width, "height": v.codec_context.height,
            "codec": v.codec_context.name, "profile": v.codec_context.profile,
            "pix_fmt": v.codec_context.pix_fmt,
            "fps_avg": str(v.average_rate), "fps_base": str(v.base_rate) if v.base_rate else None,
            "fps": float(v.average_rate) if v.average_rate else 0.0,
            "frames": frames,
            "duration": float(v.duration * v.time_base) if v.duration else float(c.duration or 0) / 1e6,
            "container_duration": float(c.duration or 0) / 1e6,
            "bit_rate": c.bit_rate,
            "audio": [a.codec_context.name for a in c.streams.audio],
            "format": c.format.name,
        }
    return info
