"""Three vertical promo clips (1080 x 1920, 30 fps) cut from the rendered episode.
  .venv-tts python promo.py voice        extra narration lines -> build/voice_promo.json
  python promo.py still OUT.jpg          contact sheet            python promo.py make 1|2|3
Each clip: cold open (new line), episode passages with their own voice and effects, closing line. Text sits inside the
area that Instagram, Facebook and TikTok keep free of buttons (top 200, bottom 400, right 130 pixels)."""
import json, math, os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import script
B = os.path.join(HERE, "build"); SR = 48000; VW, VH = 1080, 1920
CTA = "Want the full lesson? | From Zero to Boxer, |0.05| on Fight Motion."
# name, title rows (white, red), opening line, picture time of the opening, episode passages, music start
CLIPS = {
    1: ("Stance_Push_Test", ("ONE PUSH.", "ARE YOU STABLE?"), "This is why beginners lose their balance.", 67.35, [(63.3, 74.7)], 105.0),
    2: ("Guard_Same_Punch", ("SAME PUNCH.", "TWO GUARDS."), "Drop your hands, | and this happens.", 141.3, [(138.9, 155.8)], 130.0),
    3: ("Cross_Power", ("POWER COMES", "FROM THE FLOOR"), "Your cross doesn't start in your arm.", 207.3, [(186.9, 197.4), (204.85, 210.75)], 190.0),
}


def voice_lines():
    import voice
    keep = script.L[:]; script.L[:] = []
    for k, c in CLIPS.items(): script.line("x%d" % k, 0.0, c[2], 1.05)
    script.line("cta", 0.0, CTA, 1.03)
    main_json = os.path.join(B, "voice.json"); backup = open(main_json).read()
    try: voice.main(); d = open(main_json).read()
    finally: open(main_json, "w").write(backup); script.L[:] = keep
    open(os.path.join(B, "voice_promo.json"), "w").write(d)


def plan(k):
    """[(clip time, length, episode picture time, episode audio time or None, line or None)] and total length"""
    vo = {l["id"]: l for l in json.load(open(os.path.join(B, "voice_promo.json")))["lines"]}; c = CLIPS[k]
    seg, t = [], 0.0; d = round(vo["x%d" % k]["t1"] + .30, 1); seg.append((t, d, c[3], None, vo["x%d" % k])); t += d
    for a, b in c[4]: seg.append((t, b - a, a, a, None)); t += b - a
    d = round(vo["cta"]["t1"] + .7, 1); seg.append((t, d, 290.6, None, vo["cta"])); t += d
    return seg, round(round(t * 30) / 30, 4)


def audio(k):
    import soundfile as sf
    seg, D = plan(k); n = int(round(D * SR)); st = {x: sf.read(os.path.join(HERE, "output", "audio", x + ".wav"))[0] for x in ("voice", "music", "effects")}
    v, e = np.zeros((n + SR, 2)), np.zeros((n + SR, 2)); f = int(.02 * SR); env = lambda m: np.minimum(1, np.minimum(np.arange(m), np.arange(m)[::-1]) / f)[:, None]
    ref = st["voice"]; ref = np.sqrt((ref[np.abs(ref).max(1) > .02] ** 2).mean()); talk = np.zeros(n)
    for t, d, pic, au, line in seg:
        i, m = int(t * SR), int(d * SR)
        if au is not None:
            for dst, x in ((v, "voice"), (e, "effects")): j = int(au * SR); dst[i:i + m] += st[x][j:j + m] * env(m)
            lines = [(l["t0"] - au + t, l["t1"] - au + t) for l in json.load(open(B + "/voice.json"))["lines"] if au <= l["t0"] < au + d]
        else:
            import audio as A
            for u in line["units"]:
                a, sr = sf.read(os.path.join(B, "voice", u["wav"] + ".wav")); up = np.interp(np.arange(2 * len(a)) / 2, np.arange(len(a)), a); up = A.filt(up, 80, 11000, 3); up = up + .32 * A.filt(up, 2400, 6000, 1) + .16 * A.filt(up, 90, 190, 1); up = A.comp(up * .1 / np.sqrt((up[np.abs(up) > .01] ** 2).mean()))
                up *= ref / np.sqrt((up[np.abs(up) > .02] ** 2).mean()); j = i + int((u["t0"] + .08) * SR); v[j:j + len(up)] += up[:, None]
            lines = [(t + .08, t + line["t1"])]
        for a, b in lines: talk[int(max(0, a - .1) * SR):int((b + .15) * SR)] = 1
    q = talk[::48]; g = np.convolve(np.pad(q, 100, mode="edge"), np.hanning(200) / np.hanning(200).sum(), "same")[100:-100]; g = np.interp(np.arange(n), np.arange(len(g)) * 48, g)      # at 1 kHz
    j = int(CLIPS[k][5] * SR); m = st["music"][j:j + n] * (10 ** (-10.5 * g / 20))[:, None]; fo = np.ones(n); fo[-SR // 2:] = np.linspace(1, 0, SR // 2); fo[:480] = np.linspace(0, 1, 480)
    x = (v[:n] + e[:n] + m) * fo[:, None]; x *= 10 ** ((-14 - A.lufs(x.T)) / 20); x = np.where(np.abs(x) > .7, np.sign(x) * (.7 + .15 * np.tanh((np.abs(x) - .7) / .15)), x)
    sf.write(os.path.join(B, "promo_%d.wav" % k), x, SR, subtype="PCM_24"); print("clip", k, "%.2f s, %.1f LUFS, peak %.2f dBFS" % (D, A.lufs(x.T), 20 * np.log10(np.abs(x).max())))


# ---------------------------------------------------------------- picture
def crop_track(E, sh):
    """crop width for the whole shot and a calm crop centre per frame, from the projected bodies"""
    if "crop" not in sh:
        lo, hi = [], []
        for i in range(sh["n"]):
            v = E.View(sh, i); xs = [v.on(w, j)[0] for w in v.T["A"] for j in ("head", "fist_l", "fist_r", "foot_l", "foot_r", "pelvis", "lowerarm_l", "lowerarm_r")]; lo.append(min(xs)); hi.append(max(xs))
        lo, hi = np.array(lo), np.array(hi); cw = float(np.clip(np.percentile(hi - lo, 95) + 150, 900, 1240)); c = (lo + hi) / 2 + (110 if sh['s']['id'] in ('s_f', 's_g') else 0); k = np.hanning(61); c = np.convolve(np.pad(c, 30, mode="edge"), k / k.sum(), "valid")
        sh["crop"] = (cw, np.clip(c, cw / 2, E.W - cw / 2))
    return sh["crop"]


def words(E, img, phrases, t, t_off):
    for p in phrases:
        if not p["t0"] - .05 <= t - t_off <= p["t1"] + .25: continue
        ws = [(w[0].upper(), w[1]) for w in p["words"]]; rows, n = [[]], 0
        for w in ws:
            if n + len(w[0]) > 17 and rows[-1]: rows.append([]); n = 0
            rows[-1].append(w); n += len(w[0]) + 1
        cur = max([i for i, w in enumerate(ws) if w[1] <= t - t_off + .02] or [0]); n = 0
        for r, row in enumerate(rows):
            sp = [E.word(w[0], False) for w in row]; z = 1.42; tw = sum((s.shape[1] - 40) * z for s in sp) + 20 * (len(sp) - 1); x = 510 - tw / 2; y = 1530 + 84 * (r - (len(rows) - 1) / 2)
            for s in sp:
                w = (s.shape[1] - 40) * z
                if n == cur: E.blit(img, E.box(int(w + 14), 80, E.RED, 245), x + w / 2, y, 1)
                E.blit(img, s, x + w / 2, y, 1, z); x += w + 20; n += 1
        return


def frame(E, k, i):
    import cv2
    t = i / 30; seg, D = plan(k); c = CLIPS[k]; s = [x for x in seg if x[0] <= t + 1e-6][-1]; u = t - s[0]; end = s is seg[-1]
    et = s[2] + u; sh, n = E.source(et); n = min(sh["n"] - 1, n); img = np.minimum(E.CURVE[E.picture(sh, n)], 255).astype(np.uint8)
    v = E.View(sh, n); cw, cx = crop_track(E, sh); cx = float(cx[n])
    if not end: E.drawings(img, sh, v, et)
    x0 = int(round(cx - cw / 2)); cut = img[:, max(0, x0):x0 + int(cw)]; ph = int(1080 * VW / cut.shape[1]); pic = cv2.resize(cut, (VW, ph), interpolation=cv2.INTER_CUBIC)
    bg = cv2.resize(cv2.GaussianBlur(cv2.resize(cut, (68, 120), interpolation=cv2.INTER_AREA), (0, 0), 5), (VW, VH), interpolation=cv2.INTER_CUBIC); out = (bg * .42).astype(np.uint8)
    y0 = 985 - ph // 2; m = np.ones(ph, np.float32); q = 90; m[:q] = np.linspace(0, 1, q); m[-q:] = np.linspace(1, 0, q); m = m[:, None, None]; out[y0:y0 + ph] = (pic * m + out[y0:y0 + ph] * (1 - m)).astype(np.uint8)
    P = E.gx.P; z = VW / cut.shape[1]; at = lambda q: ((q[0] - x0) * z, y0 + q[1] * z)
    if end:
        out = (out * (1 - .62 * E.ease(u / .3))).astype(np.uint8); E.blit(out, E.logo(100), 540, 640, E.ease(u / .3), .82); E.blit(out, E.txt("FULL LESSON ON", "display", 72, E.WHITE), 540, 850, E.ease(u / .3)); E.blit(out, E.big("YOUTUBE", "plain", 190, 860), 540, 990, E.ease((u - .1) / .3)); E.blit(out, E.txt("FROM ZERO TO BOXER", "heavy", 92, (255, 64, 70)), 540, 1160, E.ease((u - .2) / .3))
    else:
        for r, (w, col) in enumerate(zip(c[1], (E.WHITE, (255, 64, 70)))): E.blit(out, E.txt(w, "heavy", 118 if len(w) < 13 else 100, col), 540, 235 + 112 * r, 1)
        for sid, who, lab in E.gx.TAGS:
            if sid == sh["s"]["id"]: a = at(v.on(who, "head_top")); E.blit(out, E.tag(lab, who), min(900, max(180, a[0])), max(500, a[1] - 50), 1)
        for t0, t1, lab, pos, kind in E.gx.BIG:
            if t0 <= et < t1 and s[3] is not None and kind == 'ok': E.blit(out, E.big(lab, kind, 120, 760), 540, 1330, min(1, (et - t0) / .1), 1.25 - .25 * E.ease((et - t0) / .22))
        for t0, t1, who, jn, lab, dx, dy, kind in E.gx.PIN:
            if t0 <= et < t1 and kind == "num" and who in v.T["A"]:
                a = np.array(at(v.on(who, jn))); L = E.label(lab, kind); b = np.array((min(1040 - L.shape[1] / 2 + 30, max(L.shape[1] / 2 + 10, a[0] + dx)), a[1] + dy)); E.shape(out, 1, lambda m: E.line(m, a, b, E.RED, 5)); E.blit(out, L, b[0], b[1], 1)
        E.blit(out, E.logo(44), 540, 135, .95)
    if s[4]: words(E, out, s[4]["phrases"], t, s[0] + .08)
    else: words(E, out, [p for l in E.gx.VO.values() for p in l["phrases"] if s[3] - .05 <= p["t0"] < s[3] + s[1]], t, s[0] - s[3])
    return out


def main():
    m = sys.argv[1]
    if m == "voice": voice_lines(); return
    if m == "audio": [audio(k) for k in CLIPS]; return
    import cv2, edit as E
    E.shots_table()
    if m == "still":
        E.STILL = True; col = []
        for k in CLIPS:
            D = plan(k)[1]; col.append(np.hstack([cv2.resize(frame(E, k, int(D * 30 * u)), (324, 576), interpolation=cv2.INTER_AREA) for u in (.05, .2, .35, .5, .65, .8, .95)]))
        cv2.imwrite(sys.argv[2], np.vstack(col), [cv2.IMWRITE_JPEG_QUALITY, 88]); return
    k = int(sys.argv[2]); D = plan(k)[1]; os.makedirs(os.path.join(HERE, "output", "promos"), exist_ok=True); out = os.path.join(HERE, "output", "promos", "Promo_%d_%s.mp4" % (k, CLIPS[k][0])); cv2.setNumThreads(2)
    cmd = [E.video.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (VW, VH), "-framerate", "30", "-i", "pipe:0", "-i", os.path.join(B, "promo_%d.wav" % k), "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-crf", "17", "-preset", "medium", "-g", "60", "-threads", "3"] + E.video.X264 + ["-c:a", "aac", "-b:a", "256k", "-t", "%.4f" % D, "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(round(D * 30))): p.stdin.write(frame(E, k, i).tobytes())
    p.stdin.close(); assert p.wait() == 0; print(out, E.video.probe(out))


if __name__ == "__main__": main()
