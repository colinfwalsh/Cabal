"""Draw the approach and two close views through the software renderer."""
import base64
import sys
import time
from pathlib import Path
from build import GAME, server, v


def main(binary, folder):
    folder.mkdir(exist_ok=True, parents=True)
    with server(binary) as call:
        start = time.perf_counter()
        call("project.load_game", path=GAME)
        print(f"load {(time.perf_counter()-start)*1000:.1f} ms")
        tick = 0

        def shoot(name, target, **extra):
            nonlocal tick
            if target > tick:
                result = call("sim.step", ticks=target-tick)
                assert not result["problems"], result["problems"]
                tick = target
            before = time.perf_counter()
            shot = call("render.screenshot", width=800, height=450, **extra)
            elapsed = 1000*(time.perf_counter()-before)
            (folder/f"{name}.png").write_bytes(base64.b64decode(shot["png_base64"]))
            print(name, tick, shot["camera_position"], f"{elapsed:.1f} ms", shot["pixel_hash"], flush=True)

        shoot("dawn", 0)
        print(f"through first picture {(time.perf_counter()-start)*1000:.1f} ms")
        shoot("approach", 600)
        shoot("walk", 1201)
        for name,x,z,h in [("kiln",9,34,8),("leaves",-6,97,4)]:
            y = call("ground.at", places=[dict(x=x,z=z)])["places"][0]["height"] + h
            shoot(name, tick, **{"from": dict(position=v(x+4,y+1,z+6),target=v(x,y,z),fov_deg=52)})
        call("sim.set_input", name="move_z", value=-1)
        shoot("road", 1810)
        shoot("yard", 2350)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
