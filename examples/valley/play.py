"""Headless D5 play checks. The extra throws live only in the test process."""
import math
import random
import sys
import time
from build import GAME, SEED, START, points, server, v


def check(call):
    def step(n):
        report = call("sim.step", ticks=n)
        assert not report["problems"], report["problems"]
        return report

    def find(**criteria):
        return call("world.query", **criteria)["matches"]

    def ground(places):
        return [a["height"] for a in call("ground.at", places=places)["places"]]

    def inspect(who):
        return call("world.inspect_entity",entity_id=who)["snapshot"]

    def eye():
        return call("render.screenshot",width=32,height=18,image=False)["camera_position"]

    call("project.load_game", path=GAME)
    controls = {c["control"] for c in call("sim.list_controls")["controls"]}
    assert {"w", "s", "mouse_x", "mouse_y", "pad_right_x", "pad_right_y"} <= controls, controls
    # Check the whole pad, down to each metre vertex and its edges.
    for x in range(-30,31):
        assert set(ground(points(*[(x,z) for z in range(-30,31)]))) == {0}
    start = time.perf_counter()
    step(1199)
    assert eye() == find(name="Crane")[0]["position"]
    step(1)
    assert eye() == find(name="Eye")[0]["position"]
    print(f"Flight and two camera checks {(time.perf_counter()-start)*1000/1200:.3f} ms/tick")
    # A saved plume, shower of sparks and falling leaves have the same future.
    saved = call("scene.save", voxels=True)["scene"]
    assert len(saved["live_emitters"]) == 3

    def after():
        result = step(30)
        shot = call("render.screenshot", width=192, height=108, image=False)
        return result["world_hash"], result["physics_hash"], shot["pixel_hash"]

    expected = after()
    call("scene.load", scene=saved)
    assert after() == expected
    call("scene.load", scene=saved)
    print("Saved at handoff, same hashes 30 ticks later", expected)
    for direction, end in ((-1,0),(1,START)):
        call("sim.set_input", name="move_z", value=direction)
        worst = 0
        for i in range(106):
            result = step(12)
            p = find(name="Walker")[0]["position"]
            y, = ground(points((p["x"],p["z"])))
            worst = max(worst,abs(y-p["y"]))
            assert abs(p["y"]-y)<.18 and abs(p["x"])<.1, p
        print("Walker",result["tick"],p,"max foot error",round(worst,4))
        assert abs(p["z"]-end)<.65
    call("sim.set_input", name="move_z", value=0)

    # First a light strike, then a log's worth of momentum against the same aspen.
    tree = find(tag="tree",near=v(-6,23,97),limit=1)[0]
    def throw(name, p, velocity, mass, shape):
        return call("world.spawn",name=name,position=p,tag="throw",components=dict(
            collider=dict(shape=shape),rigid_body=dict(mass=mass,linear_vel=velocity,ccd=True,restitution=.24),
            mesh_renderer=dict(mesh_asset="sphere" if "Sphere" in shape else "cube",
                               bounds_half_extents=v(.23,.23,.23))))["entity_u64"]

    p = tree["position"]
    for mass in (1, 65):
        throw("Strike",v(p["x"],p["y"],p["z"]+4),v(0,0,-19),mass,dict(Sphere=dict(radius=.23)))
        step(32)
        body = inspect(tree["entity_u64"])["rigid_body"]
        assert body["is_kinematic"] == (mass==1), body
    step(250)
    q = inspect(tree["entity_u64"])["transform"]["rotation"]
    up = 1-2*(q["x"]**2+q["z"]**2)
    print("Fallen trunk vertical component",up)
    assert abs(up)<.36

    rng = random.Random(SEED)
    for i in range(98):
        x,z = (i%14-6)*3, (i//14-3)*4
        angle = math.tau * i/98
        speed = rng.uniform(9,22)
        shape = dict(Sphere=dict(radius=.23)) if i%2 else dict(Box=dict(half_extents=v(.23,.23,.23)))
        throw("Stone",v(x,2,z),v(speed*math.sin(angle),rng.uniform(4,14),speed*math.cos(angle)),8,shape)
    outside, smallest = set(), math.inf
    for _ in range(80):
        step(6)
        objects = find(tag="throw", limit=100)
        assert len(objects)==100
        positions = [o["position"] for o in objects]
        heights = ground(points(*[(p["x"],p["z"]) for p in positions]))
        for obj,p,h in zip(objects,positions,heights):
            assert h is not None and p["y"]>h,(obj,h)
            smallest = min(smallest,p["y"]-h)
            if max(abs(p["x"]),abs(p["z"]))>30:
                outside.add(obj["entity_u64"])
    print("100 thrown,",len(outside),"beyond the yard, minimum centre clearance",smallest)
    assert len(outside)>50


if __name__ == "__main__":
    with server(sys.argv[1]) as rpc:
        check(rpc)
