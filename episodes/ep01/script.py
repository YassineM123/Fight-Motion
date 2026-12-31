"""FROM ZERO TO BOXER - Episode 01: narration and section plan (single source for voice, subtitles, graphics, animation).

Each line: id, start time in the episode (s), text. "|" splits a line into phrases, "|0.5|" sets the pause after the
phrase (default 0.22 s). `speed` is the speaking rate. Phrases are the units of the subtitles.
"""
TITLE = "From Zero to Boxer"
FPS, DURATION = 30, 300.0
SECTIONS = [
    {"id": "hook", "t0": 0.0, "t1": 15.0, "chapter": "The mistake most beginners make"},
    {"id": "intro", "t0": 15.0, "t1": 30.0, "chapter": "What you will learn"},
    {"id": "stance", "t0": 30.0, "t1": 80.0, "chapter": "1. Boxing stance", "number": "01", "name": "STANCE"},
    {"id": "footwork", "t0": 80.0, "t1": 125.0, "chapter": "2. Footwork", "number": "02", "name": "FOOTWORK"},
    {"id": "guard", "t0": 125.0, "t1": 165.0, "chapter": "3. The guard", "number": "03", "name": "THE GUARD"},
    {"id": "punches", "t0": 165.0, "t1": 220.0, "chapter": "4. Jab and cross", "number": "04", "name": "JAB + CROSS"},
    {"id": "challenge", "t0": 220.0, "t1": 275.0, "chapter": "Train with me: 3 rounds"},
    {"id": "recap", "t0": 275.0, "t1": 290.0, "chapter": "Recap"},
    {"id": "end", "t0": 290.0, "t1": 300.0, "chapter": "Next: Master Your Defense"},
]
L = []


def line(id, t, text, speed=1.0):
    L.append({"id": id, "t": t, "text": text, "speed": speed})


# hook (wording of the brief)
line("h1", 0.15, "Most beginners think boxing starts with throwing punches. |0.30| They're wrong.", 1.08)
line("h2", 4.6, "Before you can move like a fighter, | you need to master four fundamentals.", 1.13)
line("h3", 8.9, "Give me five minutes, | and I'll show you where to start.", 1.08)
line("h4", 11.95, "Stance. |0.16| Footwork. |0.16| Guard. |0.16| Punches.", 1.08)
# introduction
line("i1", 15.5, "Welcome to Fight Motion. | This is episode one: |0.12| From Zero to Boxer.")
line("i2", 20.4, "You'll see every technique from every angle, | including the mistakes almost everyone makes.")
line("i3", 26.1, "And stay with me, |0.12| because at the end, we train together.")
# stance
line("s1", 30.9, "Fundamental number one: your stance. | Everything in boxing is built on it.")
line("s2", 36.2, "Set your feet about shoulder-width apart. | Now step your lead foot forward. |0.3| If you're right-handed, that's your left.")
line("s3", 44.4, "Turn your feet slightly to the side, | lift your back heel, | and soften your knees.")
line("s4", 50.0, "Keep your weight in the middle, | about half on each leg.")
line("s5", 54.6, "Now, from the front. | See the space between the feet? | That's your base. |0.3| Don't stand on one line, like you're on a tightrope.")
line("s6", 63.4, "Here's the mistake. | Feet together, | knees locked, | chin up. |0.3| One small push, | and the balance is gone.")
line("s7", 71.3, "Same push, | proper stance. |0.35| Solid.")
line("s8", 74.9, "Try it right now. | You should feel like a loaded spring, | not a statue.")
# footwork
line("f1", 80.9, "Number two: footwork. | And one rule covers every direction.")
line("f2", 85.2, "The foot closest to where you're going | moves first. | The other one follows.")
line("f3", 90.2, "Going forward? | Lead foot, | then back foot. |0.45| Going backward? | Back foot, | then lead foot.")
line("f4", 97.5, "To your left, | the left foot goes first. |0.40| To your right, | the right foot goes first.")
line("f5", 103.9, "Keep every step short, | and finish in the same stance you started in.")
line("f6", 108.9, "Most beginners do this. | Their feet cross, | or come together. |0.3| And for that moment, | they have no base at all.")
line("f7", 117.0, "So think: small, |0.15| quiet, |0.15| balanced. |0.35| If your feet are in the right place, | your punches will be too.")
# guard
line("g1", 125.9, "Number three: the guard. | Your hands have two jobs, | and the first one is protecting you.")
line("g2", 132.2, "Both gloves up by your chin. | Elbows close to your ribs. | Chin down, | eyes forward.")
line("g3", 139.0, "Now watch what happens when the hands drop. |0.35| The whole head is open.")
line("g4", 144.4, "Hands up, | same punch. |0.35| Now it has nowhere to go.")
line("g5", 149.0, "And the second job? | Coming home. | After every punch, | the glove goes straight back to your chin.")
line("g6", 156.0, "Punch, | and return. |0.45| Punch, | and return. |0.35| That habit separates a boxer | from someone who just swings.")
# jab and cross
line("p1", 165.9, "Number four. | Now we punch. |0.3| The jab is your lead hand.")
line("p2", 170.7, "It leaves from the chin, | travels in a straight line, | and the palm turns down at the end.")
line("p3", 176.3, "Your shoulder comes up to cover your chin, | and the other hand stays home.")
line("p4", 181.3, "In slow motion. |0.4| Extend. |0.7| Turn. |0.7| And back.")
line("p5", 187.0, "The cross is your rear hand, | and its power comes from the floor.")
line("p6", 191.2, "Watch the order. |0.4| Foot. |0.45| Hip. |0.45| Shoulder. |0.45| Hand.")
line("p7", 197.6, "The common mistake? | Throwing only the arm, | and falling in behind it. |0.3| Stay over your own feet.")
line("p8", 205.0, "Now put them together. | Jab, |0.12| cross. |0.5| One, |0.12| two.")
line("p9", 211.0, "Stay relaxed between punches, | and breathe out on each one. |0.3| Speed comes later. | Clean comes first.")
# challenge
line("c1", 220.4, "Your turn. | Three rounds, twelve seconds each. | Make some space, | and go at your own pace.")
line("c2", 227.3, "Round one: move.")
line("c2a", 229.6, "Forward."); line("c2b", 232.2, "And back."); line("c2c", 234.9, "Left."); line("c2d", 237.4, "And right.")
line("c3", 241.4, "Good. | Round two: | add the jab.")
line("c3a", 245.2, "Jab. | Back to your chin."); line("c3b", 249.6, "Again. | Shoulder up."); line("c3c", 253.6, "Relax. | Last one.")
line("c4", 256.9, "Round three: | jab, cross.")
line("c4a", 260.2, "One, two. | Turn that hip."); line("c4b", 264.4, "Hands come home."); line("c4c", 268.0, "Breathe. | Finish strong.")
line("c5", 271.8, "Time! |0.3| Nice work.")
# recap
line("r1", 275.4, "So, lock it in. | A stance that keeps you balanced. | Footwork that never crosses. | "
                  "A guard that always comes home. | And punches that start from the floor.")
# ending
line("e1", 290.2, "Every champion started with these four basics. | Subscribe, | and join me for episode two: |0.12| Master Your Defense. |0.3| Keep moving.", 1.03)
