"""Developer check of the Kaggle notebook without a GPU.

    python kaggle/dry_run.py --url http://127.0.0.1:8199 --val DIR --inputs DIR

Runs the notebook's own cells against a local ComfyUI started with --cpu whose model folders hold empty
placeholder files. What it proves: the workflow passes ComfyUI's validation for the first and the continued
segment, the input preparation / resume / assembly code runs, and a real job reaches the model loaders.
What it cannot prove: the sampling itself (needs the real models and a 16 GB GPU).
"""
import argparse
import json
import os
import shutil
import sys

import imageio_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_notebook as mk  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://127.0.0.1:8199")
ap.add_argument("--val", required=True, help="folder with the validation server's in/ and out/ directories")
ap.add_argument("--inputs", required=True, help="folder that plays /kaggle/input")
ap.add_argument("--segments", type=int, default=3)
ap.add_argument("--start", type=float, default=1.0)
ap.add_argument("--upscale", action="store_true")
a = ap.parse_args()

work = os.path.join(a.val, "work")
os.makedirs(work, exist_ok=True)
for d in ("fm_seg00", "fm_seg01", "fm_seg02", "fm_sequence", "fm_up"):
    shutil.rmtree(os.path.join(a.val, "out", d), ignore_errors=True)
os.environ.update({"FM_LOCAL_TEST": "1", "FM_BIG": a.val, "FM_WORK": work, "FM_INPUT_ROOT": a.inputs, "FM_COMFY_URL": a.url,
                   "FM_IN_DIR": os.path.join(a.val, "in"), "FM_OUT_DIR": os.path.join(a.val, "out"),
                   "FM_FFMPEG": imageio_ffmpeg.get_ffmpeg_exe(),
                   "FM_UPSCALE_DIR": os.path.join(a.val, "models", "upscale_models")})
ns = {"__name__": "__notebook__"}


def cell(src, label):
    print("\n----- cell: %s" % label)
    exec(compile(src, "<%s>" % label, "exec"), ns)


cell(mk.CONFIG, "settings")
ns.update(SEGMENTS=a.segments, START_SECOND=a.start)
for src, label in ((mk.SETUP, "setup"), (mk.INSTALL, "install"), (mk.DOWNLOAD, "download"), (mk.SERVER, "server"),
                   (mk.GRAPH, "workflow"), (mk.INPUTS, "inputs")):
    cell(src, label)

print("\n----- 1. validation of every segment graph (with and without the pose cache)")
shutil.copyfile(os.path.join(ns["IN_DIR"], ns["POSE_FIRST"]), os.path.join(ns["IN_DIR"], "fm_continue_test.png"))
ids = []
for cache in ("off", "cpu"):
    ns["CACHE_DEVICE"] = cache
    for i in range(ns["N_SEG"]):
        g = ns["build_segment"](i, ns["REF_FILE"], ns["CLIPS"][i], ns["POSE_FIRST"], "fm_continue_test.png" if i else None)
        ids.append((cache, i, ns["queue"](g)))
        print("  accepted: cache=%s segment %d  (%d nodes)" % (cache, i, len(g)))
ns["CACHE_DEVICE"] = "off"
for cache, i, pid in ids:
    try:
        ns["wait"](pid, "cache=%s seg %d" % (cache, i), poll=1, timeout=300)
        print("  UNEXPECTED: finished without models")
    except SystemExit as e:
        print("  stopped as expected ->", str(e)[:90])

print("\n----- 2. plumbing: the same loaders and frame bookkeeping, without the model")
for i in range(ns["N_SEG"]):
    g = {"v": {"class_type": "LoadVideo", "inputs": {"file": ns["CLIPS"][i]}},
         "c": {"class_type": "GetVideoComponents", "inputs": {"video": ["v", 0]}},
         "r": {"class_type": "LoadImage", "inputs": {"image": ns["REF_FILE"]}},
         "rs": {"class_type": "ImageScale", "inputs": {"image": ["r", 0], "upscale_method": "area", "width": ns["WIDTH"],
                                                       "height": ns["HEIGHT"], "crop": "center"}},
         "rsave": {"class_type": "SaveImage", "inputs": {"images": ["rs", 0], "filename_prefix": "fm_ref_check/r"}}}
    src = ["c", 0]
    if i:
        g["d"] = {"class_type": "ImageFromBatch", "inputs": {"image": src, "batch_index": 1, "length": 4096}}
        src = ["d", 0]
    g["s"] = {"class_type": "SaveImage", "inputs": {"images": src, "filename_prefix": "fm_seg%02d/f" % i}}
    files = ns["wait"](ns["queue"](g), "plumbing %d" % i, poll=1, timeout=600)
    seg = [f for f in files if "fm_seg%02d" % i in f.replace("\\", "/")]
    print("  segment %d: %d frames  first=%s" % (i, len(seg), os.path.basename(seg[0])))
    open(os.path.join(ns["OUT_DIR"], "fm_seg%02d" % i, "done.txt"), "w").write("dry run\n")

cell(mk.RUN, "generate (resume path)")
cell(mk.ASSEMBLE, "assemble")
if a.upscale:
    keep = 30                                   # two chunks are enough to prove the loop; the CPU is slow
    for f in sorted(os.listdir(ns["seq"]))[keep:]:
        os.remove(os.path.join(ns["seq"], f))
    ns["all_frames"] = ns["all_frames"][:keep]
    cell(mk.UPSCALE_CELL, "upscale (really runs Real-ESRGAN on the CPU: slow)")
print("\nDRY RUN OK:", json.dumps({"frames": len(ns["all_frames"]), "result": ns["RESULT"], "compare": ns["COMPARE"]}, indent=1))
