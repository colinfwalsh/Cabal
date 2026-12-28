"""The valley's meshes, in metres. Each face has its own normal and a swatch of linear colour."""
import json
import math
import random
import struct
from pathlib import Path

MODELS = Path(__file__).parent / "models"


class Model:
    def __init__(self):
        self.faces = {}

    def triangle(self, color, a, b, c):
        u, v = [[x - y for x, y in zip(p, a)] for p in (b, c)]
        n = [u[i-2]*v[i-1] - u[i-1]*v[i-2] for i in range(3)]
        length = math.hypot(*n)
        if length:
            self.faces.setdefault(color, []).extend((p, [x/length for x in n]) for p in (a, b, c))

    def ring(self, color, x, y, z, bottom, top, height, sides=7, tilt=0):
        """A tapered trunk or a branch."""
        def at(i, r, t):
            a = math.tau * i / sides
            return x + r*math.cos(a) + t*tilt, y + t*height, z + r*math.sin(a)
        for i in range(sides):
            a, b = at(i, bottom, 0), at(i+1, bottom, 0)
            c, d = at(i, top, 1), at(i+1, top, 1)
            self.triangle(color, a, c, b)
            self.triangle(color, b, c, d)
            self.triangle(color, c, at(i, 0, 1), d)
            self.triangle(color, a, b, at(i, 0, 0))

    def crown(self, rng, palette, x, y, z, w, h, d):
        """An uneven whorl with a dark underside."""
        phase = rng.random() * math.tau
        ring = []
        for i in range(7):
            a = phase + math.tau*i/7
            r = rng.uniform(.75, 1.2)
            ring.append((x+w*r*math.cos(a), y+h*rng.uniform(-.35, .1), z+d*r*math.sin(a)))
        for i, p in enumerate(ring):
            self.triangle(rng.choice(palette[1:]), ring[i-1], (x+.12*w, y+h, z), p)
            self.triangle(palette[0], ring[i-1], p, (x, y-.58*h, z))

    def box(self, color, center, size):
        for i in range(3):
            for sign in (-1, 1):
                points = []
                for u, v in ((-1,-1), (1,-1), (1,1), (-1,1)):
                    q = [sign, u*sign, v]
                    points.append(tuple(center[k] + .5*size[k]*q[k-i] for k in range(3)))
                a, b, c, d = points
                self.triangle(color, a, b, c)
                self.triangle(color, a, c, d)

    def write(self, name):
        data, views, accessors, parts, materials = bytearray(), [], [], [], []

        def vector(rows):
            values = [round(x, 6) for row in rows for x in row]
            views.append(dict(buffer=0, byteOffset=len(data), byteLength=4*len(values), target=34962))
            data.extend(struct.pack(f"<{len(values)}f", *values))
            accessors.append(dict(bufferView=len(views)-1, componentType=5126, count=len(rows), type="VEC3",
                                  min=list(map(min, zip(*rows))), max=list(map(max, zip(*rows)))))
            return len(accessors)-1

        for color, faces in self.faces.items():
            positions, normals = zip(*faces)
            parts.append(dict(attributes=dict(POSITION=vector(positions), NORMAL=vector(normals)), material=len(materials)))
            materials.append(dict(pbrMetallicRoughness=dict(baseColorFactor=[*color, 1], metallicFactor=0, roughnessFactor=.92)))
        doc = dict(asset=dict(version="2.0", generator="Cabal valley"), scene=0, scenes=[dict(nodes=[0])],
                   nodes=[dict(mesh=0)], meshes=[dict(primitives=parts)], materials=materials,
                   accessors=accessors, bufferViews=views, buffers=[dict(byteLength=len(data))])
        text = json.dumps(doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        (MODELS / (name+".glb")).write_bytes(struct.pack("<4sII", b"glTF", 2, 28+len(text)+len(data))
            + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)


def make():
    MODELS.mkdir(exist_ok=True)
    rng = random.Random(129)
    bark = (.105, .057, .027)
    fern = [(.025,.043,.012), (.064,.11,.025), (.099,.14,.034)]
    ochre = [(.13,.052,.007), (.43,.154,.015), (.61,.31,.033)]
    for name, palette in (("alder", fern), ("aspen", ochre)):
        m = Model()
        # Origin at the centre of the fallen trunk's collider.
        m.ring(bark, 0,-4.3,0, .27,.09,6.4)
        for side in (-1, 1):
            m.ring(bark, 0,-1,0,.13,.045,2,5,side*1.2)
        for i in range(16):
            a, r = i*2.4, 1.67-.075*i
            size = rng.uniform(.92,1.42)
            x, z = r*math.cos(a), r*math.sin(a)
            y = .35+.23*i+rng.uniform(-.38,.38)
            m.crown(rng, palette, x, y, z, size, 1.32, size)
            m.crown(rng, palette, 1.42*x, y+.36, 1.42*z, .83, .86, .87)
        m.write(name)
    m = Model()
    for i in range(6):
        m.crown(rng, fern, .61*math.cos(i), .39, .54*math.sin(i), .68, rng.uniform(.4,1.1), .7)
    m.write("briar")
    m = Model()
    stone = [(.055,.048,.04), (.14,.127,.113), (.19,.172,.15)]
    m.crown(rng, stone, 0,.27,0,1.45,.95,1.1)
    m.crown(rng, stone, .83,.17,.42,.84,.62,.71)
    m.write("slate")
    m = Model()
    m.box(bark, (0,.5,-1.5), (.19,1.86,.19))
    for y in (.49, 1.1):
        m.box((.21,.13,.071), (.12,y,0), (.09,.16,3.04))
    m.write("rail")
    m = Model()
    for y, r, top, h in [(-.5,1.1,.7,8.5), (7.4,.86,.86,.22), (8,.83,.83,.3)]:
        m.ring((.235,.075,.035),0,y,0,r,top,h,12)
    m.write("kiln")


if __name__ == "__main__":
    make()
