#!/usr/bin/env python3
"""Build the valley with a local Cabal server. Run from the checkout with build/cabal_cli as argument."""
import json
import math
import random
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import models

HERE = Path(__file__).resolve().parent
GAME = "valley.game.json"
SEED = 53
START = 106
SECOND = 1_000_000_000


def v(x, y, z):
    return dict(x=x, y=y, z=z)


def points(*pairs):
    return [dict(x=x, z=z) for x, z in pairs]


@contextmanager
def server(binary):
    with subprocess.Popen([binary, "serve", "--project", HERE], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        def call(method, **params):
            request = dict(jsonrpc="2.0", id=1, method=method, params=params)
            process.stdin.write(json.dumps(request, allow_nan=False) + "\n")
            process.stdin.flush()
            answer = json.loads(process.stdout.readline())
            if "error" in answer:
                raise RuntimeError(f"{method} {str(params)[:240]} {answer['error']}")
            return answer["result"]
        try:
            yield call
        finally:
            process.stdin.close()


def landscape(call):
    call("world.spawn", name="Sun", components=dict(light=dict(kind="directional")))
    call("render.set_air", sky=dict(visibility_km=21), sun=dict(height_deg=14, compass_deg=338),
         haze=dict(density=.005, base=0, thins_over=32, forward=.58))
    call("render.set_post_fx", config=dict(exposure=2.35, bloom_intensity=.18, vignette_strength=.14,
                                          eye=dict(makes_up=.7, least=.1, most=18, glare=.13)))
    for name, metres in (("grass", 4), ("earth", 2), ("gravel", 2), ("rock", 5)):
        for suffix in ("", "_normal"):
            call("project.import_texture", path=f"textures/{name}{suffix}.png")
        call("material.set", name=name, color_texture=name, normal_texture=name+"_normal",
             repeat_m=metres, roughness=.94, normal_strength=.72)
    changes = [dict(name=f"Ridge {i}", hill=dict(x=x, z=z, radius=r, height=h))
               for i, (x, z, r, h) in enumerate([
                   (0,106,82,22), (130,0,111,53), (-190,-80,175,76),
                   (-80,-270,155,65), (170,-250,185,89), (312,160,155,81)])]
    changes += [
        dict(name="Ghyll", river=dict(points=points((-63,360),(-39,123),(-58,42),(-48,-36),(-113,-230)),
                                      width=12, depth=4, bank=15, material="gravel")),
        dict(name="Cart road", road=dict(points=points((33,215),(0,145),(0,120),(0,70),(0,10)),
                                          width=5, edge=5, smooth=34, material="earth")),
        dict(name="Mill yard", flat=dict(x=0,z=0,width=60,depth=60,height=0,edge=16,material="gravel"))]
    ground = dict(width=1000, depth=1000, seed=SEED, waves=[
        dict(height=19,length=175,octaves=4), dict(height=.65,length=9,octaves=3)],
        layers=[dict(material="grass"), dict(material="rock", least_slope=27),
                dict(material="earth", patches=10, share=.075), dict(material="gravel", high=-14)],
        changes=changes)
    call("ground.set", ground=ground)
    print(call("ground.get")["highest"], "m at the summit")


def box(x, y, z, offset=0):
    return dict(shape=dict(Box=dict(half_extents=v(x,y,z))), offset=v(0,offset,0))


def plant(call):
    rng = random.Random(SEED)
    trees = ("alder", "aspen")
    shapes = dict(alder=box(.23,4,.23), aspen=box(.23,4,.23), briar=box(.7,.46,.7,.46),
                  slate=box(1.2,.48,.83,.48), rail=box(.13,.68,1.5,.68), kiln=box(.95,4,.95,4))
    for name, collider in shapes.items():
        call("project.import_mesh", path=f"models/{name}.glb")
        components = dict(name=dict(name=name, tag="tree" if name in trees else name),
                          transform={}, mesh_renderer=dict(mesh_asset=name, wind=name in (*trees, "briar")),
                          collider=collider)
        if name in trees:
            components["rigid_body"] = dict(is_kinematic=True, mass=400, friction=.87, restitution=.04)
        call("world.register_prefab", prefab=dict(name=name, root_components=components))
    sites = [("aspen", -6, 97), ("alder", 6, 70), ("kiln", 9, 34)]
    sites += [("rail", x, z) for x in (-4,4) for z in range(33, 96, 3) if not (x < 0 and 60 < z < 70)]
    for _ in range(620):
        x, z = round(rng.uniform(-171,171),2), round(rng.uniform(-165,151),2)
        if abs(x) < 33 and abs(z) < 33 or abs(x) < 7 or -70 < x < -31:
            continue
        if any((x-u)**2+(z-w)**2 < 14 for _,u,w in sites):
            continue
        sites.append((rng.choice(("alder","alder","alder","aspen","briar","slate")),x,z))
    for _ in range(78):
        sites.append((rng.choice(("briar","slate")), rng.choice((-1,1))*rng.uniform(5,13), rng.uniform(35,121)))
    heights = call("ground.at", places=points(*[(x,z) for _,x,z in sites], (0,START)))["places"]
    # Adjacent spans share both endpoints. Rotation around x follows the gradient
    # and the longer diagonal leaves the horizontal distance at exactly 3 m.
    rails = [(x,z) for name,x,z in sites if name == "rail"]
    ends = call("ground.at", places=points(*[(x,z+d) for x,z in rails for d in (-1.5,1.5)]))["places"]
    spans = iter(zip(ends[::2], ends[1::2]))
    for (name,x,z), at in zip(sites, heights):
        if at["slope_deg"] > 37 and name in trees:
            name = "slate"
        scale = rng.uniform(.76,1.44) if name not in ("rail","kiln") else 1
        pos = v(x, at["height"] + (4*scale if name in trees else 0), z)
        who = call("world.instantiate_prefab", prefab_name=name, position=pos)["entity_u64"]
        if name == "rail":
            left, right = next(spans)
            y1, y2 = left["height"], right["height"]
            a = -math.atan2(y2-y1, 3)/2
            call("world.set_transform", entity_id=who, position=v(x,(y1+y2)/2,z),
                 scale=v(1,1,math.hypot(3,y2-y1)/3),
                 rotation=dict(x=math.sin(a),y=0,z=0,w=math.cos(a)))
        elif scale != 1:
            a = rng.uniform(-math.pi, math.pi)
            call("world.set_transform", entity_id=who, scale=v(scale,scale,scale),
                 rotation=dict(x=0,y=math.sin(a),z=0,w=math.cos(a)))
    print(len(sites), "instances")
    return heights[-1]["height"], heights[0]["height"], heights[2]["height"]


def weather(call, tree, kiln):
    for config in [
        dict(id="chimney", look="smoke", position=v(9,kiln+8.3,34), spawn_rate=6,
             shape=dict(Cone=dict(angle_deg=10, radius=.38)), speed_min=1.8,speed_max=2.4,
             gravity=v(.9,.16,0), drag=.23, size_start=.64,size_end=2.3,
             lifetime_min=4,lifetime_max=7,color_start=v(.19,.17,.15),color_end=v(.52,.49,.47)),
        dict(id="embers", look="spark", position=v(9,kiln+8.3,34), spawn_rate=18,
             shape=dict(Cone=dict(angle_deg=42,radius=.5)),speed_min=3,speed_max=7,gravity=v(1,-3,0),
             size_start=.076,size_end=.005,lifetime_min=.8,lifetime_max=2,
             color_start=v(12,4,.22),color_end=v(1,.08,0)),
        dict(id="autumn", look="leaf", position=v(-5,tree+5,97), spawn_rate=8,
             shape=dict(Box=dict(half_extents=v(1.6,1.1,1.2))),speed_min=.3,speed_max=1,
             gravity=v(1.25,-1.35,.4),drag=.37,turbulence_strength=.55,
             size_start=.19,size_end=.09,lifetime_min=3,lifetime_max=4,
             color_start=v(.91,.42,.04),color_end=v(.45,.18,.02))]:
        call("vfx.add_emitter", config=dict(config, seed=SEED, max_particles=64))


def rule(call, name, actions, **more):
    call("logic.add_rule", rule=dict(dict(id=name,on=dict(event="tick"),actions=actions), **more))


def flight_keys(path, column):
    """A cubic between waypoints, sharing a velocity at each join and stopping at the eye."""
    def speed(i):
        if i == len(path)-1:
            return 0
        a, b = path[max(0,i-1)], path[i+1]
        return (b[column]-a[column]) / (b[0]-a[0])

    keys = []
    for i, (a,b) in enumerate(zip(path, path[1:])):
        duration = b[0]-a[0]
        for frame in range(duration*5):
            t = frame / (duration*5)
            u = 1-t
            y = u*u*(1+2*t)*a[column] + t*t*(1+2*u)*b[column]
            y += duration*t*u*(u*speed(i)-t*speed(i+1))
            keys.append(dict(time_ns=a[0]*SECOND+frame*(SECOND//5), value=round(y,5)))
    keys.append(dict(time_ns=path[-1][0]*SECOND, value=path[-1][column]))
    return keys


def player(call, height):
    call("world.spawn", name="Walker", position=v(0,height+.04,START), components=dict(
        collider=dict(shape=dict(Capsule=dict(radius=.26,half_height=.64)), offset=v(0,.9,0)),
        rigid_body=dict(mass=72,friction=0,fixed_rotation=True,step_height=.35)))
    call("world.spawn", name="Eye", components=dict(camera=dict(active=False,fov_deg=61)))
    ready = [dict(check="tick",op=">=",value=1200)]
    rule(call, "land", [dict(action="set_component",target="name:"+name,component="camera",value=dict(active=on))
                        for name,on in (("Crane",False),("Eye",True))], when=ready, once=True)
    rule(call, "look", [dict(action="teleport",to="name:Walker",at=v(0,1.66,0)),
                        dict(action="turn",input="look_x",speed=110),
                        dict(action="turn",axis="pitch",input="look_y",speed=100,lowest=-78,highest=78)],
         each="name:Eye", when=ready)
    rule(call, "walk", [dict(action="drive",facing="name:Eye",speed=5)], each="name:Walker", when=ready)
    rule(call, "uproot", [dict(action="set_component",component="rigid_body",
                               value=dict(is_kinematic=False,angular_vel=v(1.05,0,.3)))],
         on=dict(event="touch_began",a="tag:tree",b="*",min_impulse=480), once=True)
    # The last eye position and direction meet those of the walker.
    path = [(0, -68,91,221,-15,-16), (5,-32,68,177,-10,-19), (10,-9,47,135,-4,-14),
            (15,-2,height+9,114,-1,-9), (19,0,height+2,106.4,0,-1), (20,0,height+1.66,START,0,0)]
    pitch = math.radians(path[0][-1]/2)
    yaw = math.radians(path[0][-2]/2)
    rotation = dict(x=math.sin(pitch)*math.cos(yaw), y=math.cos(pitch)*math.sin(yaw),
                    z=-math.sin(pitch)*math.sin(yaw), w=math.cos(pitch)*math.cos(yaw))
    crane = call("world.spawn", name="Crane", components=dict(camera=dict(fov_deg=61),
                 transform=dict(position=v(*path[0][1:4]),rotation=rotation)))["entity_u64"]
    props = ["position.x","position.y","position.z","rotation.yaw","rotation.pitch"]
    tracks = [dict(target_entity=crane, property=prop, keyframes=flight_keys(path, i))
              for i, prop in enumerate(props, 1)]
    call("media.add_clip", clip=dict(name="First light",duration_ns=20*SECOND,tracks=tracks))


def main(binary):
    models.make()
    with server(binary) as call:
        landscape(call)
        start, tree, kiln = plant(call)
        weather(call, tree, kiln)
        player(call, start)
        scene = call("scene.save", name="Valley")["scene"]
    (HERE/GAME).write_text(json.dumps(scene, separators=(",",":"))+"\n")


if __name__ == "__main__":
    main(sys.argv[1])
