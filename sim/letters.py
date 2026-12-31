"""Planar, open-stroke letter solids. Coordinates are in millimetres.

Each polyline describes consecutive straight pieces of moulded plastic.
The first bar is indexed consistently for pose observations. Both engines
use these exact oriented boxes, including the open counters in A, B, P, etc.
"""

from math import atan2, cos, hypot, pi, sin
from xml.etree import ElementTree as ET


def glyphs(resolution=1):
    """Use denser samples of the same analytic arcs for rendering."""

    def arc(x, y, rx, ry, a, b, n):
        n *= resolution
        angles = [(a + (b - a) * i / n) * pi / 180 for i in range(n + 1)]
        return [(round(x + rx * cos(t), 3), round(y + ry * sin(t), 3)) for t in angles]

    # Reusable bowls use tangent flats at their ends.
    top = [(-28.25, 32), (4, 32)] + arc(4, 16, 18, 16, 90, -90, 7)[1:] + [(-22, 0)]
    bottom = [(-22, 0), (4, 0)] + arc(4, -16, 19, 16, 90, -90, 7)[1:] + [(-28.25, -32)]
    back = [(-23, -32), (-23, 32)]
    ring = (
        [(-23, -13), (-23, 13)]
        + arc(0, 13, 23, 19, 180, 0, 8)[1:]
        + [(23, -13)]
        + arc(0, -13, 23, 19, 0, -180, 8)[1:]
    )
    c = [(-23, -13), (-23, 13)] + arc(0, 13, 23, 19, 180, 12, 8)[1:]
    foot = arc(0, -13, 23, 19, 180, 348, 8)
    return {
        "A": [[(-19, -15), (19, -15)], [(-25, -36), (-5, 32), (5, 32), (25, -36)]],
        "B": [[(-23, -32), (-23, 0), (-23, 32)], top, bottom],
        "C": [c, foot],
        "D": [
            back,
            [(-28.25, 32), (-2, 32)]
            + arc(-2, 11, 25, 21, 90, 0, 4)[1:]
            + [(23, -11)]
            + arc(-2, -11, 25, 21, 0, -90, 4)[1:]
            + [(-28.25, -32)],
        ],
        "E": [[(-23, 0), (20, 0)], [(25, 32), (-23, 32), (-23, -32), (25, -32)]],
        "F": [[(-23, 0), (18, 0)], [(-23, -37), (-23, 32), (25, 32)]],
        "G": [c, arc(0, -13, 23, 19, 180, 360, 8)[0:] + [(23, -3), (1, -3)]],
        "H": [[(-23, 0), (23, 0)], back, [(23, -32), (23, 32)]],
        "I": [[(0, -32), (0, 32)], [(-19, 32), (19, 32)], [(-19, -32), (19, -32)]],
        "J": [[(21, 37), (21, -12)] + arc(-1, -12, 22, 20, 0, -180, 8)[1:]],
        "K": [[(-23, -36), (-23, -5), (-23, 36)], [(-23, -7), (23, 35)], [(-7, 8), (24, -34)]],
        "L": [[(-21, 37), (-21, -32), (25, -32)]],
        "M": [
            [(-24, -36), (-24, -9), (-24, 32), (-22, 32), (0, -5), (22, 32), (24, 32), (24, -36)]
        ],
        "N": [[(-23, -36), (-23, 32), (-21, 32), (21, -32), (23, -32), (23, 36)]],
        "O": [ring],
        "P": [[(-23, -37), (-23, -1), (-23, 32)], top],
        "Q": [ring, [(4, -15), (27, -37)]],
        "R": [[(-23, -37), (-23, -1), (-23, 32)], top, [(2, 0), (25, -35)]],
        "S": [
            [(-10, 3), (10, -3)],
            [(-10, 3)]
            + arc(-6, 17, 17, 15, -104, -270, 7)[1:]
            + arc(-6, 17, 29, 15, 90, 14, 4)[1:],
            [(10, -3)]
            + arc(6, -17, 17, 15, 76, -90, 7)[1:]
            + arc(6, -17, 29, 15, -90, -166, 4)[1:],
        ],
        "T": [[(0, 32), (0, -37)], [(-27, 32), (27, 32)]],
        "U": [[(-23, 37), (-23, -13)] + arc(0, -13, 23, 19, 180, 360, 8)[1:] + [(23, 37)]],
        "V": [[(-24, 36), (-2, -32), (2, -32), (24, 36)]],
        "W": [
            [(-26, 36), (-24, 2), (-19, -32), (-17, -32), (0, 11), (17, -32), (19, -32), (26, 36)]
        ],
        "X": [[(-25, -35), (0, 0), (25, 35)], [(-25, 35), (25, -35)]],
        "Y": [[(0, -37), (0, -1), (-24, 35)], [(0, -1), (24, 35)]],
        "Z": [[(-23, -32), (23, 32), (-25, 32)], [(-24, -32), (26, -32)]],
    }


GLYPHS = glyphs()
COLORS = ["#134da6", "#107d37", "#cd2624", "#f7b307", "#8950cc", "#ec652f"]
MASS = 0.007
HEIGHT = 0.010
WIDTH = 0.0105


def segments(char):
    for line in GLYPHS[char]:
        for (x, y), (u, v) in zip(line, line[1:]):
            yield (x + u) / 2000, (y + v) / 2000, atan2(v - y, u - x), hypot(u - x, v - y) / 1000


def solid(parent, char, index):
    strokes = list(segments(char))
    total = sum(l for _, _, _, l in strokes)

    def values(*xs):
        return " ".join(f"{x:.9g}" for x in xs)

    # Long flats and the three extreme bars bear on the table. The other
    # facets have 0.2 mm of underside relief to avoid redundant constraints.
    pads = {0}
    for theta in (0, 2 * pi / 3, 4 * pi / 3):
        pads.add(
            max(
                range(len(strokes)),
                key=lambda i: strokes[i][0] * cos(theta) + strokes[i][1] * sin(theta),
            )
        )
    rgb = bytes.fromhex(COLORS[index % 6][1:])
    for k, (x, y, a, l) in enumerate(strokes):
        lift = 0 if k in pads else 0.0002
        ET.SubElement(
            parent,
            "geom",
            name=f"letter{index}_{char}_{k}",
            type="box",
            pos=values(x, y, lift / 2),
            euler=values(0, 0, a),
            size=values(l / 2 + (0.0015 if l < 0.02 else 0.0005), WIDTH / 2, (HEIGHT - lift) / 2),
            mass=values(MASS * l / total),
            rgba=values(*(c / 255 for c in rgb), 1),
        )
    return list(strokes[0][:3])
