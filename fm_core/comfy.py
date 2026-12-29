"""Fight Motion - ComfyUI integration (optional generative path).

One graph definition produces both
  * the importable workflow JSON for the ComfyUI canvas (UI format 0.4), and
  * the API prompt that fm.py queues over HTTP,
and is validated against the node definitions of the actual installation
(`comfy/node_defs.json`, a snapshot of /object_info) so that every node, input
name, combo value and link type is known to exist there.  Only core nodes are
used - no custom node packs are required.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFS_PATH = os.path.join(ROOT, "comfy", "node_defs.json")
PROMPTS_PATH = os.path.join(ROOT, "comfy", "prompts.json")

WIDGET_TYPES = ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO", "COMFY_DYNAMICCOMBO_V3")
MODELS = {
    "wan22_5b": ("diffusion_models", "wan2.2_ti2v_5B_fp16.safetensors"),
    "wan22_fun_control_5b": ("diffusion_models", "wan2.2_fun_control_5B_bf16.safetensors"),
    "umt5": ("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"),
    "vae22": ("vae", "wan2.2_vae.safetensors"),
}
FUN_CONTROL_URL = ("https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/"
                   "diffusion_models/wan2.2_fun_control_5B_bf16.safetensors")


def load_defs(url=None):
    if url:
        with urllib.request.urlopen(url.rstrip("/") + "/api/object_info", timeout=30) as r:
            return json.load(r)
    with open(DEFS_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_prompts():
    with open(PROMPTS_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- graph
class Out:
    def __init__(self, node, slot):
        self.node, self.slot = node, slot


class Node:
    def __init__(self, graph, nid, class_type, title, inputs, mode):
        self.g, self.id, self.class_type, self.title, self.inputs, self.mode = graph, nid, class_type, title, inputs, mode

    def out(self, slot=0):
        return Out(self, slot)


class Graph:
    def __init__(self, defs, title="Fight Motion"):
        self.defs, self.title, self.nodes, self.notes = defs, title, [], []

    def add(self, class_type, title=None, mode=0, **inputs):
        n = Node(self, len(self.nodes) + 1, class_type, title, inputs, mode)
        self.nodes.append(n)
        return n

    def note(self, text, title="Notes"):
        self.notes.append((title, text))

    # ---- definitions
    def spec(self, class_type):
        d = self.defs[class_type]
        out = []
        for section in ("required", "optional"):
            for name, v in d["input"].get(section, {}).items():
                t = v[0]
                extra = v[1] if len(v) > 1 and isinstance(v[1], dict) else {}
                options = t if isinstance(t, list) else extra.get("options")
                tname = "COMBO" if isinstance(t, list) else t
                out.append({"name": name, "type": tname, "required": section == "required", "extra": extra,
                            "options": options, "widget": tname in WIDGET_TYPES})
        return out

    # ---- validation against the installation
    def validate(self, check_files=True):
        problems = []
        for n in self.nodes:
            if n.class_type not in self.defs:
                problems.append("%s: node type is not available in this ComfyUI" % n.class_type)
                continue
            spec = self.spec(n.class_type)
            names = {s["name"] for s in spec}
            for k in n.inputs:
                if k not in names and k.split(".")[0] not in names:
                    problems.append("%s: unknown input '%s'" % (n.class_type, k))
            for s in spec:
                v = n.inputs.get(s["name"])
                if v is None:
                    if s["required"] and "default" not in s["extra"] and not (s["widget"] and s["options"]):
                        problems.append("%s: required input '%s' is not set" % (n.class_type, s["name"]))
                    continue
                if isinstance(v, Out):
                    src = self.defs[v.node.class_type]["output"][v.slot]
                    want = s["type"]
                    if src != want and want != "*" and src not in str(want).split(","):
                        problems.append("%s.%s expects %s but is linked to %s (%s)" % (n.class_type, s["name"], want, src, v.node.class_type))
                elif s["type"] == "COMBO" and s["options"] and s["name"] not in ("image", "file"):
                    if isinstance(s["options"][0], dict):
                        if v not in [o["key"] for o in s["options"]]:
                            problems.append("%s.%s: '%s' is not an option" % (n.class_type, s["name"], v))
                    elif v not in s["options"]:
                        kind = "MODEL FILE NOT INSTALLED" if str(v).endswith((".safetensors", ".pth", ".pt")) else "not an option"
                        if check_files or kind == "not an option":
                            problems.append("%s.%s: '%s' - %s" % (n.class_type, s["name"], v, kind))
                elif s["type"] == "COMFY_DYNAMICCOMBO_V3":
                    if v not in [o["key"] for o in s["options"]]:
                        problems.append("%s.%s: '%s' is not an option" % (n.class_type, s["name"], v))
        return problems

    # ---- API format
    def to_api(self):
        prompt = {}
        for n in self.nodes:
            if n.mode == 4:           # bypassed nodes are not part of the executed prompt
                continue
            ins = {}
            for k, v in n.inputs.items():
                if v is None:
                    continue
                ins[k] = [str(v.node.id), v.slot] if isinstance(v, Out) else v
            prompt[str(n.id)] = {"class_type": n.class_type, "inputs": ins, "_meta": {"title": n.title or n.class_type}}
        return prompt

    # ---- UI format (importable on the canvas)
    def to_ui(self):
        depth = {}

        def d_of(n):
            if n.id not in depth:
                srcs = [v.node for v in n.inputs.values() if isinstance(v, Out)]
                depth[n.id] = 1 + max([d_of(s) for s in srcs], default=-1)
            return depth[n.id]
        for n in self.nodes:
            d_of(n)
        links, link_id = [], 0
        out_links = {}
        ui_nodes = []
        col_y = {}
        order = sorted(self.nodes, key=lambda n: (depth[n.id], n.id))
        for idx, n in enumerate(order):
            spec = self.spec(n.class_type)
            d = self.defs[n.class_type]
            inputs, widgets = [], []
            last_set_optional = max([i for i, s in enumerate(spec) if s["widget"] and not s["required"] and s["name"] in n.inputs],
                                    default=-1)
            multiline = 0
            for i, s in enumerate(spec):
                v = n.inputs.get(s["name"])
                if isinstance(v, Out):
                    link_id += 1
                    entry = {"name": s["name"], "type": s["type"], "link": link_id}
                    if s["widget"]:
                        entry["widget"] = {"name": s["name"]}
                    links.append([link_id, v.node.id, v.slot, n.id, len(inputs), self.defs[v.node.class_type]["output"][v.slot]])
                    out_links.setdefault((v.node.id, v.slot), []).append(link_id)
                    inputs.append(entry)
                    if not s["widget"]:
                        continue
                    v = None
                elif not s["widget"]:
                    inputs.append({"name": s["name"], "type": s["type"], "link": None})
                    continue
                if not s["required"] and i > last_set_optional:
                    continue
                if v is None:
                    v = s["extra"].get("default")
                    if v is None and s["options"]:
                        o = s["options"][0]
                        v = o["key"] if isinstance(o, dict) else o
                    if v is None:
                        v = "" if s["type"] == "STRING" else 0
                widgets.append(v)
                if s["extra"].get("multiline"):
                    multiline += 1
                if s["type"] == "INT" and s["extra"].get("control_after_generate"):
                    widgets.append("fixed")
                if s["extra"].get("image_upload") or s["extra"].get("video_upload"):
                    widgets.append("image")
                if s["type"] == "COMFY_DYNAMICCOMBO_V3":
                    for k in sorted([k for k in n.inputs if k.startswith(s["name"] + ".")], key=lambda k: k.count(".")):
                        widgets.append(n.inputs[k])
            outs = [{"name": (d.get("output_name") or d["output"])[i], "type": t, "links": None, "slot_index": i}
                    for i, t in enumerate(d["output"])]
            big = n.class_type in ("SaveVideo", "PreviewImage", "LoadImage", "LoadVideo", "SaveImage")
            w = 420 if (multiline or big) else 330
            h = 60 + 26 * (len(inputs) + len(widgets)) + 150 * multiline + (260 if big else 0)
            x = 380 + depth[n.id] * 470
            y = col_y.get(depth[n.id], 60)
            col_y[depth[n.id]] = y + h + 70
            node = {"id": n.id, "type": n.class_type, "pos": [x, y], "size": [w, h], "flags": {}, "order": idx, "mode": n.mode,
                    "inputs": inputs, "outputs": outs,
                    "properties": {"cnr_id": "comfy-core", "Node name for S&R": n.class_type}, "widgets_values": widgets}
            if n.title:
                node["title"] = n.title
            if n.class_type == "CLIPTextEncode":
                node["color"], node["bgcolor"] = ("#322", "#533") if "egative" in (n.title or "") else ("#232", "#353")
            ui_nodes.append(node)
        for node in ui_nodes:
            for o in node["outputs"]:
                ids = out_links.get((node["id"], o["slot_index"]))
                if ids:
                    o["links"] = ids
        nid = len(self.nodes)
        y = 60
        for title, text in self.notes:
            nid += 1
            hgt = 120 + 19 * (text.count("\n") + len(text) // 52)
            ui_nodes.append({"id": nid, "type": "MarkdownNote", "pos": [-110, y], "size": [450, hgt], "flags": {}, "order": 0,
                             "mode": 0, "inputs": [], "outputs": [], "title": title, "properties": {},
                             "widgets_values": [text], "color": "#432", "bgcolor": "#653"})
            y += hgt + 60
        return {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, "fightmotion/" + self.title)), "revision": 0, "last_node_id": nid,
                "last_link_id": link_id, "nodes": ui_nodes, "links": links, "groups": [], "config": {},
                "extra": {"ds": {"scale": 0.6, "offset": [200, 60]}, "fightmotion": self.title}, "version": 0.4}


# --------------------------------------------------------------------------- workflows
def default_params():
    p = load_prompts()
    return {"prompt": p["character"] + " " + p["action_example"], "negative": p["negative"], "width": 640, "height": 352,
            "frames": 41, "steps": 20, "cfg": 5.0, "shift": 8.0, "sampler": "uni_pc", "scheduler": "simple", "seed": 7,
            "fps": 24, "denoise": 0.55, "image": "example.png", "video": "source.mp4", "control_video": "control_pose.mp4",
            "prefix": "video/FightMotion", "out_width": 1920, "out_height": 1080, "out_fps": 30}


def _core(g, c, unet="wan22_5b"):
    model = g.add("UNETLoader", "Load Wan 2.2 model", unet_name=MODELS[unet][1], weight_dtype="default")
    clip = g.add("CLIPLoader", "Load text encoder", clip_name=MODELS["umt5"][1], type="wan", device="default")
    vae = g.add("VAELoader", "Load Wan 2.2 VAE", vae_name=MODELS["vae22"][1])
    pos = g.add("CLIPTextEncode", "Positive prompt (character + action)", text=c["prompt"], clip=clip.out())
    neg = g.add("CLIPTextEncode", "Negative prompt", text=c["negative"], clip=clip.out())
    ms = g.add("ModelSamplingSD3", "Sampling shift", model=model.out(), shift=float(c["shift"]))
    return ms, vae, pos, neg


def _sample_and_save(g, c, ms, vae, pos, neg, latent, denoise=1.0, fps=None, prefix=None, tail_from=None):
    ks = g.add("KSampler", "Sampler", model=ms.out(), seed=int(c["seed"]), steps=int(c["steps"]), cfg=float(c["cfg"]),
               sampler_name=c["sampler"], scheduler=c["scheduler"], positive=pos, negative=neg, latent_image=latent,
               denoise=float(denoise))
    dec = g.add("VAEDecode", "Decode", samples=ks.out(), vae=vae.out())
    images = dec.out()
    if tail_from is not None:
        images = tail_from(dec.out())
    cv = g.add("CreateVideo", "Frames to video", images=images, fps=fps if fps is not None else float(c["fps"]))
    sv = g.add("SaveVideo", "Save MP4", video=cv.out(), filename_prefix=prefix or c["prefix"], format="auto",
               **{"format.codec": "auto"})
    return sv


HARDWARE_NOTE = ("**GTX 1650 / 4 GB reality check** - measured on this PC: 640x352, 41 frames, 30 steps = about 2 hours "
                 "(230-285 s per step).  Keep the size at or below 640x352 and the length at 41 frames; width and height must be "
                 "multiples of 32 and the frame count 4n+1.  The delivery format (1080p, exactly 30 fps, overlays) is produced "
                 "afterwards by `fm` - upscale, frame interpolation and branding are never done by diffusion.")


def build(mode, params=None, defs=None):
    """mode: t2v | i2v | v2v | extend | control | finish | assemble.  Returns a Graph."""
    c = default_params()
    c.update({k: v for k, v in (params or {}).items() if v is not None})
    defs = defs or load_defs()
    g = Graph(defs, "FM_" + mode)
    W, H, L = int(c["width"]), int(c["height"]), int(c["frames"])
    if mode == "finish":
        lv = g.add("LoadVideo", "Clip to finish", file=c["video"])
        comp = g.add("GetVideoComponents", video=lv.out())
        sc = g.add("ImageScale", "Upscale to delivery size (Lanczos)", image=comp.out(0), upscale_method="lanczos",
                   width=int(c["out_width"]), height=int(c["out_height"]), crop="center")
        cv = g.add("CreateVideo", "Frames to video (keeps source fps)", images=sc.out(), fps=comp.out(2), audio=comp.out(1))
        g.add("SaveVideo", "Save MP4", video=cv.out(), filename_prefix=c["prefix"] + "_finished", format="auto", **{"format.codec": "auto"})
        g.note("## Fight Motion - finish (upscale)\n\nLanczos upscale of a generated clip to the delivery size using core "
               "nodes only (no model download).\n\nFrame interpolation to exactly 30 fps and the branding overlays are added by "
               "`fm render` (ffmpeg motion-compensated interpolation on the CPU).  ComfyUI's own `FrameInterpolate` node is "
               "installed but needs the `film_net_fp16.safetensors` model, which is **not** downloaded - ask before adding it.",
               "Finish / upscale")
        return g
    if mode == "assemble":
        a = g.add("LoadVideo", "Scene 1", file=c["video"])
        b = g.add("LoadVideo", "Scene 2", file=c.get("video2") or c["video"])
        ca = g.add("GetVideoComponents", video=a.out())
        cb = g.add("GetVideoComponents", video=b.out())
        ib = g.add("ImageBatch", "Scene 1 + Scene 2", image1=ca.out(0), image2=cb.out(0))
        cv = g.add("CreateVideo", "Frames to video", images=ib.out(), fps=ca.out(2))
        g.add("SaveVideo", "Save MP4", video=cv.out(), filename_prefix=c["prefix"] + "_assembled", format="auto", **{"format.codec": "auto"})
        g.note("## Fight Motion - multi-scene assembly\n\nJoins two clips of the same size into one video.  For more scenes chain "
               "another *ImageBatch*.  `fm render` does this automatically for any number of scenes (lossless concat, exact fps).",
               "Multi-scene")
        return g

    unet = "wan22_fun_control_5b" if mode == "control" else "wan22_5b"
    ms, vae, pos, neg = _core(g, c, unet)
    if mode == "t2v":
        lat = g.add("Wan22ImageToVideoLatent", "Empty video latent", vae=vae.out(), width=W, height=H, length=L, batch_size=1)
        _sample_and_save(g, c, ms, vae, pos.out(), neg.out(), lat.out(), prefix=c["prefix"] + "_t2v")
        g.note("## Fight Motion - Text to Video (Wan 2.2 TI2V 5B)\n\nDescribe the movement in the green prompt.  Keep the fixed "
               "character / arena description at the start of the prompt so every clip shows the same athlete.\n\n" + HARDWARE_NOTE,
               "Text to Video")
    elif mode == "i2v":
        img = g.add("LoadImage", "Character reference image", image=c["image"])
        sc = g.add("ImageScale", "Fit image to video size", image=img.out(0), upscale_method="lanczos", width=W, height=H, crop="center")
        lat = g.add("Wan22ImageToVideoLatent", "Image to video latent", vae=vae.out(), width=W, height=H, length=L, batch_size=1,
                    start_image=sc.out())
        _sample_and_save(g, c, ms, vae, pos.out(), neg.out(), lat.out(), prefix=c["prefix"] + "_i2v")
        g.note("## Fight Motion - Image to Video (character reference)\n\nLoad the image of your character: it becomes the first "
               "frame, which is what keeps identity, equipment and arena consistent.  Describe only the movement in the prompt.\n\n"
               + HARDWARE_NOTE, "Image to Video")
    elif mode == "v2v":
        lv = g.add("LoadVideo", "Source video (e.g. the 3D render)", file=c["video"])
        comp = g.add("GetVideoComponents", video=lv.out())
        cut = g.add("ImageFromBatch", "Take the first N frames (4n+1)", image=comp.out(0), batch_index=0, length=L)
        sc = g.add("ImageScale", "Fit to video size", image=cut.out(), upscale_method="lanczos", width=W, height=H, crop="center")
        enc = g.add("VAEEncode", "Encode source video", pixels=sc.out(), vae=vae.out())
        _sample_and_save(g, c, ms, vae, pos.out(), neg.out(), enc.out(), denoise=c["denoise"], fps=comp.out(2),
                         prefix=c["prefix"] + "_v2v")
        g.note("## Fight Motion - Video to Video (motion transfer by re-rendering)\n\nThe source video supplies the motion; the "
               "sampler re-draws it.  `denoise` on the sampler sets how much changes: 0.35-0.5 keeps the motion and the "
               "character (polish pass over a Fight Motion 3D render), 0.6-0.75 restyles strongly (a filmed athlete becomes the "
               "white humanoid, but identity is less stable).\n\nThe source must have at least `length` frames.\n\n" + HARDWARE_NOTE,
               "Video to Video")
    elif mode == "extend":
        lv = g.add("LoadVideo", "Previous scene", file=c["video"])
        comp = g.add("GetVideoComponents", video=lv.out())
        last = g.add("ImageFromBatch", "Last frame of the previous scene", image=comp.out(0), batch_index=-1, length=1)
        sc = g.add("ImageScale", "Fit to video size", image=last.out(), upscale_method="lanczos", width=W, height=H, crop="center")
        lat = g.add("Wan22ImageToVideoLatent", "Continue from the last frame", vae=vae.out(), width=W, height=H, length=L,
                    batch_size=1, start_image=sc.out())
        prev = g.add("ImageScale", "Previous scene at video size", image=comp.out(0), upscale_method="lanczos", width=W, height=H, crop="center")

        def tail(decoded):
            new = g.add("ImageFromBatch", "Drop the duplicated first frame", image=decoded, batch_index=1, length=L - 1)
            return g.add("ImageBatch", "Previous scene + continuation", image1=prev.out(), image2=new.out()).out()
        _sample_and_save(g, c, ms, vae, pos.out(), neg.out(), lat.out(), fps=comp.out(2), prefix=c["prefix"] + "_extended", tail_from=tail)
        g.note("## Fight Motion - Scene extension\n\nContinues a clip from its last frame and saves previous + new frames as one "
               "video.  Run it again on the result to keep extending; describe the *next* movement in the prompt.\n\n" + HARDWARE_NOTE,
               "Scene extension")
    elif mode == "control":
        img = g.add("LoadImage", "Character reference image", image=c["image"])
        ref = g.add("ImageScale", "Fit reference to video size", image=img.out(0), upscale_method="lanczos", width=W, height=H, crop="center")
        lv = g.add("LoadVideo", "Pose control video (from: fm control)", file=c["control_video"])
        comp = g.add("GetVideoComponents", video=lv.out())
        cs = g.add("ImageScale", "Fit control video to video size", image=comp.out(0), upscale_method="lanczos", width=W, height=H, crop="center")
        fc = g.add("Wan22FunControlToVideo", "Pose-guided conditioning", positive=pos.out(), negative=neg.out(), vae=vae.out(),
                   width=W, height=H, length=L, batch_size=1, ref_image=ref.out(), control_video=cs.out())
        _sample_and_save(g, c, ms, vae, fc.out(0), fc.out(1), fc.out(2), fps=comp.out(2), prefix=c["prefix"] + "_pose")
        g.note("## Fight Motion - Pose-guided motion control (Wan 2.2 Fun Control 5B)\n\n**Needs one extra model that is NOT "
               "installed:** `wan2.2_fun_control_5B_bf16.safetensors` (about 10 GB) into `models/diffusion_models`.\n" + FUN_CONTROL_URL +
               "\n\nInputs: the character image (identity) and a control video whose skeleton drives every frame.  "
               "`fm control PROJECT` writes that control video from the exact 3D motion (OpenPose colours) or as Canny edges.\n\n"
               "All nodes are core nodes of this ComfyUI version.  Expect roughly the same speed as the other Wan 5B workflows "
               "(hours per clip on 4 GB), which is why the 3D engine is the production path on this PC.\n\n" + HARDWARE_NOTE,
               "Pose control")
    else:
        raise ValueError("unknown ComfyUI mode: %s" % mode)
    return g


# --------------------------------------------------------------------------- HTTP client
class Client:
    def __init__(self, url=None):
        from . import project
        self.base = (url or project.load_local()["comfy_url"]).rstrip("/")
        self.url = self.base + "/api"                 # ComfyUI deprecates the unprefixed routes
        self.client_id = uuid.uuid4().hex

    def get(self, path, timeout=30):
        with urllib.request.urlopen(self.url + path, timeout=timeout) as r:
            return json.load(r)

    def post(self, path, payload, timeout=60):
        req = urllib.request.Request(self.url + path, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            raise RuntimeError("ComfyUI rejected the request (%d): %s" % (exc.code, exc.read().decode("utf-8", "replace")[:2000]))

    def alive(self):
        try:
            self.get("/system_stats", timeout=4)
            return True
        except Exception:
            return False

    def upload(self, path):
        """Copy an input file into ComfyUI's input folder (same thing the Load nodes' upload button does)."""
        boundary = "----fm" + uuid.uuid4().hex
        name = os.path.basename(path)
        with open(path, "rb") as fh:
            data = fh.read()
        body = (("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\n"
                 "Content-Type: application/octet-stream\r\n\r\n" % (boundary, name)).encode("utf-8") + data +
                ("\r\n--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--%s--\r\n" % (boundary, boundary)).encode("utf-8"))
        req = urllib.request.Request(self.url + "/upload/image", data=body,
                                     headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
        with urllib.request.urlopen(req, timeout=300) as r:
            res = json.load(r)
        return (res.get("subfolder") + "/" if res.get("subfolder") else "") + res["name"]

    def queue(self, prompt):
        return self.post("/prompt", {"prompt": prompt, "client_id": self.client_id})["prompt_id"]

    def wait(self, prompt_id, log=print, poll=10.0, timeout=24 * 3600):
        t0 = time.time()
        last = 0
        while time.time() - t0 < timeout:
            hist = self.get("/history/" + prompt_id)
            if prompt_id in hist:
                h = hist[prompt_id]
                status = h.get("status", {})
                if status.get("status_str") == "error":
                    raise RuntimeError("ComfyUI job failed: %s" % json.dumps(status.get("messages", []))[-1500:])
                return h
            if time.time() - last > 300:
                q = self.get("/queue")
                log("      ComfyUI: %d running, %d waiting, %d min elapsed" % (len(q.get("queue_running", [])),
                                                                              len(q.get("queue_pending", [])), (time.time() - t0) // 60))
                last = time.time()
            time.sleep(poll)
        raise RuntimeError("Timed out waiting for ComfyUI")

    def download_outputs(self, history, dest):
        saved = []
        for node_out in history.get("outputs", {}).values():
            for items in node_out.values():
                if not isinstance(items, list):
                    continue
                for it in items:
                    if isinstance(it, dict) and it.get("filename"):
                        q = urllib.parse.urlencode({"filename": it["filename"], "subfolder": it.get("subfolder", ""),
                                                    "type": it.get("type", "output")})
                        with urllib.request.urlopen(self.url + "/view?" + q, timeout=600) as r, open(dest, "wb") as fh:
                            fh.write(r.read())
                        saved.append(dest)
                        return saved
        return saved


def generate(c, out_path, log=print):
    """Run one diffusion clip through the user's ComfyUI and fetch the MP4."""
    cl = Client()
    if not cl.alive():
        raise SystemExit("ComfyUI is not running at %s - start it with start-comfyui.bat (it is only needed for the "
                         "diffusion engine; the default 3D engine works without it)." % cl.base)
    params = dict(c)
    for key in ("image", "video", "control_video"):
        if params.get(key) and os.path.exists(str(params[key])):
            params[key] = cl.upload(params[key])
    g = build(params["mode"], params, defs=load_defs(cl.base))
    problems = g.validate()
    if problems:
        raise SystemExit("Workflow is not runnable on this ComfyUI:\n  - " + "\n  - ".join(problems))
    pid = cl.queue(g.to_api())
    log("      queued in ComfyUI as %s" % pid)
    hist = cl.wait(pid, log=log)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if not cl.download_outputs(hist, out_path):
        raise RuntimeError("ComfyUI finished but returned no video")
    return out_path
