"""Original score, effects and mix -> output/audio/{voice,music,effects,mix}.wav (48 kHz stereo). Everything is synthesised here."""
import json, math, os, sys
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import script
SR, DUR = 48000, script.DURATION; N = int(SR * DUR); OUT = os.path.join(HERE, "output", "audio"); os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(7); BEAT = 60 / 96; BAR = 4 * BEAT          # 96 BPM: every section of the episode starts on a bar
S0 = {s["id"]: s["t0"] for s in script.SECTIONS}


def T(d): return np.arange(int(d * SR)) / SR
def env(n, a, d):
    t = np.arange(n) / SR; return np.minimum(1, t / max(a, 1e-4)) * np.exp(-np.maximum(0, t - a) / d)


def filt(x, lo=None, hi=None, order=4):
    """zero-phase Butterworth-shaped band limits through the spectrum"""
    n = len(x); m = 1 << int(np.ceil(np.log2(n + 2048))); f = np.fft.rfftfreq(m, 1 / SR); H = np.ones_like(f)
    if hi: H /= np.sqrt(1 + (f / hi) ** (2 * order))
    if lo: H *= np.sqrt(1 / (1 + (lo / np.maximum(f, 1e-3)) ** (2 * order)))
    return np.fft.irfft(np.fft.rfft(x, m) * H, m)[:n]


def saw(f, t, ph=0.0, k=24):
    out = np.zeros_like(t)
    for h in range(1, k + 1):
        if f * h > 15000: break
        out += np.sin(2 * np.pi * f * h * t + ph * h) / h
    return out * .6


def midi(m): return 440 * 2 ** ((m - 69) / 12)
def add(buf, x, t, g=1.0, pan=0.0):
    i = int(round(t * SR))
    if i < 0: x = x[-i:]; i = 0
    n = min(len(x), buf.shape[1] - i)
    if n <= 0: return
    a = (pan + 1) * math.pi / 4; buf[0, i:i + n] += x[:n] * g * math.cos(a) * 1.414; buf[1, i:i + n] += x[:n] * g * math.sin(a) * 1.414


def verb(b, secs=1.8, mix=.2, lo=250, hi=6000):
    n = int(secs * SR); out = b.copy()
    for c in (0, 1):
        ir = filt(rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 6.9 / secs), lo, hi); ir /= np.sqrt((ir ** 2).sum())
        m = 1 << int(np.ceil(np.log2(b.shape[1] + n))); out[c] += mix * np.fft.irfft(np.fft.rfft(b[c], m) * np.fft.rfft(ir, m), m)[:b.shape[1]]
    return out


# ---------------------------------------------------------------- instruments
def kick():
    t = T(.42); f = 47 + 105 * np.exp(-t / .028); return np.tanh(2.0 * np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), .001, .13)) * .9 + filt(rng.standard_normal(len(t)), 2500) * env(len(t), .0005, .004) * .25
def taiko(f0=62):
    t = T(1.3); f = f0 + 45 * np.exp(-t / .03); x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), .002, .32) + .45 * np.sin(2 * np.pi * np.cumsum(f * 1.58) / SR) * env(len(t), .002, .12)
    return np.tanh(1.5 * (x + filt(rng.standard_normal(len(t)), 150, 1300) * env(len(t), .001, .05) * .7))
def snare():
    t = T(.4); return np.tanh(filt(rng.standard_normal(len(t)), 900, 9000) * env(len(t), .001, .075) * 1.5 + np.sin(2 * np.pi * 185 * t) * env(len(t), .001, .06) * .8) * .7
def hat(o=False):
    t = T(.3 if o else .08); return filt(rng.standard_normal(len(t)), 7500) * env(len(t), .001, .085 if o else .018) * .5
def braam(m, d=2.6):
    t = T(d); x = sum(saw(midi(m + o) * dt, t, p) for o, dt, p in ((0, 1, 0), (0, 1.006, 1), (7, .997, 2), (12, 1.003, .5), (-12, 1, 0)))
    return np.tanh(filt(x, 35, 950, 2) * .55) * np.minimum(1, t / .03) * np.exp(-t / (d * .36))
def impact(g=1.0):
    t = T(2.4); f = 34 + 60 * np.exp(-t / .07); return np.tanh((np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), .002, .6) * 1.6 + filt(rng.standard_normal(len(t)), 60, 2600) * env(len(t), .001, .16)) * g)
def riser(d):
    t = T(d); u = t / d; x = rng.standard_normal(len(t)); a, b = filt(x, 300, 1500), filt(x, 1800, 9000); return (a * (1 - u) + b * u) * u ** 2.4 * .55 + np.sin(2 * np.pi * np.cumsum(180 + 620 * u ** 2) / SR) * u ** 3 * .10
def bass(m, d):
    t = T(d); f = midi(m); x = saw(f, t, 0, 14) + .6 * saw(f * 1.004, t, 1, 14); return np.tanh((filt(x, 30, 420, 2) + .8 * np.sin(2 * np.pi * f * t)) * .8) * np.minimum(1, t / .006) * np.minimum(1, (d - t) / .03) * np.exp(-t / .55)
def pluck(m, d=.5, hi=2400):
    t = T(d); f = midi(m); return filt(saw(f, t, 0, 20) + saw(f * 1.005, t, .7, 20), 150, hi, 2) * env(len(t), .003, .11) * .5
def pad(ms, d):
    t = T(d + .8); out = []
    for c in (0, 1):
        x = sum(saw(midi(m) * (1 + dt), t, i * 1.7 + c + m, 16) for m in ms for i, dt in enumerate((-.004 + .001 * c, .0035 - .001 * c)))
        out.append(filt(x, 110, 1250, 2) * np.minimum(1, t / .5) * np.minimum(1, (d + .8 - t) / .8) * .10)
    return np.stack(out)


def score():
    drums, tonal = np.zeros((2, N + SR)), np.zeros((2, N + SR)); K, SN, H, HO, TK, TK2 = kick(), snare(), hat(), hat(True), taiko(), taiko(48)
    chords = [(38, (50, 57, 62, 65)), (34, (46, 53, 58, 65)), (41, (53, 57, 60, 65)), (36, (48, 55, 60, 64))]       # Dm Bb F C
    #          bars: kick bass arp hats snare taiko pad
    plan = {"hook": (6, dict(k=1, b=1, a=1, h=1, s=1, t=1, p=.8)), "intro": (6, dict(k=.7, b=.8, a=.6, h=.5, s=0, t=.5, p=1)), "stance": (20, dict(k=.8, b=.8, a=.35, h=.45, s=.5, t=0, p=.8)),
            "footwork": (18, dict(k=.9, b=.9, a=.6, h=.8, s=.7, t=0, p=.6)), "guard": (16, dict(k=.75, b=.85, a=.3, h=.35, s=.5, t=.5, p=1)), "punches": (22, dict(k=1, b=1, a=.7, h=.8, s=.8, t=.4, p=.7)),
            "challenge": (22, dict(k=1, b=1, a=.8, h=1, s=1, t=.9, p=.6)), "recap": (6, dict(k=.8, b=.9, a=.8, h=.7, s=.6, t=.6, p=1)), "end": (4, dict(k=1, b=1, a=1, h=.8, s=.8, t=1, p=1))}
    pads = {}; bar = 0
    for sec, (nb, v) in plan.items():
        for j in range(nb):
            t0 = bar * BAR; root, ch = chords[bar % 4]; last = j == nb - 1; first = j == 0; fill = last or j % 8 == 7; closing = sec == "end" and j == 3
            grow = min(1, .55 + .15 * j) if sec in ("stance", "footwork", "guard") else 1                                  # chapters open sparse and build
            if bar % 4 not in pads: pads[bar % 4] = pad(ch, BAR)
            p = pads[bar % 4]; i = int(t0 * SR); n = min(p.shape[1], tonal.shape[1] - i); tonal[:, i:i + n] += p[:, :n] * v["p"]
            if closing: add(drums, impact(1.3), t0, .8); add(drums, TK, t0, .9); add(tonal, braam(38, 2.4), t0, .5); bar += 1; continue
            for s in range(16):
                t = t0 + s * BEAT / 4; hum = rng.normal(0, .0015)
                if s in (0, 6, 10) and not (first and s): add(drums, K, t, .80 * v["k"] * (1 if s == 0 else .8))
                if s in (4, 12) and v["s"] and not first: add(drums, SN, t, .42 * v["s"] * grow)
                if fill and s in (13, 14, 15) and v["s"]: add(drums, SN, t, .16 + .06 * (s - 13))
                if v["h"] and not first: add(drums, HO if s == 14 else H, t + hum, .20 * v["h"] * grow * (1 if s % 4 == 2 else .55 if s % 2 == 0 else .32), .25 * (-1) ** s)
                if v["t"] and s in ((0, 3, 6, 8, 11, 14) if v["t"] > .8 else (0, 8, 11)): add(drums, TK if s % 8 == 0 else TK2, t, .42 * v["t"] * (1 if s == 0 else .62), -.3 + .1 * (s % 7))
                if v["b"] and s % 2 == 0 and s not in ((4, 12) if v["b"] < 1 else ()): add(tonal, bass(root + (12 if s in (6, 14) else 0), BEAT / 2 * .95), t, .30 * v["b"])
                if v["a"]: add(tonal, pluck(ch[(0, 2, 1, 3, 2, 1, 3, 2)[s % 8]] + (12 if s % 8 in (3, 6) else 0), .45, 1500 + 900 * v["a"]), t, .15 * v["a"] * grow * (1 if s % 4 == 0 else .7), .45 * math.sin(s * 1.9))
            if first: add(drums, impact(1.1), t0, .55); add(tonal, braam(root, 2.8), t0, .34)
            if last and sec != "end": add(drums, riser(BAR), t0, .5)
            bar += 1
    m = verb(tonal, 2.4, .22) + verb(drums, 1.2, .10); m = m[:, :N]
    for s, g in (("intro", .9), ("challenge", 1.08)): pass
    return m / np.abs(m).max() * .9


# ---------------------------------------------------------------- effects
def whoosh(d=.26, lo=350, hi=3200):
    t = T(d); u = t / d; return filt(rng.standard_normal(len(t)), lo, hi, 2) * np.sin(np.pi * u ** .8) ** 2.2
def snap():
    t = T(.12); return np.tanh(filt(rng.standard_normal(len(t)), 500, 4200) * env(len(t), .001, .016) * 1.3 + np.sin(2 * np.pi * 140 * t) * env(len(t), .001, .03) * .6)
def step():
    t = T(.2); return filt(rng.standard_normal(len(t)), 60, 750, 2) * env(len(t), .004, .032) * 1.6 + np.sin(2 * np.pi * (70 + 30 * np.exp(-t / .02)) * t) * env(len(t), .003, .04) * .5
def glove():
    t = T(.35); return np.tanh(filt(rng.standard_normal(len(t)), 90, 1900, 2) * env(len(t), .001, .038) * 2.6 + np.sin(2 * np.pi * (75 + 80 * np.exp(-t / .02)) * t) * env(len(t), .001, .08) * 1.2)
def beep(f, d=.13):
    t = T(d); return (np.sin(2 * np.pi * f * t) + .25 * np.sin(4 * np.pi * f * t)) * np.minimum(1, t / .004) * np.minimum(1, (d - t) / .03)
def bell():
    t = T(2.6); return sum(a * np.sin(2 * np.pi * 620 * r * t) * np.exp(-t / d) for r, a, d in ((1, .5, .9), (1.51, .35, .7), (2.02, .45, .5), (2.74, .3, .35), (3.76, .22, .22), (5.1, .15, .1))) * np.minimum(1, t / .001) * .7
def tick():
    t = T(.06); return np.sin(2 * np.pi * 1900 * t) * env(len(t), .001, .009)
def drop():
    t = T(1.6); return np.sin(2 * np.pi * np.cumsum(38 + 90 * np.exp(-t / .22)) / SR) * env(len(t), .02, .5)


def effects():
    import shots, graphics
    b = np.zeros((2, N + SR))
    for s in shots.build():
        for w, a, x, y, f in s["actors"]:
            seen = set()
            for e in a.events:
                if not s["t0"] <= e["t"] < s["t1"] or (e["type"], round(e["t"], 1)) in seen: continue
                seen.add((e["type"], round(e["t"], 1))); k, t = e["type"], e["t"]; pan = max(-.5, min(.5, x * .35)); q = .75 if s["id"].startswith("c_") else 1
                if k in ("punch", "whoosh"): add(b, whoosh(), t - .17, .34 * q, pan); add(b, snap(), t - .01, .20 * q, pan)
                elif k == "step": add(b, step(), t - .01, .42 * q, pan)
                elif k == "push": add(b, whoosh(.3, 200, 1500), t - .16, .4, pan); add(b, glove(), t, .42, pan)
                elif k == "hit": add(b, whoosh(), t - .17, .34, pan); add(b, glove(), t, .75, pan)
                elif k == "slow": add(b, drop(), t - .1, .5)
        if s.get("round"):
            n, r0, r1 = s["round"]; add(b, bell(), r0, .30); add(b, bell(), r1, .30); add(b, bell(), r1 + .28, .26)
            for k in (3, 2, 1): add(b, beep(880), r1 - k, .13)
            add(b, beep(660), r0 - 1.2, .11); add(b, beep(660), r0 - .6, .11)
    for t, k in graphics.sound_cues(): add(b, {"tick": tick(), "whoosh": whoosh(.42, 250, 4200), "impact": impact(.9), "drop": drop()}[k], t - (.2 if k == "whoosh" else 0), {"tick": .13, "whoosh": .30, "impact": .42, "drop": .5}[k])
    return verb(b, .9, .10)[:, :N]


# ---------------------------------------------------------------- voice and mix
def comp(x, thr=-20, ratio=3.0, att=.006, rel=.12, makeup=6):
    e = np.sqrt(np.convolve(x ** 2, np.ones(480) / 480, "same") + 1e-12); L = 20 * np.log10(e); g = np.minimum(0, (thr - L) * (1 - 1 / ratio)); g = g[::48]
    out = np.zeros_like(g); c = 0
    for i, v in enumerate(g): c += (v - c) * (1 - math.exp(-.001 / (att if v < c else rel))); out[i] = c
    return x * 10 ** ((np.interp(np.arange(len(x)), np.arange(len(out)) * 48, out) + makeup) / 20)


def voice():
    v = np.zeros(N + SR); vo = json.load(open(os.path.join(HERE, "build", "voice.json")))
    for l in vo["lines"]:
        for u in l["units"]:
            a, sr = sf.read(os.path.join(HERE, "build", "voice", u["wav"] + ".wav")); m = len(a); X = np.fft.rfft(a); up = np.fft.irfft(np.concatenate([X, np.zeros(m + 1 - len(X))]), 2 * m) * 2
            f = int(.008 * SR); up[:f] *= np.linspace(0, 1, f); up[-f:] *= np.linspace(1, 0, f)
            up *= .1 / np.sqrt((up[np.abs(up) > .01] ** 2).mean()); i = int(u["t0"] * SR); v[i:i + len(up)] += up
    v = v[:N]; v = filt(v, 80, 11500, 3); v = v + .32 * filt(v, 2400, 6000, 1) + .16 * filt(v, 90, 190, 1)          # presence, body
    v = comp(v); st = np.stack([v, v]); return verb(st, .35, .045, 300, 5000)


def lufs(x):
    """integrated loudness, BS.1770 K-weighting applied in the frequency domain"""
    n = x.shape[1]; f = np.fft.rfftfreq(n, 1 / SR); z = np.exp(2j * np.pi * f / SR)
    H = (1.53512485958697 - 2.69169618940638 / z + 1.19839281085285 / z ** 2) / (1 - 1.69065929318241 / z + .73248077421585 / z ** 2) * (1 - 2 / z + 1 / z ** 2) / (1 - 1.99004745483398 / z + .99007225036621 / z ** 2)
    y = np.fft.irfft(np.fft.rfft(x, axis=1) * H, n, axis=1); w, h = int(.4 * SR), int(.1 * SR); c = np.concatenate([[0], np.cumsum((y ** 2).sum(0))]); p = (c[w::h] - c[:-w:h][:len(c[w::h])]) / w
    L = -.691 + 10 * np.log10(p + 1e-12); p = p[L > -70]; g = -.691 + 10 * np.log10(p.mean()) - 10; return -.691 + 10 * np.log10(p[-.691 + 10 * np.log10(p) > g].mean())


def main():
    v, m, e = voice(), score(), effects(); act = np.zeros(N)
    for l in json.load(open(os.path.join(HERE, "build", "voice.json")))["lines"]: act[int(max(0, l["t0"] - .12) * SR):int((l["t1"] + .18) * SR)] = 1
    a = act[::48]; g = np.zeros_like(a); c = 0
    for i, x in enumerate(a): c += (x - c) * (1 - math.exp(-.001 / (.08 if x > c else .38))); g[i] = c
    g = np.interp(np.arange(N), np.arange(len(g)) * 48, g)
    v *= 10 ** ((-16.0 - lufs(v)) / 20); m *= 10 ** ((-19.5 - lufs(m)) / 20)
    duck = 10 ** (-10.5 * g / 20); fx = 10 ** (-3.5 * g / 20); md = m * duck; ed = e * fx * .8
    f = int(.02 * SR); fade = np.ones(N); fade[-int(1.3 * SR):] = np.linspace(1, 0, int(1.3 * SR)) ** 1.3; fade[:f] = np.linspace(0, 1, f); md *= fade; ed *= fade
    mix = v + md + ed; gain = 10 ** ((-14.0 - lufs(mix)) / 20); mix *= gain
    pk = np.abs(mix).max(0); lim = .84; need = np.minimum(1, lim / np.maximum(pk, 1e-9)); w = int(.004 * SR)          # look-ahead limiter
    from numpy.lib.stride_tricks import sliding_window_view as sw
    mn = sw(np.pad(need, (w, w), constant_values=1), 2 * w + 1).min(1); k = np.hanning(2 * w + 1); k /= k.sum(); mix *= np.convolve(np.pad(mn, (w, w), mode="edge"), k, "valid")
    for n, x in (("voice", v * gain), ("music", m * fade * gain), ("effects", ed * gain), ("mix", mix)): sf.write(os.path.join(OUT, n + ".wav"), x.T, SR, subtype="PCM_24")
    talk = act > 0
    r = lambda x: 10 * np.log10((x[:, talk] ** 2).mean() + 1e-12)
    print("mix %.1f LUFS, peak %.2f dBFS, voice over music while speaking %.1f dB, voice over effects %.1f dB" % (lufs(mix), 20 * np.log10(np.abs(mix).max()), r(v) - r(md), r(v) - r(ed)))


if __name__ == "__main__": main()
