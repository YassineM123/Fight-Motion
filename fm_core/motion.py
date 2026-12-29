"""Fight Motion - motion planner (pure Python, no third-party imports).

Shared by the CLI (overlay timing) and by Blender (animation baking).
A *pose* is a dict of body parameters in a fighter-centric frame:
  (l, f, u) = (left, forward, up) in metres for a 1.80 m athlete.
A *technique* is a short list of timed key poses expressed as overrides of
the guard pose.  A *plan* strings techniques together (breakdown, combos,
idle) and can be evaluated at any time t to obtain the full pose.
"""
import copy
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_LIBRARY = os.path.join(ROOT, "motions", "techniques.json")

ARM_NUM = ("elbow", "pron", "shrug", "protract", "wrist")
LEG_NUM = ("yaw", "heel", "knee")
ROT = ("yaw", "pitch", "roll")


# --------------------------------------------------------------------------- library
def load_library(path=None):
    with open(path or DEFAULT_LIBRARY, "r", encoding="utf-8-sig") as fh:
        lib = json.load(fh)
    lib["guard"] = normalize_pose(lib["guard"])
    for tech in lib["techniques"].values():
        for key in tech["keys"]:
            key["pose"] = normalize_pose(deep_merge(lib["guard"], key.get("pose", {})))
    return lib


def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "at":
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def normalize_pose(p):
    p = copy.deepcopy(p)
    p.setdefault("pelvis", {})
    p["pelvis"].setdefault("pos", [0.0, 0.0, 0.0])
    for part in ("pelvis", "chest", "head"):
        p.setdefault(part, {})
        for r in ROT:
            p[part].setdefault(r, 0.0)
    for side in ("l", "r"):
        arm = p.setdefault("arm_" + side, {})
        arm.setdefault("at", {"space": "chest", "pos": [0.1 if side == "l" else -0.1, 0.25, 0.05]})
        for n in ARM_NUM:
            arm.setdefault(n, 0.0)
        leg = p.setdefault("leg_" + side, {})
        leg.setdefault("pos", [0.18 if side == "l" else -0.18, 0.0, 0.0])
        for n in LEG_NUM:
            leg.setdefault(n, 0.0)
    return p


def mirror_pose(p):
    """Orthodox <-> southpaw."""
    q = copy.deepcopy(p)
    q["arm_l"], q["arm_r"] = q["arm_r"], q["arm_l"]
    q["leg_l"], q["leg_r"] = q["leg_r"], q["leg_l"]
    q["pelvis"]["pos"][0] *= -1
    for part in ("pelvis", "chest", "head"):
        q[part]["yaw"] *= -1
        q[part]["roll"] *= -1
    for side in ("l", "r"):
        at = q["arm_" + side]["at"]
        if "pos" in at:
            at["pos"][0] *= -1
        if "l" in at:
            at["l"] *= -1
        leg = q["leg_" + side]
        leg["pos"][0] *= -1
        leg["yaw"] *= -1
    return q


# --------------------------------------------------------------------------- easing
def _clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


EASES = {
    "linear": lambda u: u,
    "smooth": lambda u: u * u * (3 - 2 * u),
    "smoother": lambda u: u * u * u * (u * (6 * u - 15) + 10),
    "snap": lambda u: 1 - (1 - u ** 1.5) ** 2.0,     # explosive start without an instant jump, eased arrival
    "in": lambda u: u * u,
    "whip": lambda u: (u ** 1.7) * 0.45 + (1 - (1 - u) ** 2.2) * 0.55,
}


def _lerp(a, b, u):
    return a + (b - a) * u


def _lerp_list(a, b, u):
    return [_lerp(x, y, u) for x, y in zip(a, b)]


def lerp_pose(A, B, u_legs, u_chest, u_arms):
    out = {}
    out["pelvis"] = {"pos": _lerp_list(A["pelvis"]["pos"], B["pelvis"]["pos"], u_legs)}
    for r in ROT:
        out["pelvis"][r] = _lerp(A["pelvis"][r], B["pelvis"][r], u_legs)
    for part in ("chest", "head"):
        out[part] = {r: _lerp(A[part][r], B[part][r], u_chest) for r in ROT}
    for side in ("l", "r"):
        a, b = A["arm_" + side], B["arm_" + side]
        arm = {n: _lerp(a[n], b[n], u_arms) for n in ARM_NUM}
        if a["at"] == b["at"] or u_arms <= 0.0:
            arm["targets"] = [(1.0, a["at"])]
        elif u_arms >= 1.0:
            arm["targets"] = [(1.0, b["at"])]
        else:
            arm["targets"] = [(1.0 - u_arms, a["at"]), (u_arms, b["at"])]
        out["arm_" + side] = arm
        a, b = A["leg_" + side], B["leg_" + side]
        leg = {n: _lerp(a[n], b[n], u_legs) for n in LEG_NUM}
        leg["pos"] = _lerp_list(a["pos"], b["pos"], u_legs)
        # a foot that changes position is lifted slightly while it travels
        d = math.hypot(a["pos"][0] - b["pos"][0], a["pos"][1] - b["pos"][1])
        if d > 0.03:
            leg["pos"][2] += min(0.06, d * 0.25) * math.sin(math.pi * u_legs)
        out["leg_" + side] = leg
    return out


PLANNER_VERSION = 2       # bump when the same spec would produce different timing (frames are re-rendered)
CORE_STEP_MAX = 0.10      # m per frame at 30 fps: fastest the head / hips may travel into a technique


def _rot(yaw, pitch, roll):
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    cr, sr = math.cos(math.radians(roll)), math.sin(math.radians(roll))
    return _mat(_mat([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]], [[1, 0, 0], [0, cp, -sp], [0, sp, cp]]),
                [[cr, 0, sr], [0, 1, 0], [-sr, 0, cr]])


def _mat(a, b):
    return [[sum(a[i][n] * b[n][j] for n in range(3)) for j in range(3)] for i in range(3)]


def core_points(pose):
    """Approximate hip and head positions of a pose (a two-segment trunk); enough to judge how fast
    the body core has to move between two poses without running the full rig."""
    p, c = pose["pelvis"], pose["chest"]
    rp = _rot(p.get("yaw", 0.0), p.get("pitch", 0.0), p.get("roll", 0.0))
    rc = _mat(rp, _rot(c.get("yaw", 0.0), c.get("pitch", 0.0), c.get("roll", 0.0)))
    hip = list(p["pos"])
    head = [hip[i] + rp[i][2] * 0.30 + rc[i][2] * 0.36 for i in range(3)]
    return hip, head


# --------------------------------------------------------------------------- plan
class Timeline:
    """Key poses + technique events. Evaluate with pose_at(t)."""

    def __init__(self, library, stance="orthodox", idle=1.0, seed=0):
        self.lib = library
        self.stance = stance
        self.order = None
        self.idle_amount = idle
        self.seed = seed
        self.keys = []      # dicts: t, pose, ease, chain, guard(bool)
        self.events = []    # dicts: id, label, t0, t_impact, t1, phase, index
        self.t = 0.0
        self._add_key(0.0, self._pose(self.lib["guard"]), "smooth", 0.0, True)

    def _pose(self, p):
        return mirror_pose(p) if self.stance == "southpaw" else p

    def _add_key(self, t, pose, ease, chain, guard):
        self.keys.append({"t": float(t), "pose": pose, "ease": ease, "chain": chain, "guard": guard})

    def _hold_until(self, t):
        last = self.keys[-1]
        if last["t"] < t - 1e-4:
            self._add_key(t, last["pose"], "linear", 0.0, last["guard"])

    def idle(self, duration):
        self.t += max(0.0, duration)
        if not self.keys[-1]["guard"]:
            self.to_guard(0.0)
        return self

    def to_guard(self, recover):
        t = max(self.t, self.keys[-1]["t"] + max(recover, 0.08))
        self._add_key(t, self._pose(self.lib["guard"]), "smooth", 0.04, True)
        self.t = t
        return self

    def technique(self, tech_id, speed=1.0, hold=0.0, phase="repeat", index=None, recover=True):
        tech = self.lib["techniques"][tech_id]
        k = 1.0 / max(speed, 0.05)
        s = max(self.t, self.keys[-1]["t"])
        self._hold_until(s)
        impact_t = tech.get("impact", tech["keys"][-1]["t"])
        n0 = len(self.keys)

        def lay(extra):
            shift, t_end = extra, s
            for key in tech["keys"]:
                t_abs = s + key["t"] * k + shift
                self._add_key(t_abs, self._pose(key["pose"]), key.get("ease", "snap"), key.get("chain", 0.08), False)
                t_end = t_abs
                if hold > 0 and abs(key["t"] - impact_t) < 1e-6:
                    shift += hold
                    self._add_key(t_abs + hold, self._pose(key["pose"]), "linear", 0.0, False)
                    t_end = t_abs + hold
            return t_end

        # A technique that starts far from where the previous one ended (slip -> cross, knee -> hook)
        # gets a longer wind-up, so the head and hips never travel faster than a body can move.
        t_last = lay(0.0)
        lead = tech["keys"][0]["t"] * k
        step = self._core_step(s, s + lead)
        extra = 0.0
        if step > CORE_STEP_MAX:
            extra = lead * (step / CORE_STEP_MAX - 1.0)
            del self.keys[n0:]
            t_last = lay(extra)
        t_imp_abs = s + impact_t * k + extra
        self.t = t_last
        ev = {"id": tech_id, "label": tech.get("label", tech_id.upper()), "t0": s, "t_impact": t_imp_abs,
              "t1": t_last, "phase": phase, "index": index}
        self.events.append(ev)
        if recover:
            self.to_guard(tech.get("recover", 0.22) * k)
            ev["t1"] = self.t
        return self

    def _core_step(self, t0, t1, fps=30.0):
        """Largest distance the hips or the head travel in one frame between t0 and t1."""
        worst = 0.0
        n = int((t1 - t0) * fps) + 2
        for phase in (0.0, 0.25, 0.5, 0.75):
            prev = None
            for i in range(-1, n + 1):
                pts = core_points(self.pose_at(t0 + (i + phase) / fps))
                if prev is not None:
                    worst = max(worst, math.dist(pts[0], prev[0]), math.dist(pts[1], prev[1]))
                prev = pts
        return worst

    def combo(self, ids, speed=1.0, phase="repeat", indices=None, flow=0.035):
        for i, tid in enumerate(ids):
            last = i == len(ids) - 1
            self.technique(tid, speed=speed, phase=phase, index=(indices[i] if indices else i), recover=last)
            if not last:
                self.t += flow / max(speed, 0.05)
        return self

    @property
    def duration(self):
        return max(self.t, self.keys[-1]["t"])

    # ---- evaluation
    def pose_at(self, t):
        keys = self.keys
        if t <= keys[0]["t"]:
            pose = lerp_pose(keys[0]["pose"], keys[0]["pose"], 0, 0, 0)
            guard_w = 1.0
        elif t >= keys[-1]["t"]:
            pose = lerp_pose(keys[-1]["pose"], keys[-1]["pose"], 1, 1, 1)
            guard_w = 1.0 if keys[-1]["guard"] else 0.0
        else:
            lo, hi = 0, len(keys) - 1
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if keys[mid]["t"] <= t:
                    lo = mid
                else:
                    hi = mid
            A, B = keys[lo], keys[hi]
            u = (t - A["t"]) / max(B["t"] - A["t"], 1e-6)
            c = B["chain"]
            ease = EASES[B["ease"]]
            span = max(1.0 - 2 * c, 1e-3)
            u_legs = ease(_clamp(u / span))
            u_chest = ease(_clamp((u - c) / span))
            u_arms = ease(_clamp((u - 2 * c) / span))
            pose = lerp_pose(A["pose"], B["pose"], u_legs, u_chest, u_arms)
            ga, gb = (1.0 if A["guard"] else 0.0), (1.0 if B["guard"] else 0.0)
            guard_w = _lerp(ga, gb, EASES["smooth"](u))
        self._idle_layer(pose, t, guard_w)
        return pose

    def _idle_layer(self, pose, t, guard_w):
        """Breathing / bounce so the athlete never freezes into a statue."""
        w = self.idle_amount * (0.25 + 0.75 * guard_w)
        ph = self.seed * 1.618
        bounce = math.sin(2 * math.pi * 1.25 * t + ph)
        sway = math.sin(2 * math.pi * 0.42 * t + ph * 0.7)
        breath = math.sin(2 * math.pi * 0.31 * t + 1.3 + ph)
        pose["pelvis"]["pos"][2] += 0.012 * w * bounce
        pose["pelvis"]["pos"][0] += 0.010 * w * sway
        pose["pelvis"]["pos"][1] += 0.006 * w * math.sin(2 * math.pi * 0.63 * t + ph)
        pose["chest"]["pitch"] += 0.9 * w * breath
        pose["chest"]["yaw"] += 1.2 * w * sway
        pose["head"]["pitch"] += 0.6 * w * math.sin(2 * math.pi * 0.5 * t + ph)
        for side, sgn in (("l", 1.0), ("r", -1.0)):
            arm = pose["arm_" + side]
            arm["jitter"] = [0.006 * w * math.sin(2 * math.pi * 0.9 * t + sgn + ph),
                             0.008 * w * math.sin(2 * math.pi * 1.25 * t + 0.6 * sgn + ph),
                             0.010 * w * math.sin(2 * math.pi * 1.25 * t + 1.1 + sgn + ph)]


# --------------------------------------------------------------------------- high level builders
def build_drill(library, technique_ids, duration, stance="orthodox", breakdown=True,
                breakdown_speed=0.55, breakdown_hold=0.45, combo_speed=1.0, combo_rest=0.55,
                intro=0.8, idle=1.0, seed=0):
    """Reference-style drill: each technique shown slowly once (breakdown),
    then the full combination repeated at speed until `duration` seconds."""
    tl = Timeline(library, stance=stance, idle=idle, seed=seed)
    tl.idle(intro)
    if breakdown:
        for i, tid in enumerate(technique_ids):
            est = _estimate(library, [tid], breakdown_speed) + breakdown_hold + 0.35
            if tl.duration + est > duration * 0.62 and i > 0:
                break
            tl.technique(tid, speed=breakdown_speed, hold=breakdown_hold, phase="breakdown", index=i)
            tl.idle(0.35)
    repeat_start = tl.duration
    combo_len = _estimate(library, technique_ids, combo_speed)
    reps = 0
    while tl.duration + combo_len + 0.15 <= duration or reps == 0:
        tl.combo(technique_ids, speed=combo_speed, phase="repeat")
        tl.idle(combo_rest)
        reps += 1
        if reps > 200:
            break
    tl.repeat_start = repeat_start
    tl.total = max(duration, tl.duration)
    return tl


def _estimate(library, ids, speed):
    probe = Timeline(library, idle=0.0)
    probe.combo(ids, speed=speed)
    return probe.duration


def build_from_segments(library, segments, stance="orthodox", idle=1.0, seed=0):
    """Explicit plan. Segment types:
       {"type":"idle","duration":s}
       {"type":"technique","id":..,"speed":1,"hold":0,"phase":"breakdown"}
       {"type":"combo","ids":[..],"speed":1,"repeat":1,"rest":0.5}"""
    tl = Timeline(library, stance=stance, idle=idle, seed=seed)
    order = []
    for seg in segments:
        ids = seg.get("ids") or ([seg["id"]] if "id" in seg else [])
        for tid in ids:
            if tid not in order:
                order.append(tid)
    for seg in segments:
        kind = seg.get("type", "technique")
        if kind == "idle":
            tl.idle(seg.get("duration", 0.5))
        elif kind == "technique":
            tl.technique(seg["id"], speed=seg.get("speed", 1.0), hold=seg.get("hold", 0.0),
                         phase=seg.get("phase", "breakdown"), index=order.index(seg["id"]))
            tl.idle(seg.get("rest", 0.3))
        elif kind == "combo":
            for _ in range(int(seg.get("repeat", 1))):
                tl.combo(seg["ids"], speed=seg.get("speed", 1.0), phase=seg.get("phase", "repeat"),
                         indices=[order.index(t) for t in seg["ids"]])
                tl.idle(seg.get("rest", 0.5))
    tl.repeat_start = next((e["t0"] for e in tl.events if e["phase"] == "repeat"), tl.duration)
    tl.total = tl.duration
    tl.order = order
    return tl


def sample(timeline, fps, duration=None):
    n = int(round((duration or timeline.total) * fps))
    return [timeline.pose_at(i / float(fps)) for i in range(n)]


# --------------------------------------------------------------------------- spec -> timeline
class TrackTimeline:
    """Motion captured from a reference video (see fm_core/mocap.py): one pose
    override per source frame, linearly resampled to the render frame rate."""

    def __init__(self, library, track, stance="orthodox"):
        self.frames = track["frames"]
        self.fps = float(track.get("fps", 30))
        self.events = track.get("events", [])
        self.total = len(self.frames) / self.fps
        self.repeat_start = track.get("repeat_start", self.total + 1.0)
        self.order = track.get("techniques", [])
        self.guard = Timeline(library, stance=stance, idle=0.0).pose_at(0.0)
        self.loop = bool(track.get("loop", True))

    def pose_at(self, t):
        n = len(self.frames)
        x = t * self.fps
        if self.loop and n > 1:          # ping-pong so a short reference fills any duration without a jump
            period = 2.0 * (n - 1)
            x = x % period
            if x > n - 1:
                x = period - x
        i = int(min(n - 1, max(0, math.floor(x))))
        j = min(n - 1, i + 1)
        u = min(1.0, max(0.0, x - i))
        p = deep_merge(self.guard, _lerp_track(self.frames[i], self.frames[j], u))
        for s in ("l", "r"):
            arm = p["arm_" + s]
            arm["targets"] = [(float(w), spec) for w, spec in arm["targets"]]
        return p


def _lerp_track(a, b, u):
    if isinstance(a, dict):
        return {k: (_lerp_track(a[k], b[k], u) if k in b else a[k]) for k in a}
    if isinstance(a, (list, tuple)):
        if len(a) == len(b) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in list(a) + list(b)):
            return [x + (y - x) * u for x, y in zip(a, b)]
        if len(a) == len(b):
            return [_lerp_track(x, y, u) for x, y in zip(a, b)]
        return a
    if isinstance(a, (int, float)) and not isinstance(a, bool) and isinstance(b, (int, float)):
        return a + (b - a) * u
    return a


def timeline_from_spec(spec, library=None):
    """Single source of truth used by the renderer (poses) and the overlay
    stage (events): the same spec always yields the same motion and timing."""
    m = spec["motion"]
    lib = library or load_library(m.get("library"))
    kind = m.get("builder", "drill")
    stance = m.get("stance", "orthodox")
    if kind == "drill":
        tl = build_drill(lib, m["techniques"], spec["duration"], stance=stance,
                         breakdown=m.get("breakdown", True), breakdown_speed=m.get("breakdown_speed", 0.55),
                         breakdown_hold=m.get("breakdown_hold", 0.45), combo_speed=m.get("combo_speed", 1.0),
                         combo_rest=m.get("combo_rest", 0.55), intro=m.get("intro", 0.8),
                         idle=m.get("idle", 1.0), seed=spec.get("seed", 0))
        tl.order = list(m["techniques"])
        return tl
    if kind == "segments":
        return build_from_segments(lib, m["segments"], stance=stance, idle=m.get("idle", 1.0), seed=spec.get("seed", 0))
    if kind == "track":
        with open(m["file"], "r", encoding="utf-8-sig") as fh:
            return TrackTimeline(lib, json.load(fh), stance=stance)
    raise ValueError("unknown motion builder: %s" % kind)


# --------------------------------------------------------------------------- prompt -> plan
def parse_prompt(text, library):
    """Find technique names inside free text, in order of appearance.
    'jab, cross then lead hook' -> ['jab', 'cross', 'lead_hook']"""
    low = " " + text.lower().replace("-", " ").replace("_", " ") + " "
    hits = []
    for tid, tech in library["techniques"].items():
        names = [tid.replace("_", " ")] + [a.lower() for a in tech.get("aliases", [])]
        for name in sorted(set(names), key=len, reverse=True):
            start = 0
            while True:
                pos = low.find(name, start)
                if pos < 0:
                    break
                before, after = low[pos - 1], low[pos + len(name)]
                if not before.isalnum() and not after.isalnum():
                    hits.append((pos, len(name), tid))
                start = pos + 1
    hits.sort(key=lambda h: (h[0], -h[1]))
    out, covered = [], -1
    for pos, ln, tid in hits:
        if pos > covered:
            out.append(tid)
            covered = pos + ln - 1
    return out
