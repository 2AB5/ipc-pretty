"""3D models of the through-hole parts. Pin positions come as on the footprint, with y pointing down."""
from __future__ import annotations

import math

from .model import MARK, Round, Solid, bar, bent, box, dot, rings, turned

TAIL = -3.0  # the lead ends below a 1.6 mm board


def shifted(s, x, y):
    if isinstance(s, Round):
        return Round(s.colour, s.x + x, s.y + y, s.z0, s.z1, s.r0, s.r1, s.ball, s.middle)
    return Solid(s.colour, tuple((a + x, b + y, z) for a, b, z in s.points), s.faces)


def pin(x, y, lead, z0, z1):
    """`lead` is the size along x and along y, or the diameter twice with True for a round one."""
    w, h, is_round = lead
    return Round("metal", x, -y, z0, z1, w / 2, w / 2) if is_round else box("metal", x, -y, w, h, z0, z1)


def prism(colour, outline, z0, z1) -> Solid:
    """`outline` runs anticlockwise as seen from above."""
    n = len(outline)
    points = [(x, y, z) for z in (z0, z1) for x, y in outline]
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    return Solid(colour, tuple(points), tuple(faces))


def oval(w, h) -> list:
    """Half circles at the short ends, or at the top and bottom when it is higher than wide."""
    r, steps = min(w, h) / 2, 12
    flat = max(w, h) / 2 - r
    out = []
    for k in range(2 * (steps + 1)):
        a = math.pi * (k - (k > steps)) / steps
        if w >= h:
            a -= math.pi / 2
        u, v = (flat, 0) if w >= h else (0, flat)
        s = 1 if k <= steps else -1
        out.append((s * u + r * math.cos(a), s * v + r * math.sin(a)))
    return [p for i, p in enumerate(out) if math.dist(p, out[i - 1]) > 1e-6]


def cut_circle(r, flat) -> list:
    """A circle without the part below y = -flat, as on TO-92."""
    a = math.asin(min(1, flat / r))
    start, turn, steps = -a, math.pi + 2 * a, 30
    return [(r * math.cos(start + turn * k / steps), r * math.sin(start + turn * k / steps)) for k in range(steps + 1)]


def dual(spots, center, body, lead, height) -> list:
    """DIP and SIP; the leads are bent down when the holes are outside the body, and straight otherwise."""
    (w, h), (b, c), (cx, cy) = body, lead, center
    base = min(0.5, 0.15 * height)
    top, mid = height - MARK, 0.5 * (base + height)
    slope = min(0.05 * (top - base), 0.05 * min(w, h))
    out = [rings("body", (base, w - 2 * slope, h - 2 * slope), (mid, w, h), (top, w - 2 * slope, h - 2 * slope),
                 x=cx, y=-cy)]
    for x, y in spots:
        u = abs(x - cx)
        if u > w / 2 + 2 * c:
            lead = bent([(w / 2 - 0.05, mid), (u, mid), (u, TAIL)], c, b, (y - cy) * (1 if x < cx else -1))
            out.append(shifted(turned(lead, "left" if x < cx else "right"), cx, -cy))
        else:
            out.append(pin(x, y, (c, b, False), TAIL, base))
    return out + [shifted(dot(spots[0][0] - cx, cy - spots[0][1], w, h, height), cx, -cy)]


def header(spots, body, lead, height, kind, pitch) -> list:
    """Vertical header, socket or shrouded header. `body` is x0, y0, x1, y1."""
    x0, y0, x1, y1 = body
    cx, cy, w, h = (x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0
    base = height - MARK if kind == "PinSocket" else min(pitch, 0.4 * height)
    out = [box("body", cx, cy, w, h, 0, base)]
    if kind == "BoxHeader":
        wall = min(1.0, 0.12 * w)
        out += [box("body", cx, cy + s * (h - wall) / 2, w, wall, base, height) for s in (-1, 1)]
        out += [box("body", cx + s * (w - wall) / 2, cy, wall, h - 2 * wall, base, height) for s in (-1, 1)]
    for x, y in spots:
        if kind == "PinSocket":
            out.append(pin(x, y, lead, TAIL, 0))
            slot = 1.3 * lead[0]
            out.append(box("mark", x, -y, slot, slot, height - 2 * MARK, height))
        else:
            out += [pin(x, y, lead, TAIL, 0), pin(x, y, lead, base, height if kind == "PinHeader" else 0.9 * height)]
    return out


def angled_header(spots, body, lead, height, kind, pitch, way, end) -> list:
    """Right-angle header. `way` is 1 when it points to the right, `end` the x of the pin tips."""
    x0, y0, x1, y1 = body
    inner = x0 if way > 0 else x1
    cx, cy, w, h = (x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0
    columns = sorted({round(x, 6) for x, _ in spots}, key=lambda x: -way * x)  # nearest the body first
    step = min(pitch, height / len(columns))
    out = [box("body", cx, cy, w, h, 0, height)]
    size = lead[0]
    for x, y in spots:
        z = (columns.index(round(x, 6)) + 0.5) * step
        stop = way * (inner - x) + 0.05 * size
        part = bent([(0, TAIL), (0, z), (stop, z)], size, size, -y * way)
        out.append(shifted(turned(part, "right" if way > 0 else "left"), x, 0))
        outer = x1 if way > 0 else x0
        if kind == "PinHeader" and way * (end - outer) > 0.1:
            out.append(box("metal", (outer + end) / 2, -y, abs(end - outer), size, z - size / 2, z + size / 2))
    return out


def axial(prefix, pitch, length, diameter, lead) -> list:
    colour = {"R": "ceramic", "C": "capacitor", "L": "ferrite"}.get(prefix, "body")
    z, r = diameter / 2, diameter / 2
    out = [shifted(bar(colour, -length / 2, length / 2, r, z), pitch / 2, 0)]
    if prefix in ("D", "CP"):  # the cathode at pad 1, or the minus end at pad 2
        a, b = (-0.38, -0.26) if prefix == "D" else (0.30, 0.38)
        out.append(shifted(bar("mark", a * length, b * length, 1.02 * r, z), pitch / 2, 0))
    path = [(length / 2 - 0.05, max(z, lead)), (pitch / 2, max(z, lead)), (pitch / 2, TAIL)]
    return out + [shifted(turned(bent(path, lead, lead), side), pitch / 2, 0) for side in ("left", "right")]


def radial(prefix, shape, spots, body, lead, height) -> list:
    cx, cy = (sum(s[i] for s in spots) / 2 for i in (0, 1))
    w, h = body
    colour = {"CP": "body", "C": "capacitor", "L": "ferrite", "LED": "led", "Y": "metal", "R": "blue"}[prefix]
    top = height - MARK if prefix == "CP" else height
    out = []
    if shape == "round":
        r = w / 2
        if prefix == "LED" and height > 1.2 * r:
            out += [Round(colour, cx, -cy, 0, height - r, r, r),
                    Round(colour, cx, -cy, height - r, height - 0.02 * r, r, 0.199 * r, ball=r, middle=height - r)]
        else:
            out.append(Round(colour, cx, -cy, 0, top, r, r))
            if prefix == "CP":
                out.append(box("mark", cx + 0.72 * r, -cy, 0.2 * r, 0.9 * r, top - MARK, height))
    elif shape == "rect":
        out.append(box(colour, cx, -cy, w, h, 0, top))
        if prefix == "CP":
            out.append(box("mark", cx - 0.42 * w, -cy, 0.06 * w, 0.9 * h, top - MARK, height))
    else:
        out.append(shifted(prism(colour, oval(w, h), 0, top), cx, -cy))
    return out + [pin(x, y, lead, TAIL, 0) for x, y in spots]


def transistor(mount, spots, body, lead, height, tab_hole) -> list:
    """TO-92, TO-126, TO-220, TO-247. `body` is x0, y0, x1, y1 on the board."""
    x0, y0, x1, y1 = body
    cx, cy, w, h = (x0 + x1) / 2, -(y0 + y1) / 2, x1 - x0, y1 - y0
    b, c, _ = lead
    if mount == "round":
        r = w / 2
        out = [shifted(prism("body", cut_circle(r, h - r), 1.0, height), cx, -(y0 + r))]
        return out + [pin(x, y, lead, TAIL, 1.0) for x, y in spots]
    if mount == "vertical":
        plate, low = min(1.3, 0.3 * h), min(4.0, 0.2 * height)
        out = [box("body", cx, cy - plate / 2, w, h - plate, low, 0.65 * height),
               box("metal", cx, cy + (h - plate) / 2, w, plate, low, height)]
        return out + [pin(x, y, lead, TAIL, low) for x, y in spots]
    plate, split = 0.3 * height, 0.6 * h  # lying on its tab; the leads are bent up into the body
    out = [box("metal", cx, cy, w, h, 0, plate),
           box("body", cx, cy - (h - split) / 2, w, split, plate, height)]
    z = plate + 0.35 * (height - plate)
    for x, y in spots:
        out.append(shifted(turned(bent([(0, TAIL), (0, z), (y - y1 + 0.05, z)], c, b, -x), "top"), 0, -y))
    if tab_hole:
        out.append(Round("body", tab_hole[0], -tab_hole[1], plate, plate + MARK, tab_hole[2] / 2, tab_hole[2] / 2))
    return out


def metal_can(spots, center, flange, can, lead, height, tab) -> list:
    """`tab` is its angle, how far it sticks out and its width."""
    x, y = center[0], -center[1]
    rim = min(0.4, 0.1 * height)
    out = [Round("metal", x, y, 0, rim, flange / 2, flange / 2), Round("metal", x, y, rim, height, can / 2, can / 2)]
    angle, out_by, width = tab
    if out_by > 0:
        c, s = math.cos(math.radians(angle)), -math.sin(math.radians(angle))
        u0, u1, v = flange / 2 * 0.95, flange / 2 + out_by, width / 2
        corners = [(u0, -v), (u1, -v), (u1, v), (u0, v)]
        out.append(shifted(prism("metal", [(u * c - q * s, u * s + q * c) for u, q in corners], 0, 0.95 * rim), x, y))
    return out + [Round("metal", a, -b, TAIL, 0, lead / 2, lead / 2) for a, b in spots]


def pin_grid(spots, center, body, lead, height) -> list:
    x, y = center[0], -center[1]
    low = min(1.0, 0.3 * height)
    out = [box("ceramic", x, y, *body, low, height - MARK)]
    out += [Round("metal", a, -b, TAIL, low, lead / 2, lead / 2) for a, b in spots]
    return out + [shifted(dot(-body[0], body[1], *body, height), x, y)]


def edge_connector(signal, inner, outer, length, width, out, board) -> list:
    """The board is on the left with its top at z = 0."""
    pin, flange, leg = min(signal, 1.27), min(1.7, 0.3 * out), (outer - inner) / 2
    axis, z = pin / 2, min(1.0, 0.2 * width)
    tall = 2 * max(board + z + axis, width / 2)
    parts = [box("gold", flange / 2, 0, flange, width, axis - tall / 2, axis + tall / 2),
             bar("gold", flange, out, 0.5 * min(width, 6.35), axis), bar("gold", -0.9 * length, 0, pin / 2, axis)]
    for s in (-1, 1):
        y = s * (inner + leg) / 2
        parts += [box("gold", -0.45 * length, y, 0.9 * length, 0.7 * leg, a, b) for a, b in ((0, z), (-board - z, -board))]
    return parts


def board_connector(lead, leg, spacing, body, barrel, out, height) -> list:
    """`out` is how far an angled connector reaches to the right, or 0 for a straight one."""
    half = spacing / 2
    parts = [Round("gold", 0, 0, TAIL, 0, lead / 2, lead / 2)]
    parts += [box("gold", x, y, leg, leg, TAIL, 0) for x in (-half, half) for y in (-half, half)]
    if out:
        return parts + [box("gold", 0, 0, body, body, 0, height), bar("gold", body / 2, out, min(barrel, 0.95 * height) / 2, height / 2)]
    low = min(2.0, height / 3)
    return parts + [box("gold", 0, 0, body, body, 0, low), Round("gold", 0, 0, low, height, barrel / 2, barrel / 2)]


def shield(body, wall, height) -> list:
    (w, h), lid = body, min(wall, height / 2)
    walls = [box("metal", 0, s * (h - wall) / 2, w, wall, 0, height - lid) for s in (-1, 1)]
    walls += [box("metal", s * (w - wall) / 2, 0, wall, h - 2 * wall, 0, height - lid) for s in (-1, 1)]
    return [box("metal", 0, 0, w, h, height - lid, height), *walls]
