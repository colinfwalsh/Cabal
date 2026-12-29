"""The views of the crane: a second camera that shows what a shot is about. Only somebody who stands still sees them.
Whoever walks sees with their own eyes, at once and always."""

import math

SECOND = 1_000_000_000
EVERY = 0.25  # Seconds from one key of a flight to the next.
WIDE = 50

# A view is (how wide it is in degrees, whether the eyes come back at its end, [(second, where from, what it looks at)…]).
# Seen from the yard the door is in the south, at z = -10, and +x is on the left. The corner with the loft is at the left
# front, and the sun comes from the right.
VIEWS = {
    # Shot 1: low along the new walls, then back and up with them, to where the player stands.
    "rise": (44, True, [(0, (14, 1.5, -21), (2, 1.0, -8)), (6, (9, 2.2, -29), (1, 3.5, -5)), (13, (-3, 3.5, -40), (0, 8.5, 0)),
                        (19.5, (-9, 1.62, -45), (0, 9.7, 1.3))]),
    # Shot 3: beside the row, so that one rack is seen to take the next with it.
    "racks": (66, True, [(0, (0.3, 1.5, -6.6), (4.0, 1.0, 0.0)), (4, (0.6, 1.4, -5.0), (4.0, 0.8, 1.6))]),
    # Shot 4: the colours of the front, then through the door to the four red posts in the middle.
    # Ease to a stop just inside the door. Keep both rows apart and inside even a portrait frame.
    "loads": (84, False, [(0, (0, 3.4, -31), (0, 8, 0)), (1.2, (0, 3.2, -29.5), (0, 7.4, 0)),
                         (3.25, (0, 2.3, -9.5), (0, 1.9, 2)), (3.75, (0, 2.2, -8.2), (0, 1.5, 2)),
                         (4.5, (0, 2.2, -8.02), (0, 1.5, 2)), (9, (0, 2.2, -7.85), (0, 1.5, 2))]),
    # A charge from two and a half metres. The crane stands beside each post in the same way, see BESIDE.
    "charge": (68, False, [(0, None, (2.9, -0.55, 1.5)), (4, None, (2.9, -0.45, 1.5))]),
    "stands": (WIDE, True, [(0, (-21, 9, -33), (0, 9.5, 0)), (4, (-23, 9.6, -34), (0, 9.8, 0))]),
    # The tower sinks first, seen from above the roof. Then the walls fall and the dust rolls over the yard, seen from the
    # ground.
    "falls": (WIDE, False, [(0, (-22, 14, -34), (0, 11.5, 0)), (1.6, (-22, 13.6, -34), (0, 10.5, 0)), (4.6, (-21, 1.8, -31), (0.5, 7.5, 0)),
                            (14, (-22.5, 1.9, -33), (0.5, 4.5, 0))]),
    # Shot 5: from elsewhere and moving, which no film could do.
    "replay": (WIDE, False, [(0, (-32, 15, -21), (0, 10, 0)), (5, (-25, 17, -30), (0, 7, 0)), (16, (-8, 18, -38), (0, 3, 0))]),
    # Shot 6: from the side of the corner, with the tower that stays.
    "corner": (58, False, [(0, (17, 1.8, -25), (2, 8, -3)), (12, (15, 2.4, -28), (1, 8.5, -3))]),
    # Shot 7: the steel between the posts, and back through the door while it grows to the roof.
    "steel": (62, False, [(0, (0, 2.1, -7.4), (0, 1.7, 4)), (1.2, (0, 2.1, -7.8), (0, 1.9, 4)), (5.2, (6, 2.4, -29), (0.5, 7, 0)), (12, (9, 2.6, -31), (0.5, 7.5, 0))]),
    # Its beams where posts are gone, then the whole mill.
    "holds": (60, False, [
        (0, (-3, 1.9, -19), (3, 3.2, -5)), (1.8, (-4, 2.0, -21), (2.4, 3.8, -4)), (6, (-9, 4.5, -34), (1, 10.4, 0)), (14, (-12, 5.5, -36), (1, 10.8, 0))]),
}
BESIDE = (-2.9, 0.75, -1.5)  # From a charge to the crane: to the right of the steel, with the sun behind it.


def turn(x, y, z):
    """Yaw and pitch of a camera that looks that way."""
    return math.degrees(math.atan2(-x, -z)), math.degrees(math.atan2(y, math.hypot(x, z)))


def smooth(keys, second):
    """A point on the curve through `keys`, which begins and ends at rest."""
    n = next((n for n in range(len(keys) - 1) if second <= keys[n + 1][0]), len(keys) - 2)
    (a, p), (b, q) = keys[n], keys[n + 1]

    def speed(k):
        if k in (0, len(keys) - 1):
            return [0] * len(p)
        (before, r), (after, s) = keys[k - 1], keys[k + 1]
        return [(high - low) / (after - before) for low, high in zip(r, s)]

    long = b - a
    u = (second - a) / long
    return [(1 + 2 * u) * (1 - u) ** 2 * x + u * (1 - u) ** 2 * long * v + u * u * (3 - 2 * u) * y - u * u * (1 - u) * long * w
            for x, v, y, w in zip(p, speed(n), q, speed(n + 1))]


def sparse(track, off):
    """Leaves out the keys that a straight line between others meets as exactly as `off`."""
    out, last = [track[0]], 0
    while last < len(track) - 1:
        next = last + 1
        while next + 1 < len(track):
            (a, x), (b, y) = track[last], track[next + 1]
            if any(abs(x + (y - x) * (second - a) / (b - a) - value) > off for second, value in track[last + 1:next + 1]):
                break
            next += 1
        out.append(track[next])
        last = next
    return out


def flight(name, crane):
    """The clip that flies the entity `crane` through a view."""
    _, _, keys = VIEWS[name]
    seconds, moves = keys[-1][0], keys[0][1] is not None
    tracks = {what: [] for what in (("position.x", "position.y", "position.z") if moves else ()) + ("rotation.yaw", "rotation.pitch")}
    for n in range(round(seconds / EVERY) + 1):
        there = smooth([(key[0], key[2]) for key in keys], n * EVERY)
        here = smooth([(key[0], key[1]) for key in keys], n * EVERY) if moves else (0, 0, 0)
        yaw, pitch = turn(*(b - a for a, b in zip(here, there)))
        for track, value in zip(tracks.values(), (*(here if moves else ()), yaw % 360, pitch)):
            track.append((n * EVERY, value))
    return {"name": f"view: {name}", "duration_ns": round(seconds * SECOND), "autoplay": False, "tracks": [
        {"target_entity": crane, "property": what, "keyframes": [
            {"time_ns": round(second * SECOND), "value": round(value, 3)} for second, value in sparse(track, 0.02)]}
        for what, track in tracks.items()]}
