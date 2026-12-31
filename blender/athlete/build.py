"""Builds the athlete: independent stages run side by side.

    python build.py [--from s1|s2|s3|s4|s5|s6] [--size 4096] [--only Shirt,Shorts] [--no-paint]"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
BL = os.path.join(ROOT, "..", "tools", "blender", "blender.exe"); PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
W = os.path.join(ROOT, "assets", "character", "build")
arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d      # noqa: E731
PARTS = ["Body", "ShinGuards", "Shirt", "Shorts", "Gloves"]
only = arg("--only", ",".join(PARTS)).split(","); size = arg("--size", "4096"); start = int(arg("--from", "s1")[1])


def bl(script, src=None, *a):
    return [BL, "-b"] + ([os.path.join(W, src)] if src else []) + ["--python-exit-code", "3", "--python", os.path.join(HERE, script)] + (["--"] + list(a) if a else [])


def run(name, jobs, limit):
    t = time.time(); todo = list(jobs.items()); live = {}; bad = []
    while todo or live:
        while todo and len(live) < limit:
            k, c = todo.pop(0); f = open(os.path.join(W, "log_%s.txt" % k), "w"); live[k] = subprocess.Popen(c, stdout=f, stderr=subprocess.STDOUT)
        for k in [k for k, p in live.items() if p.poll() is not None]:
            if live.pop(k).returncode:
                bad.append(k)
        time.sleep(0.2)
    print("%s %.0fs %s" % (name, time.time() - t, "FAILED " + ",".join(bad) if bad else "ok"), flush=True)
    for k in bad:
        print("".join(open(os.path.join(W, "log_%s.txt" % k), errors="ignore").readlines()[-15:]))
    if bad:
        sys.exit(1)


if start <= 1: run("s1 body", {"s1": bl("s1_body.py")}, 1)
if start <= 2: run("s2 sculpt", {"s2": bl("s2_sculpt.py", "s1.blend")}, 1)
if start <= 3: run("s3 garments", {k: bl(k + ".py", "s2_low.blend") for k in ("s3_cloth", "s3_gloves", "s3_shin")}, 3)
if start <= 4: run("s4 uv + ao", {"s4_" + k: bl("s4_assemble.py", "s2_low.blend", k) for k in only}, 5)
if start <= 5 and "--no-paint" not in sys.argv: run("s5 paint", {"s5_" + k: [PY, os.path.join(HERE, "s5_paint.py"), k, "--size", size] for k in only}, 5 if int(size) <= 2048 else 2)
if start <= 6: run("s6 rig", {"s6": bl("s6_build.py", "s2_low.blend")}, 1)
