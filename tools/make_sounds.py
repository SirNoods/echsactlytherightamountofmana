#!/usr/bin/env python3
"""Synthesises the sound effects. Standard library only."""
import math
import random
import struct
import wave
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "client" / "assets"
RATE = 22050
rnd = random.Random(3)


def sweep(f0, f1, secs, vol=.4, shape="square", decay=3.0, wobble=0.0):
    out, phase = [], 0.0
    n = int(secs * RATE)
    for i in range(n):
        t = i / n
        f = f0 * (f1 / f0) ** t * (1 + wobble * math.sin(i / RATE * 60))
        phase += f / RATE
        if shape == "square":
            v = 1 if phase % 1 < .5 else -1
        elif shape == "tri":
            v = 4 * abs(phase % 1 - .5) - 1
        else:
            v = math.sin(phase * math.tau)
        out.append(v * vol * min(1, i / 60) * math.exp(-decay * t) * min(1, (n - i) / 200))
    return out


def noise(secs, vol=.4, step0=1, step1=12, decay=4.0):
    n, out, v, left = int(secs * RATE), [], 0, 0
    for i in range(n):
        if left <= 0:
            v, left = rnd.uniform(-1, 1), step0 + (step1 - step0) * i / n
        left -= 1
        out.append(v * vol * math.exp(-decay * i / n) * min(1, (n - i) / 200))
    return out


def mix(*parts):
    out = []
    for start, samples in parts:
        a = int(start * RATE)
        out += [0] * (a + len(samples) - len(out))
        for i, v in enumerate(samples):
            out[a + i] += v
    return out


def notes(freqs, gap, secs, **kw):
    return mix(*[(i * gap, sweep(f, f, secs, **kw)) for i, f in enumerate(freqs)])


SOUNDS = {
    "drink": mix((0, sweep(180, 420, .09, shape="sine", vol=.6)), (.1, sweep(220, 520, .1, shape="sine", vol=.6))),
    "draw": noise(.07, .22, 1, 3),
    "click": sweep(520, 700, .04, .2),
    "cast": mix((0, noise(.3, .18, 6, 1, 1.5)), (0, sweep(220, 880, .3, .2, "tri", 1))),
    "fire": mix((0, noise(.45, .55, 3, 30)), (0, sweep(160, 40, .35, .4, "tri"))),
    "ice": notes([1568, 2093, 1318, 1760], .04, .25, vol=.2, shape="tri", decay=5),
    "electric": mix((0, noise(.3, .4, 1, 4)), (0, sweep(1400, 90, .3, .22, wobble=.4))),
    "shield": notes([392, 587, 784], .04, .35, vol=.25, shape="tri", decay=4),
    "heal": notes([523, 659, 784, 1047], .07, .3, vol=.25, shape="sine"),
    "drain": sweep(500, 70, .5, .25, wobble=.15, decay=1.5),
    "hurt": mix((0, sweep(240, 80, .18, .35)), (0, noise(.1, .3))),
    "turn": notes([659, 988], .09, .3, vol=.22, shape="tri"),
    "event": notes([220, 277, 330, 440], .1, .6, vol=.22, shape="tri", decay=2),
    "out": mix((0, sweep(400, 50, .8, .3, wobble=.1, decay=1.5)), (.1, noise(.6, .3, 4, 40))),
    "win": notes([523, 523, 523, 659, 784, 1047], .12, .4, vol=.2, decay=2.5),
    "wind": [v * math.sin(math.pi * min(1, i / 48000)) for i, v in enumerate(mix(
        (0, noise(2.2, .5, 9, 5, .3)), (0, sweep(300, 520, 2.2, .1, "sine", .3, .1))))],
    "rumble": mix((0, noise(1.8, .8, 40, 90, 1)), (0, sweep(60, 32, 1.8, .4, "tri", 1))),
    "thunder": mix((0, noise(.12, .7, 1, 3)), (.05, noise(1.3, .8, 12, 70, 3)), (0, sweep(900, 60, .2, .25))),
    "curse": mix((0, sweep(110, 82, 1.2, .3, "tri", 1.2, .03)), (0, sweep(156, 116, 1.2, .25, "tri", 1.2, .04))),
}
for name, samples in SOUNDS.items():
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in samples))
