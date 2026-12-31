#!/usr/bin/env python3
"""Check the player's view of the four heavily loaded posts in shot 4.

    python3 scripts/check_demo_posts.py build/cabal_cli --pictures build/posts
"""
import argparse
import base64
from pathlib import Path

from check_demo import Course, Engine

# From left to right through the door, the back row between the front two.
POSTS = ("B2", "B3", "C3", "C2")


def check_frame(engine, tick, width, height, pictures):
    frame = engine.call("render.screenshot", width=width, height=height, post_fx=True, image=bool(pictures))
    if pictures:
        (pictures / f"loads-{tick}-{width}x{height}.png").write_bytes(base64.b64decode(frame["png_base64"]))
    by_name = {entry["name"]: entry for entry in frame["entities"]}
    posts = [by_name[f"Gauge 0{place}"] for place in POSTS]
    print(tick, f"{width}x{height}", "visible", *(f"{name} {p['visible_fraction']:.1%}" for name, p in zip(POSTS, posts)))
    right = 0
    for p in posts:
        mesh = engine.call("world.inspect_entity", entity_id=p["entity_id"])["snapshot"]["mesh_renderer"]
        color = mesh["color"]
        assert color["r"] > 4 * max(color["g"], color["b"]), (p["name"], color)
        # The outline is measured before the UI. Leave room for the legend and instructions.
        box = p["screen_box"]
        assert box and p["visible_fraction"] == 1, p
        assert height * 0.18 < box["min_y"] < box["max_y"] < height * 0.82, p
        assert box["max_y"] - box["min_y"] >= height * 0.15, p
        assert box["max_x"] - box["min_x"] >= height * 0.03, p
        assert right + height * 0.01 <= box["min_x"] and box["max_x"] < width - height * 0.01, p
        right = box["max_x"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    course = Course()
    start = max(end for name, end in course.shots if name.startswith("3:"))
    release = next(one["tick"] for one in course.inputs
                   if one["tick"] > start and one.get("name") == "loads" and one["value"] == 0)
    engine = Engine(args.binary)
    try:
        # Include the short look while the charges are locked, then the long hold.
        for tick, answer, _ in course.play(engine, 60, until=release):
            assert not answer["problems"], (tick, answer["problems"])
            if release - 120 <= tick and (tick % 60 == 0 or tick == release):
                for width, height in ((960, 540), (540, 960)):
                    check_frame(engine, tick, width, height, args.pictures)
        assert engine.story("view") == "loads"

        def player_view():
            assert engine.story("view") == ""
            for name in ("Eye", "Crane"):
                entity = engine.call("world.query", name=name)["matches"][0]["entity_u64"]
                camera = engine.call("world.inspect_entity", entity_id=entity)["snapshot"]["camera"]
                assert camera["active"] == (name == "Eye"), (name, camera)

        def press(name, value):
            engine.call("sim.set_input", name=name, value=value)
            result = engine.call("sim.step", ticks=1)
            assert not result["problems"], result["problems"]

        press("loads", 0)
        player_view()
        press("loads", 1)
        assert engine.story("view") == "loads"
        press("ahead", -1)
        player_view()
        press("loads", 0)
        press("loads", 1)
        player_view()
    finally:
        engine.end()


if __name__ == "__main__":
    main()
