"""Reads the baked tracks: feet, slides, jumps, framing, distances between the two athletes."""
import glob, json, math, os, sys
import render
bad = 0
for s, d, f in render.folders():
    for base in (f, f.replace("frames", "bake", 1)):
        p = base + "/track.json"
        if os.path.exists(p): break
    else: print(s["id"], "no track"); continue
    T = json.load(open(p)); line = ""
    for w, r in T["report"].items():
        fr = r["framing"]; flags = []
        if r["min_foot_z"] < -.004: flags.append("FOOT %.3f" % r["min_foot_z"])
        if r["max_planted_slide"] > .006: flags.append("SLIDE %.3f" % r["max_planted_slide"])
        if r["max_joint_jump"] > .13: flags.append("JUMP %.2f %s" % (r["max_joint_jump"], r["max_joint_jump_at"]))
        if r["peak_hand_speed"] > 14: flags.append("HAND %.1f" % r["peak_hand_speed"])
        line += "  %s u %.2f-%.2f v %.2f-%.2f hand %.1f knee>%.0f %s" % (w, fr["min_u"], fr["max_u"], fr["min_v"], fr["max_v"], r["peak_hand_speed"], r["min_knee_deg"], " ".join(flags)); bad += len(flags)
    if len(T["actors"]) == 2:
        a, b = T["actors"]["red"], T["actors"]["blue"]; m = lambda J: [(x + y) / 2 for x, y in zip(J["head"], J["head_top"])]
        g = lambda F, H: min((math.dist(J[h], m(K)), i) for i, (J, K) in enumerate(zip(F, H)) for h in ("fist_l", "fist_r"))
        ff = min((math.dist(J[h], K[k]), i) for i, (J, K) in enumerate(zip(a, b)) for h in ("fist_l", "fist_r") for k in ("fist_l", "fist_r"))
        line += "  | red fist-blue head %.3f @%d, blue fist-red head %.3f @%d, fists %.3f @%d" % (*g(a, b), *g(b, a), *ff)
    print(s["id"], line)
print("flags:", bad)
