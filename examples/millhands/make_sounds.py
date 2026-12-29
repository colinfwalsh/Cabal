#!/usr/bin/env python3
"""Writes the sounds of the mill that aren't blows: the horn, the side door and the presses. Every sample is computed.

    examples/millhands/make_sounds.py [FOLDER]
"""

import math
import os
import random
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
RATE = 22_050
SEED = 7


def smooth(k):
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def hiss(rng, seconds, low, high):
    """Noise between two frequencies, in hertz: two filters of one step each."""
    out, slow, slower = [], 0.0, 0.0
    a, b = 1 - math.exp(-2 * math.pi * high / RATE), 1 - math.exp(-2 * math.pi * low / RATE)
    for _ in range(int(seconds * RATE)):
        slow += a * (rng.uniform(-1, 1) - slow)
        slower += b * (slow - slower)
        out.append(slow - slower)
    return out


def horn(rng, seconds=3.4):
    """A steam whistle with three pipes. It rises to its pitch with the pressure and sinks again with it."""
    steam, out = hiss(rng, seconds, 900, 5000), []
    pipes = [(233.1, 1.0), (293.7, 0.8), (349.2, 0.65)]
    turns = [0.0] * len(pipes)
    for n in range(int(seconds * RATE)):
        t = n / RATE
        press = smooth(t / 0.22) * smooth((seconds - t) / 0.7)
        pitch = 0.86 + 0.14 * press + 0.003 * math.sin(2 * math.pi * 5.3 * t)
        value = 0.0
        for k, (hertz, loud) in enumerate(pipes):
            turns[k] += hertz * pitch / RATE
            a = 2 * math.pi * turns[k]
            value += loud * (math.sin(a) + 0.35 * math.sin(2 * a) + 0.22 * math.sin(3 * a) + 0.08 * math.sin(5 * a))
        out.append(press * (0.26 * value + 0.5 * steam[n]))
    return out


def door(rng, seconds=1.9):
    """A heavy leaf on iron rollers: a rumble, the joints of the rail, a squeal, and the stop at the end."""
    low, high, out = hiss(rng, seconds, 30, 160), hiss(rng, seconds, 300, 1400), []
    turn, rolls = 0.0, 1.55
    for n in range(int(seconds * RATE)):
        t = n / RATE
        run = smooth(t / 0.25) * smooth((rolls - t) / 0.12)
        turn += (610 + 70 * math.sin(2 * math.pi * 1.7 * t)) / RATE
        joint = math.exp(-((t * 5.2) % 1) * 14)
        stop = math.exp(-(t - rolls) * 16) if t >= rolls else 0.0
        thud = stop * (math.sin(2 * math.pi * 74 * (t - rolls)) + 0.6 * math.sin(2 * math.pi * 131 * (t - rolls)))
        out.append(run * (5.0 * low[n] + (0.5 + 1.4 * joint) * high[n] + 0.05 * math.sin(2 * math.pi * turn)) + 0.9 * thud + 1.2 * stop * high[n])
    return out


def press(rng, seconds=0.5):
    """Iron on iron, with a block below that swallows most of it."""
    dull, out = hiss(rng, seconds, 200, 2500), []
    rings = [(142, 0.9, 18), (387, 0.45, 15), (911, 0.25, 11), (1543, 0.16, 13), (2377, 0.1, 17)]
    for n in range(int(seconds * RATE)):
        t = n / RATE
        value = sum(loud * math.sin(2 * math.pi * hertz * t) * math.exp(-t * fades) for hertz, loud, fades in rings)
        out.append(smooth(t / 0.002) * smooth((seconds - t) / 0.05) * (value + 2.0 * dull[n] * math.exp(-t * 45)))
    return out


SOUNDS = {"horn": horn, "door": door, "press": press}


def main(folder, names=tuple(SOUNDS)):
    """Writes the files with these names and says how long each of them is."""
    os.makedirs(folder, exist_ok=True)
    seconds = {}
    for name in names:
        samples = SOUNDS[name](random.Random(SEED))
        most = max(abs(value) for value in samples)
        with wave.open(os.path.join(folder, f"{name}.wav"), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes(b"".join(struct.pack("<h", round(value / most * 26_000)) for value in samples))
        seconds[name] = len(samples) / RATE
    return seconds


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "sounds")))
