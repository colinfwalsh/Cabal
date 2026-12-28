#!/usr/bin/env python3
"""Writes the sounds of the yard that the engine can't know from its physics: the wind in the trees, the door on its rail,
the switch and the hum of the lamps, the fuse, the hammer and the bell of the tower clock. Every sample is computed. The
horn and the presses come with the people, from examples/millhands.

    examples/load_bearing/make_sounds.py [FOLDER]
"""

import importlib.util
import math
import os
import random
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
found = importlib.util.spec_from_file_location("millhands_sounds", os.path.join(HERE, "..", "millhands", "make_sounds.py"))
theirs = importlib.util.module_from_spec(found)
found.loader.exec_module(theirs)
RATE, hiss, smooth = theirs.RATE, theirs.hiss, theirs.smooth
SEED = 1876


def times(seconds):
    return ((n, n / RATE) for n in range(int(seconds * RATE)))


def wave_of(hertz, t):
    return math.sin(2 * math.pi * hertz * t)


def ringing(parts, t):
    """The parts of something that was struck, as (hertz, loudness, how much of it is gone after one second)."""
    return sum(loud * wave_of(hertz, t) * math.exp(-t * fades) for hertz, loud, fades in parts)


def wind(rng, seconds=8.0, over=1.0):
    """Air in the leaves, in gusts. It is a loop: the gusts come round in it a whole number of times, and its last second
    goes over into its first."""
    low, leaves, thin = (hiss(rng, seconds + over, *band) for band in ((60, 260), (350, 1500), (1800, 4200)))
    long = int(seconds * RATE)
    out = []
    for n, t in times(seconds):
        turn = 2 * math.pi * t / seconds
        gust = 0.65 + 0.2 * math.sin(turn) + 0.15 * math.sin(2 * turn + 1.3) + 0.08 * math.sin(5 * turn + 0.4)  # Never still.
        k = min(1.0, t / over)
        into, off = math.sin(math.pi / 2 * k), math.cos(math.pi / 2 * k)

        def air(band):
            return band[n] if k >= 1 else into * band[n] + off * band[n + long]

        out.append(gust * (1.1 * air(low) + (0.4 + gust) * air(leaves) + gust * gust * 0.8 * air(thin)))
    return out


def door(rng, rolls):
    """Boards on two small wheels: they rattle along the rail for so many seconds and knock against its end."""
    low, high, out = hiss(rng, rolls + 0.35, 50, 260), hiss(rng, rolls + 0.35, 500, 2600), []
    for n, t in times(rolls + 0.35):
        run = smooth(t / 0.1) * smooth((rolls - t) / 0.05)
        joint = math.exp(-((t * 7.5) % 1) * 11)
        value = run * (3.2 * low[n] + (0.4 + 1.1 * joint) * high[n])
        if t >= rolls:
            after = t - rolls
            value += ringing(((118, 0.9, 22), (263, 0.6, 28), (471, 0.35, 36)), after) + 1.3 * high[n] * math.exp(-after * 60)
        out.append(value * smooth((rolls + 0.35 - t) / 0.05))
    return out


def switch(rng, seconds=0.25):
    """A knife switch: the blade goes between its springs, and the handle knocks against the board."""
    noise, out = hiss(rng, seconds, 1200, 7000), []
    for n, t in times(seconds):
        value = 0.0
        for at, loud in ((0.0, 0.55), (0.035, 1.0)):
            if t >= at:
                after = t - at
                value += loud * (ringing(((210, 0.7, 45), (1870, 0.35, 55), (3140, 0.25, 70)), after) + 1.2 * noise[n] * math.exp(-after * 220))
        out.append(value * smooth((seconds - t) / 0.03))
    return out


def hum(rng, seconds=1.0):
    """What a filament and its holder make of alternating current of 50 hertz. A loop, because every part fits into it."""
    return [sum(loud * wave_of(hertz, t + hertz * 0.0007) for hertz, loud in ((100, 1.0), (200, 0.5), (300, 0.3), (400, 0.12), (600, 0.08))) for _, t in times(seconds)]


def fuse(rng, seconds=1.0):
    """Black powder that burns through a cord: a hiss that gets sharper, and sparks in it."""
    air, spark, out, now = hiss(rng, seconds, 1300, 8000), hiss(rng, seconds, 2500, 9000), [], 0.0
    for n, t in times(seconds):
        now = 1.0 if rng.random() < 90 / RATE else now * math.exp(-900 / RATE)
        out.append(smooth(t / 0.05) * smooth((seconds - t) / 0.01) * ((0.45 + 0.35 * t) * air[n] + 1.6 * now * spark[n]))
    return out


def knock(rng, seconds=0.3):
    """The hammer on a board."""
    dull, out = hiss(rng, seconds, 200, 2200), []
    for n, t in times(seconds):
        out.append(smooth(t / 0.0008) * smooth((seconds - t) / 0.05) * (
            ringing(((172, 1.0, 24), (388, 0.6, 30), (742, 0.35, 40), (1290, 0.2, 55)), t) + 1.6 * dull[n] * math.exp(-t * 130)))
    return out


def clang(rng, seconds=1.6):
    """The hammer on a plate of iron that hangs from its hinges."""
    dull, out = hiss(rng, seconds, 800, 6000), []
    # The modes of a plate lie as close at the top as at the bottom, and the high ones are gone first.
    parts = [(hertz * rng.uniform(0.97, 1.03), 1 / (1 + k * 0.22), 3.2 + hertz / 420) for k, hertz in enumerate(range(131, 4200, 214))]
    for n, t in times(seconds):
        out.append(smooth(t / 0.0005) * smooth((seconds - t) / 0.2) * (ringing(parts, t) + 1.5 * dull[n] * math.exp(-t * 160)))
    return out


def bell(rng, seconds=5.5):
    """A bell of 70 cm, struck once by the clock. Each part is two that differ by less than a hertz, so it beats."""
    parts = [(264, 0.5, 0.7), (531, 0.75, 1.1), (633, 0.6, 1.3), (795, 0.3, 2.0), (1062, 0.8, 2.1), (1340, 0.25, 3.4), (1593, 0.35, 3.6), (2230, 0.22, 5.5), (2920, 0.12, 8.0)]
    parts = [(hertz + side * 0.35, loud / 2, fades) for hertz, loud, fades in parts for side in (-1, 1)]
    tap = hiss(rng, seconds, 1500, 6000)
    return [smooth(t / 0.001) * smooth((seconds - t) / 1.0) * (ringing(parts, t) + 0.6 * tap[n] * math.exp(-t * 150)) for n, t in times(seconds)]


# The door opens and shuts as long as its clips in build.py take. Every second sample is enough for what has no high tones.
SOUNDS = {"wind": (wind, 2), "door shuts": (lambda rng: door(rng, 0.8), 1), "door opens": (lambda rng: door(rng, 1.2), 1),
          "switch": (switch, 1), "hum": (hum, 2), "fuse": (fuse, 1), "knock": (knock, 1), "clang": (clang, 1), "bell": (bell, 2)}


def path_of(name):
    return f"sounds/{name.replace(' ', '_')}.wav"


def main(folder):
    """Writes the files into the folder "sounds" there and says how long each of them is."""
    os.makedirs(os.path.join(folder, "sounds"), exist_ok=True)
    seconds = {}
    for name, (sound, each) in SOUNDS.items():
        samples = sound(random.Random(SEED))[::each]
        most = max(abs(value) for value in samples)
        with wave.open(os.path.join(folder, path_of(name)), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE // each)
            file.writeframes(b"".join(struct.pack("<h", round(value / most * 26_000)) for value in samples))
        seconds[name] = len(samples) * each / RATE
    return seconds


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else HERE))
