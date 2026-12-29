"""Builds kaggle/FightMotion_WanAnimate2.ipynb from the cell sources below.

    python kaggle/make_notebook.py

The notebook runs ComfyUI + Wan Animate 2 (distilled) on a free Kaggle GPU: a character image plus a
driving video (the 3D render made by `fm`) become a video of that character performing the same motion.
Keeping the cells here as plain Python makes them testable: kaggle/dry_run.py executes the same
code against a local ComfyUI in validation mode.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

INTRO = r"""# Fight Motion - AI character video on a free Kaggle GPU

**What it does.** Takes one picture of your character and one *driving video* (the exact technique, rendered
by the Fight Motion 3D engine on your PC) and generates a video of the character performing that motion,
with **Wan Animate 2** running in ComfyUI.

**Before you run it**

1. Right panel -> *Session options*: **Accelerator = GPU T4 x2**, **Internet = On**
   (both need a phone-verified Kaggle account).
2. Right panel -> *Input* -> *Upload* -> *New Dataset*: upload the files from the `kaggle/inputs` folder
   (`reference_character.png` and the driving video). Any dataset name works.
3. First test: press **Run All** and keep the tab open.
   Long videos: **Save Version -> Save & Run All (Commit)** - it runs in the background (up to 12 h) and the
   result appears in the *Output* tab of that version.

Every session downloads about 25 GB of models (a few minutes on Kaggle). Nothing is charged.
"""

CONFIG = r'''# ======================= SETTINGS - change these =======================
REFERENCE_IMAGE = "reference_character.png"   # file name inside the dataset you uploaded
DRIVING_VIDEO   = "fm_test_5punch_drive_s01.mp4"         # file name inside the dataset you uploaded

START_SECOND = 9.0     # where to start inside the driving video
SEGMENTS     = 2       # 1 segment = 81 frames (2.7 s at 30 fps). 0 = everything from START_SECOND to the end

WIDTH, HEIGHT = 480, 848   # multiples of 16. 480x848 = 9:16. Larger is slower and may not fit a T4.
STEPS = 10                 # the distilled model is made for 10 steps
SEED  = 7                  # same seed + same inputs = same video

# Describe the LOOK only (no motion words). First the character, then the background.
CHARACTER_PROMPT = (
    "Character appearance description: A muscular athletic faceless mannequin fighter, smooth featureless "
    "matte white head without a face, matte white skin with sculpted, clearly defined muscles, wearing a "
    "tight black short-sleeve compression shirt with a small white and red logo on the chest and thin red "
    "slash graphics, loose black MMA shorts with red slash graphics near the hem, black open-finger MMA "
    "gloves with a red cuff trim, black padded shin guards with thin red piping and an instep pad, bare toes "
    "and heels. Full body from head to toe.\n"
    "Background description: a premium dark MMA gym at night, a black octagon cage with a red canvas behind "
    "the athlete, glossy black floor with soft red reflections, red neon light strips on the ceiling, "
    "cinematic lighting, light haze."
)
# Describe the MOTION of the driving video.
MOTION_PROMPT = ("An athlete in a boxing stance throwing fast, precise punches: jab, uppercut, hook, cross "
                 "and a body shot, then returning to guard. The camera is almost still.")

UPSCALE = True         # also write a 2x version (960x1696) with Real-ESRGAN: much cleaner than a plain resize

CACHE_DEVICE = "off"   # "off" = safest. "cpu" roughly halves the time but needs ~6 GB more RAM; "gpu" only if it fits
CACHE_DTYPE  = "int8"  # used when the cache is on: "default", "int8" or "int4" (smaller = less RAM)
COMFY_REF    = "v0.50.0"   # ComfyUI version this notebook was written for; "master" = newest
EXTRA_COMFY_ARGS = []      # e.g. ["--lowvram"] if you see out-of-memory errors
'''

SETUP = r'''import glob, json, os, shutil, subprocess, sys, time, urllib.error, urllib.request, uuid

LOCAL = os.environ.get("FM_LOCAL_TEST") == "1"      # developer dry run on a PC; always False on Kaggle


def free_gb(path):
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return -1.0


if LOCAL:
    BIG, WORK, INPUT_ROOT = os.environ["FM_BIG"], os.environ["FM_WORK"], os.environ["FM_INPUT_ROOT"]
    COMFY_URL = os.environ["FM_COMFY_URL"]
else:
    WORK, INPUT_ROOT = "/kaggle/working", "/kaggle/input"
    candidates = ["/kaggle/temp", "/tmp"]           # never /kaggle/working: it is limited to 20 GB and is saved as output
    for p in candidates:
        os.makedirs(p, exist_ok=True)
    BIG = max(candidates, key=free_gb)               # models need ~25 GB: use the scratch disk with the most room
    COMFY_URL = "http://127.0.0.1:8188"
    print("disks:", {p: "%.0f GB free" % free_gb(p) for p in candidates}, "-> using", BIG)
    if free_gb(BIG) < 32:
        print("WARNING: less than 32 GB free; the model download may not fit.")
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True)
    print("GPU:", gpu.stdout.strip() or "NONE")
    if not gpu.stdout.strip():
        raise SystemExit("No GPU. Set Accelerator = GPU T4 x2 in the session options and run again.")

COMFY  = os.path.join(BIG, "ComfyUI")
IN_DIR = os.environ.get("FM_IN_DIR") or os.path.join(BIG, "fm_input")
OUT_DIR = os.environ.get("FM_OUT_DIR") or os.path.join(BIG, "fm_output")
for d in (IN_DIR, OUT_DIR, WORK):
    os.makedirs(d, exist_ok=True)

MODELS = {   # file inside the Hugging Face repo (= folder below ComfyUI/models)  ->  size in bytes
    "diffusion_models/wan_animate_2_distill_int8_convrot.safetensors": 16653175528,
    "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors": 6735906897,
    "clip_vision/clip_vision_h.safetensors": 1264219396,
    "vae/Wan2_1_VAE_bf16.safetensors": 253806278,
}
UPSCALE_MODEL = ("RealESRGAN_x2plus.pth", "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth")
UPSCALE_DIR = os.environ.get("FM_UPSCALE_DIR") or os.path.join(COMFY, "models", "upscale_models")
HF_REPO = "Comfy-Org/Wan-Animate-2"


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "imageio-ffmpeg"], check=True)
        import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


FF = os.environ.get("FM_FFMPEG") or ffmpeg_exe()
print("ready. work folder:", WORK, "| ffmpeg:", FF)
'''

INSTALL = r'''# ---------------- ComfyUI ----------------
if not LOCAL:
    if not os.path.isdir(os.path.join(COMFY, ".git")):
        subprocess.run(["git", "clone", "--quiet", "https://github.com/comfyanonymous/ComfyUI", COMFY], check=True)
    r = subprocess.run(["git", "-C", COMFY, "checkout", "--quiet", COMFY_REF], capture_output=True, text=True)
    if r.returncode != 0:
        print("version %s not found (%s) - staying on the newest version" % (COMFY_REF, r.stderr.strip()[:120]))
    print("ComfyUI at", subprocess.run(["git", "-C", COMFY, "describe", "--tags", "--always"],
                                       capture_output=True, text=True).stdout.strip())
    t0 = time.time()
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", os.path.join(COMFY, "requirements.txt")],
                       capture_output=True, text=True)
    print("requirements installed in %.0f s" % (time.time() - t0))
    if r.returncode != 0:
        print(r.stdout[-1500:], r.stderr[-3000:])
        raise SystemExit("pip install failed - see the messages above")
'''

DOWNLOAD = r'''# ---------------- models (about 25 GB, downloaded once per session) ----------------
if not LOCAL:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "huggingface_hub"], check=True)
        from huggingface_hub import hf_hub_download
    models_dir = os.path.join(COMFY, "models")
    for rel, size in MODELS.items():
        dest = os.path.join(models_dir, rel)
        if os.path.exists(dest) and os.path.getsize(dest) == size:
            print("have    ", rel)
            continue
        t0 = time.time()
        hf_hub_download(repo_id=HF_REPO, filename=rel, local_dir=models_dir)
        print("fetched  %-70s %5.1f GB in %4.0f s" % (rel, os.path.getsize(dest) / 1e9, time.time() - t0))
        if os.path.getsize(dest) != size:
            print("  note: the size differs from the one this notebook was written for (%d bytes) - the file was updated" % size)
    print("free space left: %.0f GB" % free_gb(BIG))
'''

SERVER = r'''# ---------------- start ComfyUI in the background ----------------
def api(path, payload=None, timeout=60):
    """GET (payload None) or POST JSON to the ComfyUI server; returns parsed JSON."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(COMFY_URL + "/api" + path, data=data,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else {}


def server_alive():
    try:
        api("/system_stats", timeout=5)
        return True
    except Exception:
        return False


SERVER_LOG = os.path.join(WORK, "comfyui_server.log")
if not LOCAL and not server_alive():
    cmd = [sys.executable, os.path.join(COMFY, "main.py"), "--listen", "127.0.0.1", "--port", "8188",
           "--disable-auto-launch", "--input-directory", IN_DIR, "--output-directory", OUT_DIR] + list(EXTRA_COMFY_ARGS)
    server = subprocess.Popen(cmd, stdout=open(SERVER_LOG, "w"), stderr=subprocess.STDOUT, cwd=COMFY)
    for _ in range(180):
        if server_alive():
            break
        if server.poll() is not None:
            print(open(SERVER_LOG).read()[-4000:])
            raise SystemExit("ComfyUI stopped while starting - see the log above")
        time.sleep(2)
if not server_alive():
    raise SystemExit("ComfyUI is not answering on %s" % COMFY_URL)
stats = api("/system_stats")
print("ComfyUI", stats.get("system", {}).get("comfyui_version"), "| devices:",
      [(d.get("name"), "%.1f GB" % (d.get("vram_total", 0) / 1e9)) for d in stats.get("devices", [])])
'''

GRAPH = r'''# ---------------- the workflow (same structure as ComfyUI's official "Wan Animate 2 distilled" template) ----------------
NEGATIVE_PROMPT = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，"
                   "丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，"
                   "静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")
SEG_LEN = 81   # frames generated per segment; consecutive segments share one frame


def build_segment(index, ref_file, clip_file, pose_first_file, continue_file=None):
    """One 81-frame segment. clip_file holds exactly the driving frames of this segment; for a continued
    segment its first frame is the last frame of the segment before (the node re-reads that one frame)."""
    g = {}

    def add(nid, class_type, **inputs):
        g[nid] = {"class_type": class_type, "inputs": inputs}
        return [nid, 0]

    unet = add("unet", "UNETLoader", unet_name="wan_animate_2_distill_int8_convrot.safetensors", weight_dtype="default")
    clip = add("clip", "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default")
    clipv = add("clip_vision", "CLIPVisionLoader", clip_name="clip_vision_h.safetensors")
    vae = add("vae", "VAELoader", vae_name="Wan2_1_VAE_bf16.safetensors")

    ref = add("ref_image", "LoadImage", image=ref_file)
    ref = add("ref_scaled", "ImageScale", image=ref, upscale_method="area", width=WIDTH, height=HEIGHT, crop="center")
    add("video", "LoadVideo", file=clip_file)
    pose = add("video_parts", "GetVideoComponents", video=["video", 0])
    pose_first = add("pose_first", "LoadImage", image=pose_first_file)

    cv_ref = add("cv_ref", "CLIPVisionEncode", clip_vision=clipv, image=ref, crop="none")
    cv_pose = add("cv_pose", "CLIPVisionEncode", clip_vision=clipv, image=pose_first, crop="none")
    positive = add("positive", "CLIPTextEncode", clip=clip, text=CHARACTER_PROMPT)
    negative = add("negative", "CLIPTextEncode", clip=clip, text=NEGATIVE_PROMPT)
    pose_text = add("pose_text", "CLIPTextEncode", clip=clip, text=MOTION_PROMPT)

    model = unet
    if CACHE_DEVICE in ("cpu", "gpu"):
        model = add("pose_cache", "WanAnimate2Cache", model=model, device=CACHE_DEVICE, dtype=CACHE_DTYPE)
    shifted = add("shift", "ModelSamplingSD3", model=model, shift=5.0)
    sigmas = add("sigmas", "BasicScheduler", model=model, scheduler="simple", steps=STEPS, denoise=1.0)
    sampler = add("sampler", "KSamplerSelect", sampler_name="lcm")

    animate = dict(positive=positive, negative=negative, vae=vae, width=WIDTH, height=HEIGHT, length=SEG_LEN,
                   batch_size=1, video_frame_offset=0 if index == 0 else 1, pose_strength=1.0,
                   pose_start_percent=0.0, pose_end_percent=1.0, reference_image_strength=1.0,
                   reference_image=ref, pose_video=pose, clip_vision_output=cv_ref, positive_pose=pose_text,
                   clip_vision_output_pose=cv_pose)
    if index > 0:
        animate["continue_motion"] = add("previous_last_frame", "LoadImage", image=continue_file)
    add("animate", "WanAnimate2ToVideo", **animate)

    add("sample", "SamplerCustom", model=shifted, add_noise=True, noise_seed=SEED + index, cfg=1.0,
        positive=["animate", 0], negative=["animate", 1], sampler=sampler, sigmas=sigmas, latent_image=["animate", 2])
    add("trim", "TrimVideoLatent", samples=["sample", 0], trim_amount=["animate", 3])
    frames = add("decode", "VAEDecode", samples=["trim", 0], vae=vae)
    if index > 0:      # the first frame repeats the previous segment's last frame
        frames = add("drop_overlap", "ImageFromBatch", image=frames, batch_index=1, length=4096)
    add("save", "SaveImage", images=frames, filename_prefix="fm_seg%02d/f" % index)
    return g


def check_nodes(graph):
    """Compares the workflow with what this ComfyUI really offers, so a version mismatch is reported
    in plain words before any GPU time is spent."""
    problems = []
    for nid, node in graph.items():
        try:
            info = api("/object_info/" + node["class_type"]).get(node["class_type"])
        except Exception:
            info = None
        if not info:
            problems.append("node type %s is missing in this ComfyUI (try COMFY_REF = 'master')" % node["class_type"])
            continue
        required, optional = info["input"].get("required", {}), info["input"].get("optional", {})
        for name in required:
            if name not in node["inputs"]:
                problems.append("%s (%s): required input '%s' is not set" % (nid, node["class_type"], name))
        for name, value in node["inputs"].items():
            spec = required.get(name) or optional.get(name)
            if spec is None:
                problems.append("%s (%s): unknown input '%s'" % (nid, node["class_type"], name))
                continue
            options = spec[0] if isinstance(spec[0], list) else None          # older servers: the list itself
            if spec[0] == "COMBO" and len(spec) > 1:
                options = spec[1].get("options")
            if options is None or isinstance(value, list) or name in ("image", "file"):
                continue                                                      # links and uploaded files
            if value not in options:
                what = "model file is missing in ComfyUI/models" if name.endswith("_name") else "is not a valid value"
                problems.append("%s (%s): %s = '%s' %s (have: %s)" % (nid, node["class_type"], name, value, what, options[:8]))
    return problems


def queue(graph):
    try:
        return api("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})["prompt_id"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.dumps(json.loads(body), indent=1, ensure_ascii=False)
        except ValueError:
            pass
        raise SystemExit("ComfyUI rejected the workflow:\n" + body[:6000])


def log_tail(chars=3000):
    try:
        return open(SERVER_LOG, errors="replace").read()[-chars:]
    except OSError:
        return ""


def wait(prompt_id, label, poll=15, timeout=6 * 3600):
    """Waits for one job; returns the list of saved image files (in order) or stops with the error."""
    t0, last, misses = time.time(), "", 0
    while time.time() - t0 < timeout:
        try:
            hist = api("/history/" + prompt_id).get(prompt_id)
            misses = 0
        except Exception:
            misses += 1
            if misses >= 4:
                print(log_tail())
                raise SystemExit("ComfyUI stopped answering during %s - most likely it ran out of memory. "
                                 "Set CACHE_DEVICE = 'off', lower WIDTH/HEIGHT, or add '--lowvram' to "
                                 "EXTRA_COMFY_ARGS, then restart the session." % label)
            time.sleep(poll)
            continue
        status = (hist or {}).get("status", {})
        if status.get("completed") or status.get("status_str") == "error":
            if status.get("status_str") != "success":
                for kind, msg in status.get("messages", []):
                    if kind == "execution_error":
                        print("FAILED in node %s (%s): %s" % (msg.get("node_id"), msg.get("node_type"), msg.get("exception_message")))
                        print("".join(msg.get("traceback", []))[-3000:])
                raise SystemExit("%s failed after %.0f s" % (label, time.time() - t0))
            files = []
            for out in hist.get("outputs", {}).values():
                for im in out.get("images", []):
                    if im.get("type") == "output":
                        files.append(os.path.join(OUT_DIR, im.get("subfolder", ""), im["filename"]))
            return sorted(files)
        lines = [l for l in log_tail(600).replace("\r", "\n").splitlines() if l.strip()]
        tail = lines[-1][-110:] if lines else ""
        if tail != last:
            print("  %s  %5.0f s  %s" % (label, time.time() - t0, tail))
            last = tail
        time.sleep(poll)
    raise SystemExit("%s: no result after %d s" % (label, timeout))


print("workflow code loaded")
'''

INPUTS = r'''# ---------------- inputs and plan ----------------
import cv2


def find_input(name):
    hits = sorted(glob.glob(os.path.join(INPUT_ROOT, "**", name), recursive=True))
    if not hits:
        have = [os.path.relpath(p, INPUT_ROOT) for p in glob.glob(os.path.join(INPUT_ROOT, "**", "*.*"), recursive=True)][:40]
        raise SystemExit("'%s' was not found in your uploaded dataset. Files found: %s" % (name, have))
    return hits[0]


def fit(im):
    """Scale to cover WIDTH x HEIGHT, then crop the centre (same rule as the workflow uses)."""
    h, w = im.shape[:2]
    k = max(WIDTH / w, HEIGHT / h)
    nw, nh = max(WIDTH, int(round(w * k))), max(HEIGHT, int(round(h * k)))
    im = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    x, y = (nw - WIDTH) // 2, (nh - HEIGHT) // 2
    return im[y:y + HEIGHT, x:x + WIDTH]


def write_clip(frames, path, fps):
    p = subprocess.Popen([FF, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", "%dx%d" % (WIDTH, HEIGHT), "-r", "%.6f" % fps, "-i", "-", "-an", "-c:v", "libx264",
                          "-preset", "fast", "-crf", "10", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("ffmpeg could not write " + path)


if WIDTH % 16 or HEIGHT % 16:
    raise SystemExit("WIDTH and HEIGHT must be multiples of 16")
ref_src, drive_src = find_input(REFERENCE_IMAGE), find_input(DRIVING_VIDEO)
ref_img = cv2.imread(ref_src, cv2.IMREAD_COLOR)
if ref_img is None:
    raise SystemExit("could not read the reference image " + ref_src)
REF_FILE = "fm_reference.png"
cv2.imwrite(os.path.join(IN_DIR, REF_FILE), ref_img)

cap = cv2.VideoCapture(drive_src)
FPS = cap.get(cv2.CAP_PROP_FPS) or 30.0
dw, dh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
FIRST = max(0, int(round(START_SECOND * FPS)))
want = None if SEGMENTS in (0, None) else SEG_LEN + (SEG_LEN - 1) * (int(SEGMENTS) - 1)
drive, n = [], 0
while want is None or len(drive) < want:      # read in order: exact frame positions with every codec
    if not cap.grab():
        break
    if n >= FIRST:
        ok, im = cap.retrieve()
        if not ok:
            break
        drive.append(fit(im))
    n += 1
cap.release()
if len(drive) < 2:
    raise SystemExit("START_SECOND = %s is beyond the end of the driving video (%d frames at %.2f fps)" % (START_SECOND, n, FPS))

FRAMES_OUT = len(drive)
N_SEG = 1 if FRAMES_OUT <= SEG_LEN else 1 + -(-(FRAMES_OUT - SEG_LEN) // (SEG_LEN - 1))
POSE_FIRST = "fm_pose_first.png"
cv2.imwrite(os.path.join(IN_DIR, POSE_FIRST), drive[0])
CLIPS = []
for k in range(N_SEG):                         # segment k starts on the last frame of segment k-1
    a = (SEG_LEN - 1) * k
    CLIPS.append("fm_drive_seg%02d.mp4" % k)
    write_clip(drive[a:a + SEG_LEN], os.path.join(IN_DIR, CLIPS[-1]), FPS)
DRIVE_FIT = os.path.join(OUT_DIR, "fm_drive_fit.mp4")
write_clip(drive, DRIVE_FIT, FPS)
del drive

print("reference image: %dx%d" % (ref_img.shape[1], ref_img.shape[0]))
print("driving video:   %dx%d, %.3f fps" % (dw, dh, FPS))
print("plan: start at frame %d, %d segment(s) -> %d frames = %.2f s of video at %dx%d" %
      (FIRST, N_SEG, FRAMES_OUT, FRAMES_OUT / FPS, WIDTH, HEIGHT))

problems = check_nodes(build_segment(1, REF_FILE, CLIPS[0], POSE_FIRST, REF_FILE))
if problems:
    raise SystemExit("This ComfyUI does not match the workflow:\n  " + "\n  ".join(problems))
print("workflow matches this ComfyUI")
'''

RUN = r'''# ---------------- generate ----------------
segment_files, timings = [], []
for i in range(N_SEG):
    seg_dir = os.path.join(OUT_DIR, "fm_seg%02d" % i)
    expect = SEG_LEN if i == 0 else SEG_LEN - 1
    done = sorted(glob.glob(os.path.join(seg_dir, "f_*.png")))
    if len(done) == expect and os.path.exists(os.path.join(seg_dir, "done.txt")):
        print("segment %d/%d already rendered" % (i + 1, N_SEG))     # finished in an earlier run of this cell
        segment_files.append(done)
        continue
    for f in done:                               # half-finished leftovers would shift the numbering
        os.remove(f)
    cont = None
    if i > 0:
        cont = "fm_continue_%02d.png" % i
        shutil.copyfile(segment_files[-1][-1], os.path.join(IN_DIR, cont))
    t0 = time.time()
    pid = queue(build_segment(i, REF_FILE, CLIPS[i], POSE_FIRST, cont))
    files = wait(pid, "segment %d/%d" % (i + 1, N_SEG))
    timings.append(time.time() - t0)
    if len(files) != expect:
        raise SystemExit("segment %d returned %d frames, expected %d" % (i + 1, len(files), expect))
    open(os.path.join(seg_dir, "done.txt"), "w").write("%d frames, seed %d\n" % (len(files), SEED + i))
    segment_files.append(files)
    rest = timings[1:] or timings                # the first segment also loads the models
    print("segment %d/%d done in %.1f min   (about %.0f min left)" %
          (i + 1, N_SEG, timings[-1] / 60, (N_SEG - i - 1) * sum(rest) / len(rest) / 60))
all_frames = [f for seg in segment_files for f in seg][:FRAMES_OUT]
print("frames ready:", len(all_frames))
'''

ASSEMBLE = r'''# ---------------- assemble the MP4 ----------------
seq = os.path.join(OUT_DIR, "fm_sequence")
shutil.rmtree(seq, ignore_errors=True)
os.makedirs(seq)
for k, f in enumerate(all_frames):
    shutil.copyfile(f, os.path.join(seq, "%05d.png" % k))

name = os.path.splitext(os.path.basename(DRIVING_VIDEO))[0]
RESULT = os.path.join(WORK, "fm_ai_%s_%dx%d_%df.mp4" % (name, WIDTH, HEIGHT, len(all_frames)))
subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-framerate", "%.6f" % FPS, "-i", os.path.join(seq, "%05d.png"),
                "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", RESULT], check=True)
json.dump({"driving_video": DRIVING_VIDEO, "reference_image": REFERENCE_IMAGE, "start_second": START_SECOND,
           "first_frame": FIRST, "frames": len(all_frames), "fps": FPS, "width": WIDTH, "height": HEIGHT, "steps": STEPS,
           "seed": SEED, "segments": N_SEG, "character_prompt": CHARACTER_PROMPT, "motion_prompt": MOTION_PROMPT},
          open(os.path.splitext(RESULT)[0] + ".json", "w"), indent=1)
print("RESULT:", RESULT, "%.1f MB" % (os.path.getsize(RESULT) / 1e6))

COMPARE = os.path.join(WORK, "fm_ai_%s_compare.mp4" % name)
try:    # driving video on the left, result on the right
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-i", DRIVE_FIT, "-i", RESULT, "-filter_complex",
                    "[0:v]setsar=1[a];[1:v]setsar=1[b];[a][b]hstack=inputs=2:shortest=1",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", COMPARE], check=True)
    print("COMPARISON:", COMPARE)
except Exception as e:
    print("comparison video skipped:", e)

try:
    from IPython.display import Video, display
    display(Video(COMPARE if os.path.exists(COMPARE) else RESULT, embed=True, height=520))
except Exception:
    pass
'''

UPSCALE_CELL = r'''# ---------------- optional: 2x upscale with Real-ESRGAN (the 480p result above is already saved) ----------------
BEST = RESULT
if UPSCALE:
    try:
        os.makedirs(UPSCALE_DIR, exist_ok=True)
        up_file = os.path.join(UPSCALE_DIR, UPSCALE_MODEL[0])
        if not os.path.exists(up_file):
            urllib.request.urlretrieve(UPSCALE_MODEL[1], up_file + ".part")
            os.replace(up_file + ".part", up_file)
        src_name = "fm_result_for_upscale.mp4"       # near-lossless copy that ComfyUI can read back
        subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-framerate", "%.6f" % FPS, "-i", os.path.join(seq, "%05d.png"),
                        "-c:v", "libx264", "-preset", "fast", "-crf", "4", "-pix_fmt", "yuv444p", os.path.join(IN_DIR, src_name)], check=True)
        up_dir = os.path.join(OUT_DIR, "fm_up")
        shutil.rmtree(up_dir, ignore_errors=True)
        CHUNK, up_files, t0 = 24, [], time.time()
        for c, start in enumerate(range(0, len(all_frames), CHUNK)):
            g = {"video": {"class_type": "LoadVideo", "inputs": {"file": src_name}},
                 "parts": {"class_type": "GetVideoComponents", "inputs": {"video": ["video", 0]}},
                 "chunk": {"class_type": "ImageFromBatch", "inputs": {"image": ["parts", 0], "batch_index": start, "length": CHUNK}},
                 "model": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALE_MODEL[0]}},
                 "up": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["model", 0], "image": ["chunk", 0]}},
                 "save": {"class_type": "SaveImage", "inputs": {"images": ["up", 0], "filename_prefix": "fm_up/c%04d" % c}}}
            if c == 0:
                bad = check_nodes(g)
                if bad:
                    raise RuntimeError("; ".join(bad))
            up_files += wait(queue(g), "upscale %d/%d" % (c + 1, -(-len(all_frames) // CHUNK)), poll=3)
        if len(up_files) != len(all_frames):
            raise RuntimeError("got %d upscaled frames for %d frames" % (len(up_files), len(all_frames)))
        seq2 = os.path.join(OUT_DIR, "fm_sequence_2x")
        shutil.rmtree(seq2, ignore_errors=True)
        os.makedirs(seq2)
        for k, f in enumerate(up_files):
            shutil.copyfile(f, os.path.join(seq2, "%05d.png" % k))
        uh, uw = cv2.imread(up_files[0]).shape[:2]
        BEST = os.path.join(WORK, "fm_ai_%s_%dx%d_%df.mp4" % (name, uw, uh, len(up_files)))
        subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", "-framerate", "%.6f" % FPS, "-i", os.path.join(seq2, "%05d.png"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", BEST], check=True)
        shutil.copyfile(os.path.splitext(RESULT)[0] + ".json", os.path.splitext(BEST)[0] + ".json")
        print("UPSCALED RESULT: %s  %dx%d  %.1f MB  (%.0f s)" % (BEST, uw, uh, os.path.getsize(BEST) / 1e6, time.time() - t0))
    except (Exception, SystemExit) as e:
        BEST = RESULT
        print("The 2x upscale did not work (%s). Use the 480p result - `fm adopt` upscales it on your PC." % str(e)[:300])
print("\nDownload this file from the Output panel:", os.path.basename(BEST))
'''

OUTRO = r"""## Next step (on your PC)

Download the MP4 named in the last line above **and the `.json` file with the same name** from the
**Output** panel (right side, `/kaggle/working`) and keep them in one folder. Then hand the clip to the
Fight Motion pipeline: it scales it to 1080x1920 at exactly 30 fps, adds the branded graphics in sync with
the technique timeline and runs the quality checks.

```
fm adopt PROJECT --clip path\to\fm_ai_fm_test_5punch_drive_s01_960x1696_161f.mp4
```

Happy with the look? Set `START_SECOND = 0` and `SEGMENTS = 0` in the first cell and use
**Save Version -> Save & Run All (Commit)** to generate the whole video in the background.
"""


def cell(kind, src):
    lines = src.strip("\n").split("\n")
    body = [l + "\n" for l in lines[:-1]] + [lines[-1]]
    if kind == "markdown":
        return {"cell_type": "markdown", "metadata": {}, "source": body}
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": body}


CODE_CELLS = [CONFIG, SETUP, INSTALL, DOWNLOAD, SERVER, GRAPH, INPUTS, RUN, ASSEMBLE, UPSCALE_CELL]


def build():
    nb = {"cells": [cell("markdown", INTRO)] + [cell("code", c) for c in CODE_CELLS] + [cell("markdown", OUTRO)],
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"},
                       "kaggle": {"accelerator": "nvidiaTeslaT4", "isGpuEnabled": True, "isInternetEnabled": True,
                                  "language": "python", "sourceType": "notebook"}},
          "nbformat": 4, "nbformat_minor": 5}
    out = os.path.join(HERE, "FightMotion_WanAnimate2.ipynb")
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(nb, fh, indent=1, ensure_ascii=False)
    return out


if __name__ == "__main__":
    print("written:", build())
