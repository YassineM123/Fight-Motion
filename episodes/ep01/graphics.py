"""What the graphics say and when (pure data; edit.py draws them). Colour code: white plate + check = correct,
red plate + cross = mistake, dark plate = information. Times come from the narration."""
import json, os
import script
HERE = os.path.dirname(os.path.abspath(__file__))
VO = {l["id"]: l for l in json.load(open(os.path.join(HERE, "build", "voice.json")))["lines"]}
def P(i, k=0): return VO[i]["phrases"][k]["t0"]
def Q(i, k=-1): return VO[i]["phrases"][k]["t1"]


# labels pinned to the body: (t0, t1, athlete, joint, text, dx, dy, kind)   dx, dy = plate centre relative to the joint, pixels
PIN = [
    (P("s2", 2) + .1, 44.1, "red", "toe_l", "LEFT FOOT LEADS", 330, -90, "info"),
    (P("s3") + .9, 49.7, "red", "toe_l", "FEET ANGLED", 330, 10, "ok"), (P("s3", 1) + .3, 49.7, "red", "foot_r", "BACK HEEL UP", -330, -60, "ok"), (P("s3", 2) + .3, 49.7, "red", "calf_l", "KNEES SOFT", 360, -60, "ok"),
    (P("s6", 1) + .1, P("s6", 4) + .2, "blue", "toe_r", "FEET TOGETHER", -340, -30, "bad"), (P("s6", 2) + .1, P("s6", 4) + .2, "blue", "calf_l", "KNEES LOCKED", 330, -10, "bad"),
    (P("s6", 3) + .1, P("s6", 4) + .2, "blue", "nose", "CHIN UP", 300, -40, "bad"),
    (P("f6", 1) + .5, P("f6", 2) + .1, "blue", "toe_r", "FEET CROSSED", 350, -60, "bad"), (P("f6", 2) + .5, P("f6", 3) + .1, "blue", "toe_l", "FEET TOGETHER", 350, -60, "bad"),
    (P("g2") + .5, 138.7, "red", "fist_r", "GLOVES BY THE CHIN", -470, -60, "ok"), (P("g2", 1) + .2, 138.7, "red", "lowerarm_l", "ELBOWS CLOSE", 330, 40, "ok"),
    (P("g2", 2) + .1, 138.7, "red", "nose", "CHIN DOWN, EYES FORWARD", 520, -130, "ok"),
    (P("g3", 1) + .1, 144.1, "blue", "nose", "OPEN TARGET", 330, -120, "bad"), (P("g4", 2) + .05, 148.7, "blue", "fist_r", "BLOCKED", 60, -200, "ok"),
    (P("p2", 2) + .2, 176.0, "red", "fist_l", "PALM DOWN", 40, -170, "ok"),
    (P("p3") + .6, 180.5, "red", "upperarm_l", "SHOULDER COVERS THE CHIN", 330, 210, "ok"), (P("p3", 1) + .2, 180.5, "red", "fist_r", "REAR HAND STAYS HOME", -480, 30, "ok"),
    (P("p5") + .5, P("p5", 1) - .1, "red", "fist_r", "REAR HAND", -300, -110, "info"), (P("p5", 1) + .3, 190.9, "red", "toe_r", "POWER STARTS HERE", -360, -120, "info"),
    (P("p6", 1) + .1, 197.3, "red", "foot_r", "1  FOOT", -260, -40, "num"), (P("p6", 2) + .1, 197.3, "red", "thigh_r", "2  HIP", -270, -10, "num"),
    (P("p6", 3) + .1, 197.3, "red", "upperarm_r", "3  SHOULDER", -300, -70, "num"), (P("p6", 4) + .1, 197.3, "red", "fist_r", "4  HAND", 120, 150, "num"),
    (P("p7", 1) + .3, P("p7", 3) - .2, "blue", "fist_r", "ARM ONLY", 60, -170, "bad"), (P("p7", 2) + .5, P("p7", 3) - .2, "blue", "head", "FALLING IN", 330, -60, "bad"),
    (P("p7", 3) + .5, 204.7, "red", "pelvis", "OVER YOUR FEET", 380, 40, "ok"),
]
# big words: (t0, t1, text, position, kind)
BIG = [
    (P("s7", 2) + .02, 74.6, "SOLID", "right", "ok"), (P("s5", 3) + .5, P("s5", 3) + 2.4, "NO BASE", "right", "bad"), (P("f6", 4) + .3, 116.6, "NO BASE", "right", "bad"),
    (P("s8") + .05, 79.7, "TRY IT NOW", "right", "ok"),
    (P("f3", 1), P("f3", 3) - .1, "FORWARD", "right", "plain"), (P("f3", 4), 97.1, "BACKWARD", "right", "plain"), (P("f4", 0), P("f4", 2) - .1, "LEFT", "right", "plain"), (P("f4", 2), 103.6, "RIGHT", "right", "plain"),
    (P("f7", 0) + .45, 123.8, "SMALL", "list0", "plain"), (P("f7", 1), 123.8, "QUIET", "list1", "plain"), (P("f7", 2), 123.8, "BALANCED", "list2", "plain"),
    (P("g1", 2) + .1, 132.0, "JOB 1: PROTECT YOU", "right", "plain"), (P("g5", 1) + .05, 155.7, "JOB 2: COME HOME", "right", "plain"),
    (P("g6", 0), P("g6", 1) - .02, "PUNCH", "right", "plain"), (P("g6", 1), P("g6", 2) - .1, "RETURN", "right", "ok"), (P("g6", 2), P("g6", 3) - .02, "PUNCH", "right", "plain"), (P("g6", 3), P("g6", 3) + 1.3, "RETURN", "right", "ok"),
    (P("p4", 1), P("p4", 2) - .05, "EXTEND", "right", "plain"), (P("p4", 2), P("p4", 3) - .05, "TURN", "right", "plain"), (P("p4", 3), 186.7, "BACK", "right", "plain"),
    (P("p8", 1), P("p8", 2), "JAB", "right", "plain"), (P("p8", 2), P("p8", 3) - .1, "CROSS", "right", "plain"), (P("p8", 3), P("p8", 4), "1", "right", "plain"), (P("p8", 4), 210.6, "2", "right", "plain"),
    (P("p9", 0) + .2, 219.7, "RELAX", "list0", "plain"), (P("p9", 1), 219.7, "BREATHE OUT", "list1", "plain"), (P("p9", 3), 219.7, "CLEAN FIRST", "list2", "plain"),
]
SLOW = [(P("p4", 0), 186.8), (191.0, 197.4)]
TAGS = [("h_c", "blue", "BEGINNER"), ("h_c", "red", "BOXER"), ("s_f", "blue", "BEGINNER"), ("f_f", "blue", "BEGINNER"), ("p_g", "blue", "BEGINNER"), ("i_c", "blue", "BEGINNER")]
CARDS = [(s["t0"], s["number"], s["name"]) for s in script.SECTIONS if s.get("number")]
ROUNDS = {1: ("ROUND 1", "MOVE"), 2: ("ROUND 2", "ADD THE JAB"), 3: ("ROUND 3", "JAB + CROSS")}
CUES = [(P("c2a"), P("c2b") - .15, "FORWARD"), (P("c2b"), P("c2c") - .15, "BACK"), (P("c2c"), P("c2d") - .15, "LEFT"), (P("c2d"), 241.0, "RIGHT"), (P("c3a", 1), P("c3b") - .15, "BACK TO CHIN"),
        (P("c3b", 1), P("c3c") - .15, "SHOULDER UP"), (P("c3c"), 256.6, "RELAX"), (P("c4a", 1), P("c4b") - .15, "TURN THAT HIP"), (P("c4b"), P("c4c") - .15, "HANDS HOME"), (P("c4c"), 271.6, "BREATHE")]
RECAP = [(P("r1", 1), "STANCE", "Balanced"), (P("r1", 2), "FOOTWORK", "Never crosses"), (P("r1", 3), "GUARD", "Always comes home"), (P("r1", 4), "PUNCHES", "Start from the floor")]
HOOK4 = [(P("h4", k), n, t) for k, (n, t) in enumerate((("01", "STANCE"), ("02", "FOOTWORK"), ("03", "GUARD"), ("04", "PUNCHES")))]
# picture sources for the four hook flashes: (episode time, shot, time inside that shot's chapter)
INSERTS = [(11.9, "s_d", 50.2), (HOOK4[1][0] - .06, "f_b", P("f2", 1) - .15), (HOOK4[2][0] - .06, "g_b", 133.0), (HOOK4[3][0] - .06, "p_e", P("p5") + .62)]
CUTS_WHOOSH = [1.9, 4.6, 8.6, 11.9] + [x[0] for x in HOOK4[1:]] + [15.0, 20.2, 23.0, 25.5]


def sound_cues():
    out = [(t, "whoosh") for t in CUTS_WHOOSH] + [(c[0] + .15, "whoosh") for c in CARDS] + [(P("h1", 1), "impact"), (P("e1", 1), "impact"), (293.4, "whoosh")]
    out += [(p[0], "tick") for p in PIN] + [(b[0], "tick") for b in BIG] + [(r[0], "tick") for r in RECAP]
    return out
