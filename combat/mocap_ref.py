"""Measures strike timing on CMU motion capture (mocap.cs.cmu.edu, free for any use, NSF EIA-0196217).
usage: python mocap_ref.py DIR out.json   -> onset / peak / segment order of every strong punch or kick"""
import json, os, sys
import numpy as np

UNIT = 0.056444          # CMU BVH length unit -> metres


def load(path):
    L = open(path, encoding="latin1").read().split("\n")
    J, st, i = [], [], 0
    while not L[i].startswith("MOTION"):
        w = L[i].split()
        if w and w[0] in ("ROOT", "JOINT"):
            J.append({"n": w[1], "p": st[-1] if st else -1}); cur = len(J) - 1
        elif w and w[0] == "End":
            cur = -9
        elif w and w[0] == "{":
            st.append(cur)
        elif w and w[0] == "}":
            st.pop()
        elif w and w[0] == "OFFSET" and st[-1] >= 0:
            J[st[-1]]["o"] = np.array(w[1:4], float)
        elif w and w[0] == "CHANNELS":
            J[st[-1]]["c"] = w[2:]
        i += 1
    dt = float(L[i + 2].split()[-1])
    M = [np.fromstring(x, sep=" ") for x in L[i + 3:] if x.strip()]
    n = len(M[0]); M = np.array([m for m in M if len(m) == n])
    return J, M, dt


def fk(J, M):
    F = len(M); P = np.zeros((F, len(J), 3)); R = np.zeros((F, len(J), 3, 3)); k = 0
    for j, b in enumerate(J):
        r = np.tile(np.eye(3), (F, 1, 1)); t = np.tile(b["o"], (F, 1))
        for ch in b["c"]:
            v = M[:, k]; k += 1
            ax = "XYZ".index(ch[0])
            if ch.endswith("position"):
                t = t.copy(); t[:, ax] = v + (0 if b["p"] < 0 else b["o"][ax])
            else:
                a = np.radians(v); c, s = np.cos(a), np.sin(a); m = np.tile(np.eye(3), (F, 1, 1))
                p, q = (ax + 1) % 3, (ax + 2) % 3
                m[:, p, p] = c; m[:, q, q] = c; m[:, p, q] = -s; m[:, q, p] = s
                r = r @ m
        if b["p"] < 0:
            P[:, j], R[:, j] = t, r
        else:
            P[:, j] = P[:, b["p"]] + np.einsum("fij,fj->fi", R[:, b["p"]], t); R[:, j] = R[:, b["p"]] @ r
    return P * UNIT, R


def smooth(x, n):
    k = np.hanning(n + 2)[1:-1]; k /= k.sum()
    pad = np.pad(x, [(n // 2, n // 2)] + [(0, 0)] * (x.ndim - 1), mode="edge")
    return np.apply_along_axis(lambda a: np.convolve(a, k, "valid"), 0, pad)


def yaw_rate(v, dt):
    a = np.unwrap(np.arctan2(v[:, 0], v[:, 2]))
    return np.degrees(np.gradient(smooth(a, 9), dt))


def main():
    out = {}
    for f in sorted(os.listdir(sys.argv[1])):
        if not f.endswith(".bvh"):
            continue
        J, M, dt = load(os.path.join(sys.argv[1], f))
        if len(M) < 100:
            continue
        P, _ = fk(J, M); ix = {b["n"]: i for i, b in enumerate(J)}
        P = smooth(P[1:], 7)
        g = lambda n: P[:, ix[n]]
        hipv = yaw_rate(g("LeftUpLeg") - g("RightUpLeg"), dt); shv = yaw_rate(g("LeftArm") - g("RightArm"), dt)
        ev = []
        for kind, ends, th in (("punch", ("LeftHand", "RightHand"), 4.5), ("kick", ("LeftFoot", "RightFoot"), 6.0)):
            for e in ends:
                sh = e.replace("Hand", "Arm").replace("Foot", "UpLeg")
                rel = g(e) - g("Hips"); v = np.linalg.norm(np.gradient(g(e) if kind == "kick" else rel, dt, axis=0), axis=1)
                ext = np.linalg.norm(g(e) - g(sh), axis=1); w = int(0.35 / dt)
                for i in range(w, len(v) - w):
                    if v[i] > th and v[i] == v[i - w:i + w].max():
                        on = i
                        while on > 1 and v[on] > 0.2 * v[i]:
                            on -= 1
                        stop = i
                        while stop < len(v) - 2 and v[stop] > 0.3 * v[i]:
                            stop += 1
                        a, b = max(0, i - int(.3 / dt)), i + int(.12 / dt)
                        ev.append(dict(kind=kind, limb=e, t=round(i * dt, 2), peak=round(float(v[i]), 1), rise=round((i - on) * dt, 3),
                                       fall=round((stop - i) * dt, 3), hip_lead=round((i - (a + np.argmax(abs(hipv[a:b])))) * dt, 3),
                                       sh_lead=round((i - (a + np.argmax(abs(shv[a:b])))) * dt, 3), hip_rate=int(abs(hipv[a:b]).max()),
                                       sh_rate=int(abs(shv[a:b]).max()), ext=round(float(ext[on:stop + 1].max() / ext.max()), 2)))
        out[f[:-4]] = ev
        for k in ("punch", "kick"):
            E = [e for e in ev if e["kind"] == k]
            if E:
                m = lambda q: np.round(np.median([e[q] for e in E]), 3)
                print("%-8s %-5s n=%3d peak %.1f (max %.1f) m/s rise %.3f fall %.3f hip lead %.3f shoulder lead %.3f hip %d sh %d deg/s" %
                      (f[:-4], k, len(E), m("peak"), max(e["peak"] for e in E), m("rise"), m("fall"), m("hip_lead"), m("sh_lead"), m("hip_rate"), m("sh_rate")))
    json.dump(out, open(sys.argv[2], "w"), indent=1)


if __name__ == "__main__":
    main()
