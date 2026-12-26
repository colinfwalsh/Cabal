"""How "Load-bearing" looks: its surfaces, its sky, the eye, and the land around the yard. build.py puts it into the game.

Nothing here changes how the mill stands or falls, but for the fields around the yard, on which things land.
make_look.py draws the pictures and the models.
"""

import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))


def at(x, y, z):
    return {"x": x, "y": y, "z": z}


def tint(red, green, blue, **more):
    return {"r": red, "g": green, "b": blue, **more}


# `repeat_m` is how many metres one picture covers; make_look.py says it for each.
SURFACES = [
    {"name": "old brick", "color_texture": "brick", "normal_texture": "brick_normal", "repeat_m": 1.8, "roughness": 0.92},
    {"name": "broken brick", "color_texture": "brick_broken", "normal_texture": "brick_broken_normal", "repeat_m": 0.9, "roughness": 0.95},
    {"name": "old plaster", "color_texture": "plaster", "normal_texture": "plaster_normal", "repeat_m": 2.4, "roughness": 0.9},
    {"name": "dressed stone", "color_texture": "stone", "normal_texture": "stone_normal", "repeat_m": 1.6, "roughness": 0.88},
    {"name": "old posts", "color_texture": "timber", "normal_texture": "timber_normal", "repeat_m": 0.6, "roughness": 0.8},
    {"name": "old boards", "color_texture": "planks", "normal_texture": "planks_normal", "repeat_m": 1, "roughness": 0.75, "color": tint(0.62, 0.64, 0.66)},
    {"name": "sooty boards", "color_texture": "planks", "normal_texture": "planks_normal", "repeat_m": 1, "roughness": 0.85, "color": tint(0.27, 0.3, 0.34)},
    {"name": "tarred boards", "color_texture": "planks", "normal_texture": "planks_normal", "repeat_m": 1, "roughness": 0.6, "color": tint(0.2, 0.18, 0.17)},
    {"name": "yard gravel", "color_texture": "gravel", "normal_texture": "gravel_normal", "repeat_m": 2, "roughness": 0.95},
    {"name": "trodden gravel", "color_texture": "gravel", "normal_texture": "gravel_normal", "normal_strength": 0.5, "repeat_m": 2, "roughness": 0.9, "color": tint(0.72, 0.68, 0.62)},
    {"name": "setts", "color_texture": "setts", "normal_texture": "setts_normal", "repeat_m": 1.2, "roughness": 0.8},
    {"name": "earth", "color_texture": "gravel", "normal_texture": "gravel_normal", "repeat_m": 1.3, "roughness": 1, "color": tint(0.42, 0.34, 0.26)},
    {"name": "pasture", "color_texture": "meadow", "normal_texture": "meadow_normal", "repeat_m": 6, "roughness": 1},
    {"name": "painted iron", "color_texture": "iron_plate", "normal_texture": "iron_plate_normal", "repeat_m": 1, "roughness": 0.62, "metallic": 0.1},
    {"name": "painted steel", "color": tint(0.03, 0.13, 0.55), "normal_texture": "iron_plate_normal", "repeat_m": 1, "roughness": 0.45},
    {"name": "sacking", "color_texture": "plaster", "normal_texture": "plaster_normal", "repeat_m": 1.1, "roughness": 1, "color": tint(0.8, 0.66, 0.46)},
    {"name": "load glass", "alpha": 0.35, "alpha_mode": "blend", "roughness": 0.35, "glow": {"r": 0, "g": 0, "b": 0}},
    {"name": "crate boards", "color_texture": "crate", "normal_texture": "crate_normal", "roughness": 0.8},
    {"name": "trees", "color_texture": "trees", "normal_texture": "trees_normal", "alpha_mode": "mask", "alpha_cutoff": 0.5, "double_sided": True, "roughness": 0.95, "wrap": "clamp"},
    {"name": "dial", "color_texture": "dial", "roughness": 0.3, "wrap": "clamp"},
]

# What each voxel material shows, whole and broken.
LOOKS = {
    "brick masonry": {"material_slug": "old brick", "inside_material": "broken brick"},
    "plastered brick": {"material_slug": "old plaster", "inside_material": "broken brick"},
    "stone-faced brick": {"material_slug": "dressed stone", "inside_material": "broken brick"},
    "timber": {"material_slug": "old boards"},
    "timber bay": {"material_slug": "sooty boards", "inside_material": "old boards"},
    "tarred timber": {"material_slug": "tarred boards", "inside_material": "old boards"},
    "old timber": {"material_slug": "old posts"},
    "cast iron": {"material_slug": "painted iron"},
    "steel": {"material_slug": "painted steel"},
    "plaster": {"material_slug": "old plaster"},
    "gravel": {"material_slug": "yard gravel", "inside_material": "earth"},
    "cobbled gravel": {"material_slug": "setts", "inside_material": "earth"},
    "trodden gravel": {"material_slug": "trodden gravel", "inside_material": "earth"},
    "bedrock": {"material_slug": "earth"},
    "sacks of flour": {"material_slug": "sacking"},
}

MODELS = ["lamp", "lamp_lit", "hammer_handle", "hammer_head", "charge", "charge_lit", "shutter", "shutter_across", "gate", "gate_across", "door",
          "fence", "fence_across", "clock_face", "millstone", "barrel", "cart", "beams", "weeds", "trees_near", "trees_far", "land", "village", "clouds"]

# An evening in September: the sun stands in the north-west, on the two sides of the mill that one sees first, and so low
# that it shines over the wall of the yard and through a hole in the wall far into the ground floor.
AIR = {
    "sky": {"visibility_km": 22},
    "haze": {"density": 0.0012, "base": 0, "thins_over": 60, "forward": 0.6},
    "sun": {"height_deg": 13, "compass_deg": 312},
}
EYE = {"makes_up": 0.8, "least": 0.1, "most": 24, "to_dark_sec": 1.5, "to_bright_sec": 0.4, "glare": 0.15}
PICTURE = {"bloom_threshold": 0.85, "bloom_intensity": 0.35, "vignette_strength": 0.18, "eye": EYE}


def model(name, mesh, position=(0, 0, 0), turn=0, scale=1, material=None, shadows=True, color=None, lean=0, solid=None):
    """Something that only stands there to be seen: turned round, then leaning, in degrees. `solid` is half the size of
    a box that nothing goes through."""
    half, over = math.radians(turn) / 2, math.radians(lean) / 2
    looks = {"mesh_asset": mesh, "cast_shadows": shadows}
    if material:
        looks["material_slug"] = material
    if color:
        looks["color"] = {**color, "a": 1}
    where = {"position": at(*position)}
    if turn or lean:
        where["rotation"] = {"x": round(math.cos(half) * math.sin(over), 9), "y": round(math.sin(half) * math.cos(over), 9),
                             "z": round(-math.sin(half) * math.sin(over), 9), "w": round(math.cos(half) * math.cos(over), 9)}
    if scale != 1:
        where["scale"] = at(scale, scale, scale)
    parts = {"transform": where, "mesh_renderer": looks}
    if solid:
        parts["collider"] = {"shape": {"Box": {"half_extents": at(*solid)}}}
    return {"name": name, "tag": "scenery", "components": parts}


def field(side, x, z, wide, long):
    """Pasture beside the yard, 5 cm lower than its gravel. What flies over the wall lands here."""
    return {"name": f"Field {side}", "tag": "scenery", "components": {
        "transform": {"position": at(x, -1.05, z)},
        "collider": {"shape": {"Box": {"half_extents": at(wide / 2, 1, long / 2)}}},
        "mesh_renderer": {"mesh_asset": "box", "bounds_half_extents": at(wide / 2, 1, long / 2), "material_slug": "pasture", "cast_shadows": False}}}


def land(yard_at, yard_size):
    """The fields around the yard and not under it, or they would show in the craters; the hills behind them; and trees,
    which are what one sees above the wall. In the west they leave a gap for the sun."""
    x0, z0 = yard_at["x"], yard_at["z"]
    x1, z1 = x0 + yard_size["x"], z0 + yard_size["z"]
    out = 130
    things = [
        field("south", 0, (z0 - out) / 2, 2 * out, out + z0),
        field("north", 0, (z1 + out) / 2, 2 * out, out - z1),
        field("west", (x0 - out) / 2, (z0 + z1) / 2, out + x0, z1 - z0),
        field("east", (x1 + out) / 2, (z0 + z1) / 2, out - x1, z1 - z0),
        model("Land", "land", shadows=False),
        model("Village", "village", (0, -0.1, 0), shadows=False),
        model("Clouds", "clouds", (0, -4, 0), shadows=False),
        model("Trees", "trees_near", (0, -0.1, 0), material="trees"),
        model("Trees far away", "trees_far", (0, -0.1, 0), material="trees", shadows=False),
        model("Weeds", "weeds", shadows=False),
    ]
    things += [model(f"{kind.capitalize()} {n}", kind, place, **more) for n, (kind, place, more) in enumerate(STANDS_AROUND, 1)]
    return things


def weeds():
    """Where weeds grow at the foot of the wall, thick in some places and thin in others: (x, z, turn, scale)."""
    chance, places = random.Random(1876), []
    for _ in range(44):
        along, side = chance.random() ** 1.5 * chance.choice([-1, 1]), chance.randrange(4)
        x, z, turn = ((-23.55, -14 + along * 36, 90), (23.55, -14 + along * 36, 270), (along * 22, -51.55, 0), (along * 22, 23.55, 180))[side]
        places.append((round(x, 2), round(z, 2), turn, round(chance.uniform(0.8, 1.35), 2)))
    return places


# Away from where the mill falls.
STANDS_AROUND = [
    ("millstone", (17.2, 0.13, -24.5), {"turn": 20, "solid": (0.6, 0.13, 0.6)}), ("millstone", (18.35, 0.6, -24.1), {"turn": 78, "lean": 63}),
    ("millstone", (17.6, 0.39, -24.3), {"turn": 200}),
    ("beams", (19.5, 0, -33), {"turn": 8, "solid": (0.7, 1.2, 2)}), ("beams", (17.7, 0, -33.6), {"turn": 3, "scale": 0.8, "solid": (0.56, 0.95, 1.6)}),
    ("cart", (-13.5, 0, -27.5), {"turn": 38, "solid": (0.8, 1.1, 1.3)}),
    ("barrel", (-16.6, 0.44, -25.2), {"turn": 10, "solid": (0.25, 0.44, 0.25)}), ("barrel", (-17.3, 0.44, -25.7), {"turn": 50, "solid": (0.25, 0.44, 0.25)}),
    ("barrel", (-16.9, 0.3, -26.8), {"turn": 70, "lean": 90, "solid": (0.25, 0.44, 0.25)}),
]

TREES = [
    # Behind the mill, for somebody who looks at it from the door's side.
    ("oak", -31, 38, 20, 1.15), ("oak", -17, 45, 130, 1.0), ("poplar", 17, 40, 0, 1.05), ("poplar", 21.5, 41, 70, 0.95), ("poplar", 26, 42, 200, 1.12),
    ("poplar", 30.5, 43, 310, 0.9), ("oak", 44, 47, 260, 1.25), ("bush", -8, 34, 10, 1.3), ("bush", 6, 36, 140, 1.1),
    # East, in the evening sun.
    ("oak", 34, 12, 80, 1.1), ("bush", 29, 1, 40, 1.4), ("oak", 39, -14, 210, 0.95), ("oak", 33, -38, 300, 1.2), ("bush", 30, -26, 90, 1.2),
    # West: low, or far enough north and south that no shadow reaches the wall that gets broken.
    ("bush", -30, 6, 60, 1.2), ("oak", -38, 22, 170, 1.1), ("bush", -29, -34, 250, 1.2), ("oak", -40, -52, 330, 1.2),
    # Behind whoever stands at the south wall.
    ("oak", -14, -66, 50, 1.2), ("oak", 9, -70, 290, 1.1), ("bush", 20, -60, 120, 1.5),
    # Further away, a row along a lane.
    *(("poplar", -105 + 13 * k, 118 + 3 * (k % 3), 47 * k, 0.9 + 0.07 * (k * 5 % 4)) for k in range(9)),
    *(("oak", 95 + 4 * (k * 3 % 5), -95 + 31 * k, 61 * k, 0.9 + 0.1 * (k * 3 % 4)) for k in range(7)),
]
