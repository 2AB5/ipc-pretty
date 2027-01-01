"""Simple 3D models from the package dimensions, written as STEP files.

Millimetres, z pointing up from the board. Footprints have y pointing down, so y changes sign here.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

COLOURS = {"body": (0.11, 0.11, 0.12), "metal": (0.78, 0.78, 0.80), "mark": (0.85, 0.85, 0.85),
           "ceramic": (0.93, 0.92, 0.88), "capacitor": (0.66, 0.53, 0.37), "ferrite": (0.27, 0.27, 0.29),
           "tantalum": (0.86, 0.58, 0.16), "substrate": (0.12, 0.33, 0.20), "cathode": (0.15, 0.55, 0.25),
           "led": (0.80, 0.10, 0.10), "blue": (0.10, 0.25, 0.60),
           "gold": (0.86, 0.70, 0.35)}
MARK = 0.02  # height of a pin 1 or polarity mark


@dataclass(frozen=True)
class Solid:
    """Flat faces; each lists its points anticlockwise as seen from outside."""
    colour: str
    points: tuple
    faces: tuple


@dataclass(frozen=True)
class Round:
    """A cylinder, or a ball of radius `ball` around `middle` with its top and bottom cut off."""
    colour: str
    x: float
    y: float
    z0: float
    z1: float
    r0: float
    r1: float
    ball: float = 0.0
    middle: float = 0.0


def rings(colour, *levels, x=0.0, y=0.0) -> Solid:
    """Rectangles (z, width, height), lowest first, joined by sloping sides."""
    points = [(x + sx * w / 2, y + sy * h / 2, z) for z, w, h in levels
              for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    faces = [(3, 2, 1, 0), tuple(range(len(points) - 4, len(points)))]
    for k in range(0, len(points) - 4, 4):
        faces += [(k + i, k + (i + 1) % 4, k + 4 + (i + 1) % 4, k + 4 + i) for i in range(4)]
    return Solid(colour, tuple(points), tuple(faces))


def box(colour, x, y, w, h, z0, z1) -> Solid:
    return rings(colour, (z0, w, h), (z1, w, h), x=x, y=y)


def turned(s: Solid, side: str) -> Solid:
    """Move a part made for the right side to another side of the package."""
    c, d = {"right": (1, 0), "top": (0, 1), "left": (-1, 0), "bottom": (0, -1)}[side]
    return Solid(s.colour, tuple((c * x - d * y, d * x + c * y, z) for x, y, z in s.points), s.faces)


def strip(path, thick) -> list:
    """The outline of a bent metal strip whose middle follows `path`."""
    normals = []
    for (u, z), (v, y) in zip(path, path[1:]):
        size = math.hypot(v - u, y - z)
        normals.append(((z - y) / size, (v - u) / size))
    low, high = [], []
    for (u, z), (a, b), (c, d) in zip(path, normals[:1] + normals, normals + normals[-1:]):
        k = thick / 2 / (1 + a * c + b * d)
        low.append((u - k * (a + c), z - k * (b + d)))
        high.append((u + k * (a + c), z + k * (b + d)))
    return low + high[::-1]


def bent(path, thick, width, along=0.0) -> Solid:
    """A lead on the right side; `path` holds (x, z) points, whose bends get a flat corner."""
    middle = path[:1]
    for a, b, c in zip(path, path[1:], path[2:]):
        for q in (a, c):
            k = min(0.8 * thick / math.dist(b, q), 0.4)
            middle.append((b[0] + (q[0] - b[0]) * k, b[1] + (q[1] - b[1]) * k))
    outline = strip(middle + path[-1:], thick)
    if sum(a * d - c * b for (a, b), (c, d) in zip(outline, outline[1:] + outline[:1])) < 0:
        outline.reverse()
    n = len(outline)
    points = [(u, along + side * width / 2, z) for side in (-1, 1) for u, z in outline]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    faces += [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    return Solid("metal", tuple(points), tuple(faces))


def molded_body(w, h, z0, z1, x=0.0) -> Solid:
    slope = min(0.12 * (z1 - z0), 0.05 * min(w, h))
    small = w - 2 * slope, h - 2 * slope
    return rings("body", (z0, *small), ((z0 + z1) / 2, w, h), (z1, *small), x=x)


def dot(x, y, w, h, top, cx=0.0) -> Round:
    """The pin 1 mark, inside the body corner or edge nearest to (x, y)."""
    r = min(0.5, 0.07 * min(w, h))
    edge = min(0.12 * top, 0.05 * min(w, h)) + 2 * r
    x, y = (max(-v / 2 + edge, min(v / 2 - edge, q)) for v, q in ((w, x - cx), (h, y)))
    return Round("mark", x + cx, y, top - 2 * MARK, top, r, r)


def gullwing_path(edge, out, foot, mid, thick) -> list:
    knee = min(max(out - foot, edge + thick), out - thick)
    shoulder = min(knee, edge + 0.4 * max(0, knee - edge))
    return [(min(edge, shoulder - thick) - 0.05, mid), (shoulder, mid), (knee, thick / 2), (out, thick / 2)]


def folded_path(edge, out, foot, mid, thick) -> list:
    """Down the outside and back under the body, as on J-leads and SMA."""
    u = out - thick / 2
    return [(min(edge, u - thick) - 0.05, mid), (u, mid), (u, thick / 2), (min(out - foot, u - thick), thick / 2)]


def leaded(kind, spots, body, reach, foot, width, height, ep=None) -> list:
    """Rows of leads: `kind` is nolead, gullwing, flat, jlead or molded.

    spots   (side, position along that side) of every lead, pin 1 first
    reach   centre to the outside of the leads, for x and for y
    foot    lead length, for x and for y
    """
    w, h = body
    thick = min(0.15 if width < 0.3 else 0.2, height / 5)
    base = {"nolead": min(0.02, height / 10), "gullwing": min(0.1, height / 10), "flat": min(0.02, height / 10),
            "jlead": max(0.18 * height, 1.5 * thick), "molded": 1.2 * thick}[kind]
    top = height - MARK
    mid = (base + top) / 2
    flat = kind == "nolead"
    out = [rings("body", (base, w, h), (top, w, h)) if flat else molded_body(w, h, base, top)]
    for side, along in spots:
        upright = side in ("top", "bottom")
        edge, end, length = body[upright] / 2, reach[upright], foot[upright]
        turn = -along if side in ("left", "top") else along
        if flat:
            end += 0.01 if end > edge - 1e-6 else 0
            lead = box("metal", end - length / 2, turn, length, width, 0, thick)
        elif kind == "flat":
            start = min(end - length, edge - thick)
            lead = box("metal", (start + end) / 2, turn, end - start, width, 0, thick)
        else:
            path = gullwing_path if kind == "gullwing" else folded_path
            lead = bent(path(edge, end, length, mid, thick), thick, width, turn)
        out.append(turned(lead, side))
    if ep:
        out.append(box("metal", 0, 0, *ep, 0, base + thick / 2))
    side, along = spots[0]
    if kind == "molded":
        return out
    at = {"left": (-w, along), "right": (w, along), "top": (along, h), "bottom": (along, -h)}[side]
    return out + [dot(*at, w, h, height)]


def perimeter(kind, pads, pattern, body, reach, foot, width, height, ep=None) -> list:
    """Leads on two or four sides, placed where the pads are."""
    spots = []
    for q in pads:
        if abs(abs(q.x) + q.w / 2 - pattern.x.Z / 2) < 1e-4:
            spots.append(("left" if q.x < 0 else "right", -q.y))
        else:
            spots.append(("top" if q.y < 0 else "bottom", q.x))
    return leaded(kind, spots, body, reach, foot, width, height, ep)


def molded_two(leads, plus, span, body, foot, width, height) -> list:
    out = leaded(leads, [("left", 0), ("right", 0)], body, (span / 2, 0), (foot, 0), width, height)[:3]
    if plus:
        out[0] = Solid("tantalum", out[0].points, out[0].faces)
    w = 0.9 * body[0]
    return out + [box("body" if plus else "mark", -w * 0.38, 0, w * 0.12, 0.88 * body[1], height - 2 * MARK, height)]


def chip(prefix, length, width, terminal, height) -> list:
    terminal = min(terminal, 0.45 * length)
    colour = {"R": "body", "C": "capacitor", "L": "ferrite", "D": "body", "LED": "ceramic"}[prefix]
    trim = min(0.01, height / 20)
    out = [box(colour, 0, 0, length - 2 * trim, width - 2 * trim, trim, height - MARK / 2 - trim)]
    out += [box("metal", s * (length - terminal) / 2, 0, terminal, width, 0, height) for s in (-1, 1)]
    if prefix in ("D", "LED"):
        free = length - 2 * terminal
        out.append(box("mark" if prefix == "D" else "cathode", -0.35 * free, 0, 0.2 * free, 0.9 * width,
                       height - 2 * MARK, height))
    return out


def bar(colour, x0, x1, r, z, sides=24) -> Solid:
    """A lying cylinder around the height z."""
    points = [(x, r * math.cos(a), z + r * math.sin(a)) for x in (x0, x1)
              for a in (2 * math.pi * i / sides for i in range(sides))]
    faces = [tuple(range(sides - 1, -1, -1)), tuple(range(sides, 2 * sides))]
    faces += [(i, (i + 1) % sides, (i + 1) % sides + sides, i + sides) for i in range(sides)]
    return Solid(colour, tuple(points), tuple(faces))


def melf(prefix, length, diameter, terminal) -> list:
    """Lies on the board, so the cylinders are drawn with flat sides."""
    terminal, z = min(terminal, 0.45 * length), diameter / 2
    half, r = length / 2, diameter / 2
    free = length - 2 * terminal
    out = [bar("body" if prefix == "D" else "ceramic", 0.05 * terminal - half, half - 0.05 * terminal, 0.93 * r, z)]
    out += [bar("metal", -half, terminal - half, r, z), bar("metal", half - terminal, half, r, z)]
    if prefix == "D":
        out.append(bar("mark", -0.35 * free, -0.15 * free, 0.95 * r, z))
    return out


def can(prefix, span, body, foot, width, diameter, height) -> list:
    """Electrolytic capacitor with the minus side marked, or a crystal in an oval can drawn as a box."""
    w, h = body
    thick, base, top = min(0.2, height / 10), min(0.05, height / 20), height - MARK
    step = base + 0.2 * (top - base)
    out = [box("body", 0, 0, w, h, base, step)]
    for s in (-1, 1):
        start = min(span / 2 - foot, w / 2 - thick)
        out.append(box("metal", s * (start + span / 2) / 2, 0, span / 2 - start, width, 0, thick))
    if prefix == "Y":
        return out + [box("metal", 0, 0, 0.95 * w, 0.9 * h, step, height)]
    return out + [Round("metal", 0, 0, step, top, diameter / 2, diameter / 2),
                  box("body", 0.36 * diameter, 0, 0.1 * diameter, 0.5 * diameter, top - MARK, height)]


def crystal(spots, body, terminal, inset, height) -> list:
    """Ceramic base with a metal lid; `spots` are the pads, which give the corner of each terminal."""
    w, h = body
    thick = min(0.1, height / 5)
    base, step = min(0.02, height / 10), 0.7 * height
    out = [box("ceramic", 0, 0, w, h, base, step), box("metal", 0, 0, 0.86 * w, 0.84 * h, step, height)]
    for x, y in spots:
        x = math.copysign((w - terminal[0]) / 2 - inset, x)
        y = math.copysign((h - terminal[1]) / 2 - inset, y) if y else 0
        out.append(box("metal", x, y, *terminal, 0, thick))
    return out


def tab(leads, joined, span, body, foot, width, tab_len, tab_width, tab_out, height, nolead=False) -> list:
    """Leads at the left, given by their y positions; a joined lead means that all lie flat, as on SOT-89."""
    w, h = body
    right = span / 2 - tab_out
    middle, edge = right - w / 2, w / 2 - right
    gull = joined is None and not nolead
    under = tab_len > tab_out + 1e-6
    base = min(0.1 if gull else 0.02, height / 10)
    top = height - MARK
    mid = (base + top) / 2
    thick = min(0.5 if width > 0.5 and under else 0.25 if gull else 0.4, height / 5)
    out = [molded_body(w, h, base, top, x=middle)]
    for y in leads:
        if gull:
            lead = turned(bent(gullwing_path(edge, span / 2, foot, mid, thick), thick, width, y), "left")
        else:
            end = max(-span / 2 + foot, middle - w / 2 + 0.1)
            tip = -span / 2 - (0.01 if nolead else 0)
            end = span / 2 - tab_len + 0.05 if y == joined else end
            lead = box("metal", (end + tip) / 2, -y, end - tip, width, 0, thick)
        out.append(lead)
    if under:
        out.append(box("metal", (span - tab_len) / 2, 0, tab_len, tab_width, 0, thick))
    else:
        out.append(bent(gullwing_path(right, span / 2, tab_len, mid, thick), thick, tab_width))
    return out + [dot(-span, -leads[0], w, h, height, middle)]


def bga(balls, body, ball, height) -> list:
    r = ball / 2
    base = min(1.6 * r, 0.6 * height)
    top = height - MARK
    split = base + 0.3 * (top - base)
    inset = min(0.05 * min(body), 0.4)
    cut = [math.sqrt(max(r * r - (z - 0.8 * r) ** 2, 0)) for z in (0, base)]
    out = [box("substrate", 0, 0, *body, base, split),
           box("body", 0, 0, body[0] - inset, body[1] - inset, split, top)]
    out += [Round("metal", x, -y, 0, base, *cut, ball=r, middle=0.8 * r) for x, y in balls]
    return out + [dot(-body[0], body[1], *body, height)]
