#!/usr/bin/env python3
"""Plays the story of the mill once, with the inputs that a player has, and films it: 40 seconds with 30 pictures each.

    examples/millhands/film.py build/cabal_cli build/millhands-film              # 1,200 pictures and sound.wav
    examples/millhands/film.py build/cabal_cli build/millhands-film --every 30   # a picture every half second, to try something

Any program that makes a film of numbered pictures and a sound can put them together, for example
ffmpeg -framerate 30 -i DIR/%06d.png -i DIR/sound.wav film.mp4
"""

import argparse
import array
import base64
import json
import os
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

from build import GAME, Engine, at  # noqa: E402

TICKS = 60  # In a second.
BEFORE = 300  # Ticks that pass before the film begins, so that everybody is in the middle of something.
LOUDER = 9  # Steps and presses are quiet beside the horn. Before something loud the gain gives way, see `louder`.

# From which second on the camera goes from where to where, and at what it looks at the start and at the end.
# None is the view of the player. BOARD are the shots that show the texts on the screen.
SHOTS = [
    (0.0, (-8.8, 3.0, -8.9), (-7.4, 2.7, -8.7), (1.5, 0.6, 0.5), (2.2, 0.6, -0.5)),
    (4.6, (0.4, 1.8, -5.5), (1.0, 1.75, -5.1), (4.6, 0.9, -3.4), (4.6, 0.9, -1.6)),
    (8.4, (-5.6, 1.7, 5.2), (-4.7, 1.6, 5.4), (-2.6, 1.0, 8.6), (-1.4, 1.0, 8.6)),
    (11.4, (-5.7, 1.8, 1.7), (-5.4, 1.6, 2.0), (-4.0, 1.1, 4.2), (-4.1, 1.9, 4.2)),
    (14.3, None, None, None, None),
    (18.7, (8.8, 3.0, 4.6), (8.6, 2.9, 3.4), (-1.0, 0.7, -4.0), (-1.0, 0.7, -5.0)),
    (19.7, (5.6, 2.5, -17.0), (5.0, 2.3, -16.4), (0.0, 1.9, -10.5), (0.0, 1.6, -10.5)),
    (22.2, (-3.4, 2.3, -4.2), (-2.6, 2.3, -3.6), (0.4, 1.0, -9.6), (3.0, 1.0, -5.0)),
    (25.4, (6.9, 2.5, 0.4), (6.7, 2.5, 0.0), (8.6, 0.9, 4.2), (9.0, 0.9, 4.0)),
    (28.8, (17.0, 2.6, 0.0), (17.8, 2.8, 0.2), (10.5, 0.9, 4.2), (11.8, 0.9, 4.2)),
    (33.6, (32.5, 2.6, -0.5), (33.2, 2.8, 0.2), (25.0, 1.0, 3.4), (26.0, 1.0, 3.8)),
    (37.4, (-8.8, 3.0, -8.9), (-8.2, 2.9, -8.8), (1.5, 0.6, 0.5), (1.5, 0.6, 0.5)),
]
BOARD = (4, 11)
END = 40.0
# When what is pressed, and for how long.
INPUTS = [(14.9, "strike", 1, 0.05), (15.9, "yaw", -0.85, 1.3), (18.3, "horn", 1, 0.05), (20.0, "rubble", 1, 0.05)]


def between(one, other, part):
    return at(*(a + (b - a) * part for a, b in zip(one, other)))


def tick(second):
    return round(second * TICKS)


def louder(sound, channels, rate):
    """The sound with a gain of LOUDER, or with as much as leaves the loudest sample below 0.9. The gain falls by 2 dB in
    10 ms, ahead of what is loud, and comes back by 12 dB in a second, so that the shape of the waves stays as it was."""
    block = rate // 100 * channels
    gains = [min(LOUDER, 0.9 * 32768 / max(1, max(sound[i:i + block]), -min(sound[i:i + block]))) for i in range(0, len(sound), block)]
    for i in reversed(range(len(gains) - 1)):
        gains[i] = min(gains[i], gains[i + 1] * 10 ** (2 / 20))
    for i in range(1, len(gains)):
        gains[i] = min(gains[i], gains[i - 1] * 10 ** (0.12 / 20))
    edges = [gains[0], *(min(pair) for pair in zip(gains, gains[1:])), gains[-1]]
    made = array.array("h")
    for i, (start, end) in enumerate(zip(edges, edges[1:])):
        made.extend(round(s * (start + (end - start) * j / block)) for j, s in enumerate(sound[i * block:(i + 1) * block]))
    return made


class Film:
    def __init__(self, binary, folder, every):
        self.engine, self.folder, self.every = Engine(binary, "--project", HERE), folder, every
        self.call, self.now, self.eye = self.engine.call, 0, {}
        self.sound, self.fading = array.array("h"), array.array("h")
        with open(GAME) as file:
            self.call("scene.load", scene=json.load(file))
        self.step(BEFORE)
        self.camera = self.call("world.query", name="Eye")["matches"][0]["entity_u64"]

    def step(self, ticks):
        wrong = self.call("sim.step", ticks=ticks)["problems"]
        assert not wrong, wrong

    def draw(self, shot, part):
        _, start, end, look, look_end = shot
        smooth = part * part * (3 - 2 * part)
        view = {"camera_entity": self.camera} if start is None else {
            "from": {"position": between(start, end, smooth), "target": between(look, look_end, smooth), "fov_deg": 62}}
        seen = self.call("render.screenshot", width=640, height=360, post_fx=True, ui=SHOTS.index(shot) in BOARD, **view, **self.eye)
        self.eye = {"eye_was": seen["eye"]} if seen.get("eye") else {}
        with open(os.path.join(self.folder, f"{self.now // self.every:06}.png"), "wb") as file:
            file.write(base64.b64decode(seen["png_base64"]))

    def listen(self, shot, ticks):
        """What the camera hears in the ticks that come next. A copy of the game runs them ahead, and one tick more, which
        fades into the next part: at a cut the ears are suddenly somewhere else, and that would be a click."""
        name = "film.wav"
        place = {} if shot[1] is None else {"listener": {"position": at(*shot[1]), "look_at": at(*shot[3])}}
        self.call("project.listen", path=name, ticks=ticks + 1, most=0, **place)
        path = os.path.join(HERE, name)
        with wave.open(path) as file:
            self.shape = (file.getnchannels(), file.getsampwidth(), file.getframerate())
            samples = array.array("h", file.readframes(file.getnframes()))
        os.remove(path)
        fade, wanted = (round(count * self.shape[2] / TICKS) * self.shape[0] for count in (1, ticks))
        samples.extend([0] * (wanted + fade - len(samples)))
        for i, before in enumerate(self.fading):
            samples[i] = round(before + (samples[i] - before) * i / fade)
        self.sound.extend(samples[:wanted])
        self.fading = samples[wanted:wanted + fade]

    def play(self):
        cuts = [tick(shot[0]) for shot in SHOTS] + [tick(END)]
        presses = sorted([(tick(second), name, value) for second, name, value, _ in INPUTS] +
                         [(tick(second) + max(1, tick(held)), name, 0) for second, name, _, held in INPUTS])
        stops = sorted({*cuts, *(when for when, _, _ in presses)})
        for start, end in zip(stops, stops[1:]):
            for when, name, value in presses:
                if when == start:
                    self.call("sim.set_input", name=name, value=value)
            number = max(n for n, cut in enumerate(cuts) if cut <= start)
            shot = SHOTS[number]
            if cuts[number] == start:
                self.eye = {}
            self.listen(shot, end - start)
            while self.now < end:
                if self.now % self.every == 0:
                    self.draw(shot, (self.now - cuts[number]) / (cuts[number + 1] - cuts[number]))
                self.step(1)
                self.now += 1
        with wave.open(os.path.join(self.folder, "sound.wav"), "wb") as file:
            file.setnchannels(self.shape[0])
            file.setsampwidth(self.shape[1])
            file.setframerate(self.shape[2])
            file.writeframes(louder(self.sound, self.shape[0], self.shape[2]).tobytes())
        story = self.call("world.get_data", entity_id=self.call("world.query", name="Story")["matches"][0]["entity_u64"])["data"]
        print(f"{self.now // self.every} pictures. Inside at the end: {story['inside']}, near: {story['near']}")
        self.engine.end()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("folder", help="where the pictures and the sound go")
    parser.add_argument("--every", type=int, default=2, help="ticks from one picture to the next: 2 are 30 pictures a second")
    given = parser.parse_args()
    os.makedirs(given.folder, exist_ok=True)
    Film(given.binary, given.folder, given.every).play()
