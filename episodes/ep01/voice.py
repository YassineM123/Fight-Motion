"""Narration -> build/voice/*.wav + build/voice.json (exact phrase and word times). Run with .venv-tts."""
import hashlib, json, os, re, sys
import numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import script
VOICE = os.environ.get("FM_VOICE", "am_michael")
OUT = os.path.join(HERE, "build", "voice"); SR = 24000


def trim(a, sr, thr=0.006):
    e = np.convolve(np.abs(a), np.ones(240) / 240, "same"); i = np.where(e > thr)[0]
    return a[max(0, i[0] - int(.015 * sr)): i[-1] + int(.05 * sr)] if len(i) else a


def main(only=None):
    from kokoro_onnx import Kokoro
    os.makedirs(OUT, exist_ok=True)
    K = Kokoro(os.path.join(ROOT, "assets", "voice", "kokoro-v1.0.int8.onnx"), os.path.join(ROOT, "assets", "voice", "voices-v1.0.bin"))
    style = K.get_voice_style(VOICE) if "+" not in VOICE else sum(float(w) * K.get_voice_style(v) for v, w in (x.split(":") for x in VOICE.split("+")))
    res = []
    for ln in script.L:
        if only and ln["id"] not in only: continue
        toks = [x.strip() for x in ln["text"].split("|")]
        parts, pauses = [], []
        for x in toks:
            if re.fullmatch(r"[\d.]+", x): pauses[-1] = float(x)
            elif x: parts.append(x); pauses.append(0.22)
        # one take per sentence: the intonation runs through; subtitle phrases inside it are cut at the quietest point
        units, explicit = [], [bool(re.fullmatch(r"[\d.]+", toks[i + 1])) if i + 1 < len(toks) else True for i in range(len(toks)) if not re.fullmatch(r"[\d.]+", toks[i])]
        for p, gap, ex in zip(parts, pauses, explicit):
            if units and not units[-1]["end"]: u = units[-1]
            else: u = {"p": [], "end": False}; units.append(u)
            u["p"].append(p); u["gap"] = gap; u["end"] = ex or p[-1] in ".?!:"
        t, phrases = 0.0, []
        for n, u in enumerate(units):
            text = " ".join(u["p"])
            key = hashlib.sha1(("%s|%s|%.3f" % (VOICE, text, ln["speed"])).encode()).hexdigest()[:12]; f = os.path.join(OUT, key + ".wav")
            if not os.path.exists(f):
                a, sr = K.create(text, voice=style, speed=ln["speed"], lang="en-us"); assert sr == SR
                sf.write(f, trim(a, sr), sr)
            a, _ = sf.read(f, dtype="float32"); d = len(a) / SR
            env = np.convolve(np.abs(a), np.ones(960) / 960, "same")
            words = text.split(); w = np.array([len(re.sub(r"\W", "", x)) + 1.6 + (2.5 if x[-1] in ",.?!:" else 0) for x in words]); c = np.concatenate([[0], np.cumsum(w) / w.sum()]) * d
            cuts, k = [0.0], 0                                    # phrase borders snapped to the real pause
            for p in u["p"][:-1]:
                k += len(p.split()); lo, hi = int(max(0, c[k] - .38) * SR), int(min(d, c[k] + .38) * SR)
                cuts.append((lo + int(np.argmin(env[lo:hi]))) / SR)
            cuts.append(d); k = 0
            for j, p in enumerate(u["p"]):
                ws = p.split(); ww = w[k:k + len(ws)]; k += len(ws)
                cc = cuts[j] + np.concatenate([[0], np.cumsum(ww) / ww.sum()]) * (cuts[j + 1] - cuts[j])
                z = ln["t"] + t
                phrases.append({"text": p, "t0": round(z + cuts[j], 3), "t1": round(z + cuts[j + 1], 3),
                                "words": [[x, round(z + cc[i], 3), round(z + cc[i + 1], 3)] for i, x in enumerate(ws)]})
            u["wav"], u["t0"] = key, round(ln["t"] + t, 3)
            t += d + (u["gap"] if n < len(units) - 1 else 0)
        res.append({"id": ln["id"], "t0": ln["t"], "t1": round(ln["t"] + t, 3), "phrases": phrases, "units": [{"wav": u["wav"], "t0": u["t0"]} for u in units]})
    if not only:
        json.dump({"voice": VOICE, "lines": res}, open(os.path.join(HERE, "build", "voice.json"), "w"), indent=1)
    for a, b in zip(res, res[1:] + [None]):
        lim = b["t0"] if b else script.DURATION
        print("%-4s %7.2f -> %7.2f  gap %5.2f %s" % (a["id"], a["t0"], a["t1"], lim - a["t1"], "OVERLAP" if lim - a["t1"] < .12 else ""))


if __name__ == "__main__": main(sys.argv[1:] or None)
