"""Through-hole footprints. The holes follow IPC-2222 and the pads IPC-2221.

Pin 1 is at the origin, as in KiCad's own through-hole libraries, and y points down.
"""
from __future__ import annotations

import math
from functools import partial

from . import hole_models as model
from .dims import Dim
from .families import MakerPads, Pattern, Rules
from .footprint import (COURTYARD_WIDTH, FAB_WIDTH, HOLE, MIN_HOLE_WEB, MIN_SILK_LINE, SILK_TO_BODY, SILK_WIDTH, VIA_RING,
                        Arc, Footprint, Pad, Poly, _balls, _clip, _suffix, ball_row)
from .goals import HOLE_COURTYARD, HOLES, Density, Goals

MIN_RING, GOOD_RING = 0.10, 0.15  # copper around a hole when a pad is made narrower to fit the pitch
GRID = 2.54
LEADS = {"R": ("resistor", ""), "C": ("capacitor", ""), "L": ("inductor", ""), "D": ("diode", "the cathode"),
         "CP": ("polarized capacitor", "positive"), "LED": ("LED", "the cathode"), "Y": ("crystal", "")}


def up(value: float, grid: float) -> float:
    return round(math.ceil(value / grid - 1e-6) * grid, 6)


def diagonal(width: Dim, thick: Dim | None) -> float:
    """The largest size of a lead: its diameter, or the diagonal of a flat or square one."""
    return math.hypot(width.max, thick.max) if thick else width.max


def _holes(lead: float, density: Density, rules: Rules, maker: MakerPads | None) -> Pattern:
    if lead <= 0:
        raise ValueError("the lead must be thicker than 0")
    extra, copper = HOLES[density]
    hole = up(lead + extra, 0.05)
    pad = round(hole + copper, 6)
    if maker:
        hole, pad = maker.hole, maker.width
        if not 0 < hole < pad:
            raise ValueError("the recommended pads need a hole above 0 and a pad larger than the hole")
    p = Pattern(Goals(0, 0, 0, HOLE_COURTYARD[density] if rules.courtyard is None else rules.courtyard),
                maker=bool(maker), hole=hole, ball=pad, source="the IPC hole and pad rules")
    if maker and hole < lead - 1e-9:
        p.warnings.append(f"the hole is smaller than the largest lead, {lead:.2f} mm")
    return p


def _apart(dx, dy, w, h, corners) -> float:
    """Copper to copper between two pads of w by h, whose corners have these radii."""
    a, b = corners
    return math.hypot(max(dx - w + a + b, 0), max(dy - h + a + b, 0)) - a - b


def _pads(spots, p: Pattern, rules: Rules, square: bool = True) -> list[Pad]:
    """Round pads, made smaller where the pitch asks for it. The first one gets corners when `square` is set."""
    far = p.ball + rules.pad_gap + MIN_HOLE_WEB
    steps = set()  # from each hole to those close by, and whether the first pad is one of the two
    order = sorted((x, y, not i) for i, (_, x, y) in enumerate(spots))
    for i, (x, y, first) in enumerate(order):
        for a, b, other in order[i + 1:]:
            if a - x > far:
                break
            if abs(b - y) <= far:
                steps.add((round(a - x, 6), round(abs(b - y), 6), square and (first or other)))
    web = min((math.hypot(dx, dy) for dx, dy, _ in steps), default=math.inf) - p.hole
    if web <= 0:
        raise ValueError("the holes overlap; check the pitch and the lead size")

    def corner(w, h, first):
        return min(rules.corner * min(w, h), rules.corner_max) if first else min(w, h) / 2

    def closest(w, h, every=True):
        return min((_apart(dx, dy, w, h, (corner(w, h, first), corner(w, h, False))) for dx, dy, first in steps
                    if every or min(dx, dy) < 1e-6), default=math.inf)

    w = h = p.ball
    if not p.maker:
        least = p.hole + 2 * MIN_RING
        beside, below = (min((s[k] for s in steps if s[1 - k] < 1e-6), default=math.inf) for k in (0, 1))
        w, h = (round(max(least, math.floor((near - rules.pad_gap) * 100 + 1e-6) / 100), 6)
                if near - rules.pad_gap < p.ball else p.ball for near in (beside, below))
        while max(w, h) > least and closest(w, h) < min(rules.pad_gap, closest(w, h, False)) - 1e-9:
            w, h = (round(max(least, min(v, max(w, h) - 0.01)), 6) for v in (w, h))
    gap = closest(w, h)
    if gap <= 1e-9:
        raise ValueError("the pads would touch; check the pitch and the lead size")
    if gap < rules.pad_gap - 1e-9:
        p.warnings.append(f"only {gap:.3f} mm between pads")
    if web < MIN_HOLE_WEB - 1e-9:
        p.warnings.append(f"only {web:.2f} mm between holes")
    ring = (min(w, h) - p.hole) / 2
    if ring < GOOD_RING - 1e-9:
        p.warnings.append(f"only {ring:.3f} mm of copper around the holes")
    first = dict(corner=rules.corner, corner_max=rules.corner_max)
    other = dict(corner=0.5, corner_max=math.inf)
    return [Pad(n, round(x, 6), round(y, 6), w, h, HOLE, drill=p.hole, **(other if i or not square else first))
            for i, (n, x, y) in enumerate(spots)]


def _numbered(places, omit, keep):
    """Pin numbers for the places, in order."""
    if any(not 1 <= n <= len(places) for n in omit):
        raise ValueError(f"omitted positions must be between 1 and {len(places)}")
    if 1 in omit:
        raise ValueError("position 1 cannot be omitted, because the pin 1 mark points at it")
    kept = [(n, place) for n, place in enumerate(places, 1) if n not in omit]
    return [(str(n if keep else i), *place) for i, (n, place) in enumerate(kept, 1)]


def _around(x, y, w: float, h: float):
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def _grown(box, by):
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def _union(*boxes):
    return tuple(f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))


class _Silk:
    """Silkscreen and fabrication outlines; silkscreen lines stop before the pads."""

    def __init__(self, pads, rules: Rules):
        self.keep = rules.silk_gap + SILK_WIDTH / 2
        self.boxes = [_grown(q.box, self.keep) for q in pads]
        self.out: list[Poly | Arc] = []

    def line(self, a, b):
        """A line along x or along y."""
        (x0, y0), (x1, y1) = sorted((a, b))
        if abs(y0 - y1) < 1e-9:
            for u, v in _clip(x0, x1, [(q[0], q[2]) for q in self.boxes if q[1] < y0 < q[3]]):
                self.out.append(Poly("F.SilkS", SILK_WIDTH, ((u, round(y0, 4)), (v, round(y0, 4)))))
        else:
            for u, v in _clip(y0, y1, [(q[1], q[3]) for q in self.boxes if q[0] < x0 < q[2]]):
                self.out.append(Poly("F.SilkS", SILK_WIDTH, ((round(x0, 4), u), (round(x0, 4), v))))

    def rect(self, box, sides="left top right bottom"):
        x0, y0, x1, y1 = box
        for side, a, b in (("left", (x0, y0), (x0, y1)), ("top", (x0, y0), (x1, y0)),
                           ("right", (x1, y0), (x1, y1)), ("bottom", (x0, y1), (x1, y1))):
            if side in sides:
                self.line(a, b)

    def arc(self, x, y, r, start=0, end=360):
        whole = Arc("F.SilkS", SILK_WIDTH, round(x, 4), round(y, 4), round(r, 4), start, end)
        steps = max(8, math.ceil(end - start))
        angles = [start + (end - start) * k / steps for k in range(steps + 1)]
        free = [not any(a < u < c and b < v < d for a, b, c, d in self.boxes) for u, v in map(whole.at, angles)]
        if all(free):
            self.out.append(whole)
            return
        if whole.full:  # begin in a gap, so that no piece is cut at the start angle
            k = free.index(False)
            angles = angles[k:-1] + [a + 360 for a in angles[:k + 1]]
            free = free[k:-1] + free[:k + 1]
        first = None
        for k, clear in enumerate([*free, False]):
            if clear and first is None:
                first = k
            elif not clear and first is not None:
                a, b = angles[first], angles[k - 1]
                if math.radians(b - a) * r >= MIN_SILK_LINE:
                    self.out.append(Arc("F.SilkS", SILK_WIDTH, whole.x, whole.y, whole.r, round(a, 4), round(b, 4)))
                first = None

    def arrow(self, pad: Pad, edge: float, way: int = -1):
        """Points at pin 1 from outside the body, whose side is at x = `edge`."""
        beside = pad.x + way * (pad.w / 2 + self.keep)
        tip = round(way * max(way * beside, way * edge + 0.12), 4)
        self.out.append(Poly("F.SilkS", SILK_WIDTH, tuple(
            (round(x, 4), round(pad.y + y, 4)) for x, y in ((tip, 0), (tip + way * 0.3, -0.15), (tip + way * 0.3, 0.15))),
            True))

    def plus(self, x, y, size=0.8):
        """A plus sign that ends at x."""
        half = size / 2
        x -= half
        self.out += [Poly("F.SilkS", SILK_WIDTH, tuple((round(a, 4), round(b, 4)) for a, b in line))
                     for line in (((x - half, y), (x + half, y)), ((x, y - half), (x, y + half)))]

    def fab(self, *points):
        self.out.append(Poly("F.Fab", FAB_WIDTH, tuple((round(x, 4), round(y, 4)) for x, y in points)))

    def fab_rect(self, box, pin1=False):
        x0, y0, x1, y1 = box
        c = min(1.0, min(x1 - x0, y1 - y0) / 4) if pin1 else 0
        corner = [(x0 + c, y0), (x1, y0), (x1, y1), (x0, y1)] + ([(x0, y0 + c)] if c else [])
        self.fab(*corner)

    def fab_arc(self, x, y, r, start=0, end=360):
        self.out.append(Arc("F.Fab", FAB_WIDTH, round(x, 4), round(y, 4), round(r, 4), start, end))


OFF = SILK_TO_BODY + SILK_WIDTH / 2


def _done(p: Pattern, name, auto, descr, tags, pads, silk: _Silk, outline, body, density, rules, solids,
          mount="through_hole", circle=None) -> Footprint:
    """`outline` is the largest body; `circle` is x, y and r of a round courtyard, when the pads are inside it."""
    excess = p.goals.courtyard
    drawn = silk.out
    edge = _grown(_union(outline, *(q.box for q in pads)), excess)
    if circle and all(math.hypot(max(abs(q.x - circle[0]) + q.w / 2, 0), max(abs(q.y - circle[1]) + q.h / 2, 0))
                      <= circle[2] + 1e-9 or math.hypot(q.x - circle[0], q.y - circle[1]) + max(q.w, q.h) / 2
                      <= circle[2] + 1e-9 for q in pads):
        x, y, r = circle
        r = up(r + excess, 0.05)
        edge = x - r, y - r, x + r, y + r
        drawn.append(Arc("F.CrtYd", COURTYARD_WIDTH, round(x, 4), round(y, 4), r))
    else:
        edge = (-up(-edge[0], 0.05), -up(-edge[1], 0.05), up(edge[2], 0.05), up(edge[3], 0.05))
        a, b, c, d = edge
        drawn.append(Poly("F.CrtYd", COURTYARD_WIDTH, ((a, b), (c, b), (c, d), (a, d))))
    p.courtyard = round(edge[2] - edge[0], 6), round(edge[3] - edge[1], 6)
    if mount == "through_hole":
        descr += ", holes and pads from the datasheet" if p.maker else \
            f", holes and pads by IPC-2222 and IPC-2221, density level {density.value}"
        auto += _suffix(density)
    descr += ", generated by ipc-pretty"
    center = round((edge[0] + edge[2]) / 2, 4), round((edge[1] + edge[3]) / 2, 4)
    return Footprint(name or auto, descr, tags, pads, drawn, body, p.courtyard, p, list(p.warnings), solids, center, mount)


def dual(body_x: Dim, body_y: Dim, lead_width: Dim, lead_thick: Dim, pitch: float, pins: int, *, row: float = 7.62,
         rows: int = 2, omit: tuple[int, ...] = (), keep_numbers: bool = True, style: str = "",
         height: float | None = None, density: Density = Density.NOMINAL, rules: Rules = Rules(),
         maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """DIP with two rows `row` apart, numbered around, or SIP with one. Also sockets and oscillator cans.

    `pins` counts all positions, including any in `omit`.
    """
    density = Density(density)
    if rows not in (1, 2) or pins < rows or pins % rows or pitch <= 0 or (rows == 2 and row <= 0):
        raise ValueError("a DIP needs an even pin count, and a pitch and a row spacing above 0")
    side = pins // rows
    if (side - 1) * pitch + lead_width.max > body_y.max:
        raise ValueError(f"{side} pins at {pitch:g} mm pitch do not fit on a {body_y.nom:g} mm side")
    p = _holes(diagonal(lead_width, lead_thick), density, rules, maker)
    places = [(0, i * pitch) for i in range(side)]
    if rows == 2:
        places += [(row, i * pitch) for i in reversed(range(side))]
    spots = _numbered(places, omit, keep_numbers)
    pads = _pads(spots, p, rules)
    cx, cy = row / 2 if rows == 2 else 0, (side - 1) * pitch / 2
    big, real = (_around(cx, cy, *size) for size in ((body_x.max, body_y.max), (body_x.nom, body_y.nom)))
    silk = _Silk(pads, rules)
    x0, y0, x1, y1 = _grown(big, OFF)
    inner = pads[0].w / 2 + silk.keep
    if rows == 2 and -inner < x0 < inner:  # the sides run between the pad rows
        x0, x1 = inner, row - inner
        if x1 - x0 < 1:
            raise ValueError("the pad rows are too close together; check the row spacing")
    notch = min(1.0, (x1 - x0) / 6)
    silk.rect((x0, y0, x1, y1), "left right bottom")
    silk.line((x0, y0), (cx - notch, y0))
    silk.line((cx + notch, y0), (x1, y0))
    if rows == 2:
        silk.arc(cx, y0, notch, 0, 180)
    else:
        silk.line((cx - notch, y0), (cx + notch, y0))
    silk.arrow(pads[0], x0)
    silk.fab_rect(real, pin1=True)
    n = len(pads)
    kind = style or ("DIP" if rows == 2 else "SIP")
    auto = f"{kind}-{n}" + (f"_W{row:g}mm" if rows == 2 else "") + ("" if pitch == GRID else f"_P{pitch:g}mm")
    descr = (f"{kind}, {n} pins, {body_x.nom:g}x{body_y.nom:g} mm body, {pitch:g} mm pitch"
             + (f", {row:g} mm between the rows" if rows == 2 else ""))
    solids = partial(model.dual, [q[1:] for q in spots], (cx, cy), (body_x.nom, body_y.nom),
                     (lead_width.nom, lead_thick.nom), height or (4.5 if rows == 2 else 7.0))
    return _done(p, name, auto, descr, f"{kind} THT", pads, silk, big, (body_x.nom, body_y.nom), density, rules, solids)


HEADERS = {"PinHeader": "pin header", "PinSocket": "socket", "BoxHeader": "shrouded header"}


def header(lead: Dim, pitch: float, pins: int, rows: int = 1, *, kind: str = "PinHeader", angled: bool = False,
           row: float = 0, body_x: float = 0, body_y: float = 0, body_out: float = 1.5, pin_out: float = 6.0,
           numbers: str = "across", round_pins: bool = False, omit: tuple[int, ...] = (), keep_numbers: bool = True,
           height: float | None = None, density: Density = Density.NOMINAL, rules: Rules = Rules(),
           maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """Pin header, socket or shrouded header; `pins` is per row.

    lead       side of the square pins, or the diameter with round_pins
    row        between the rows; 0 means the same as the pitch
    body_x     plastic across the rows, or along the pins of an angled one; 0 is one pitch per row
    body_y     plastic along the rows; 0 is one pitch per pin
    body_out   angled: from the last row to the plastic
    pin_out    angled pin header: from the plastic to the pin tips
    numbers    "across" counts 1-2, 3-4 over the rows, "along" one row after the other, "around" like an IC

    Pin 2 of a socket with "across" is left of pin 1, and the opening of an angled one points left, so that
    it mates with the pin header of the same form.
    """
    density = Density(density)
    row = row or pitch
    if kind not in HEADERS:
        raise ValueError(f"kind must be one of {', '.join(HEADERS)}")
    if not 1 <= rows <= 4 or pins < 1 or min(pitch, row) <= 0 or min(body_x, body_y, body_out, pin_out) < 0:
        raise ValueError("a header needs 1 to 4 rows, at least one pin and a pitch above 0")
    if numbers not in ("across", "along", "around") or (numbers == "around" and rows != 2):
        raise ValueError("counting around needs two rows" if numbers == "around" else "numbers must be across, along or around")
    way = -1 if kind == "PinSocket" else 1
    grid = {"across": [(c, r) for r in range(pins) for c in range(rows)],
            "along": [(c, r) for c in range(rows) for r in range(pins)],
            "around": [(0, r) for r in range(pins)] + [(1, r) for r in reversed(range(pins))]}[numbers]
    p = _holes(diagonal(lead, None if round_pins else lead), density, rules, maker)
    spots = _numbered([(way * c * row, r * pitch) for c, r in grid], omit, keep_numbers)
    pads = _pads(spots, p, rules)
    last = (rows - 1) * row
    high, cy = body_y or pins * pitch, (pins - 1) * pitch / 2
    if high < (pins - 1) * pitch + lead.max:
        raise ValueError("the plastic must be at least as long as the row of pins")
    tip = None
    if angled:
        deep = body_x or pitch
        inner = last + body_out
        tip = inner + deep + (pin_out if kind == "PinHeader" else 0)
        body = (inner, cy - high / 2, inner + deep, cy + high / 2)
        if way < 0:
            body = (-body[2], body[1], -body[0], body[3])
    else:
        wide = body_x or (rows - 1) * row + pitch
        if wide < last + lead.max:
            raise ValueError("the plastic must be wider than the rows of pins")
        body = _around(way * last / 2, cy, wide, high)
    silk = _Silk(pads, rules)
    line = _grown(body, OFF)
    silk.rect(line)
    outline = body
    if angled and kind == "PinHeader" and pin_out:
        half = lead.nom / 2
        outline = _union(body, (tip - 0.01, cy, tip, cy))
        for y in sorted({y for _, _, y in spots}):
            silk.fab((body[2], y - half), (tip, y - half), (tip, y + half), (body[2], y + half))
            silk.line((line[2], y - half), (tip, y - half))
            silk.line((line[2], y + half), (tip, y + half))
    silk.arrow(pads[0], line[2] if way < 0 else line[0], -way)
    silk.fab_rect(body, pin1=not angled and way > 0)
    n, turn = len(pads), "Horizontal" if angled else "Vertical"
    shape = {"PinHeader": "PinHeader", "PinSocket": "PinSocket", "BoxHeader": "IDC-Header"}[kind]
    steps = f"{pitch:g}" if row == pitch or rows == 1 else f"{pitch:g}x{row:g}"
    missing = f"_{n}Pins" if omit else ""
    auto = f"{shape}_{rows}x{pins:02d}{missing}_P{steps}mm_{turn}"
    descr = f"{'Right-angle' if angled else 'Vertical'} {HEADERS[kind]}, {rows}x{pins}, {steps} mm pitch"
    places = [q[1:] for q in spots]
    size = (lead.nom, lead.nom, round_pins)
    if angled:
        solids = partial(model.angled_header, places, body, size, height or rows * pitch, kind, pitch, way, way * tip)
    else:
        solids = partial(model.header, places, body, size, height or 8.5, kind, pitch)
    return _done(p, name, auto, descr, f"{HEADERS[kind]} THT", pads, silk, outline,
                 (round(body[2] - body[0], 6), round(high, 6)), density, rules, solids)


def axial(length: Dim, diameter: Dim, lead: Dim, *, pitch: float = 0, prefix: str = "R", style: str = "",
          density: Density = Density.NOMINAL, rules: Rules = Rules(), maker: MakerPads | None = None,
          name: str | None = None) -> Footprint:
    """Axial resistor, diode, capacitor or inductor, lying flat.

    `pitch` is the distance between the holes; 0 takes the next 2.54 mm step that leaves room for the bends:
    0.8 mm or one lead diameter of straight lead on each side, then a bend with a radius of one to two diameters.
    """
    density = Density(density)
    if prefix not in ("R", "D", "C", "CP", "L"):
        raise ValueError("prefix must be R, D, C, CP or L")
    d = lead.max
    bend = max(0.8, d) + d * (1 if d < 0.8 else 1.5 if d <= 1.2 else 2) + d / 2
    least = length.max + 2 * bend
    p = _holes(d, density, rules, maker)
    pitch = pitch or up(least, GRID)
    if pitch < length.max + d:
        raise ValueError("the holes must be further apart than the body is long")
    if pitch < least - 1e-9:
        p.warnings.append(f"tight bends: the leads need {least:.1f} mm between the holes")
    what, pad1 = LEADS[prefix]
    pads = _pads([("1", 0, 0), ("2", pitch, 0)], p, rules, square=bool(pad1))
    big, real = (_around(pitch / 2, 0, *size) for size in ((length.max, diameter.max), (length.nom, diameter.nom)))
    silk, line = _Silk(pads, rules), _grown(big, OFF)
    silk.rect(line)
    silk.line((0, 0), (line[0], 0))
    silk.line((line[2], 0), (pitch, 0))
    silk.fab_rect(real)
    silk.fab((0, 0), (real[0], 0))
    silk.fab((real[2], 0), (pitch, 0))
    if prefix == "D":  # a band on an electrolytic capacitor would mean minus
        for x in (real[0] + 0.15 * length.nom, real[0] + 0.15 * length.nom + 0.12):
            silk.line((x, line[1]), (x, line[3]))
        silk.fab((real[0] + 0.15 * length.nom, real[1]), (real[0] + 0.15 * length.nom, real[3]))
    if prefix == "CP":
        silk.plus(min(line[0], pads[0].box[2]) - 0.2, line[1] - 0.2)
    size = f"L{length.nom:g}mm_D{diameter.nom:g}mm"
    auto = f"{prefix}_{style}_P{pitch:g}mm_Horizontal" if style else f"{prefix}_Axial_{size}_P{pitch:g}mm_Horizontal"
    descr = f"Axial {what}, body {length.nom:g} mm long and {diameter.nom:g} mm thick, {pitch:g} mm between the holes"
    if pad1:
        descr += f", pad 1 is {pad1}"
    solids = partial(model.axial, prefix, pitch, length.nom, diameter.nom, lead.nom)
    return _done(p, name, auto, descr, f"{what} axial THT", pads, silk, big, (length.nom, diameter.nom), density, rules,
                 solids)


def radial(body_x: Dim, lead_width: Dim, pitch: float, *, body_y: Dim | None = None, lead_thick: Dim | None = None,
           shape: str = "round", offset: float = 0, prefix: str = "CP", height: float | None = None,
           density: Density = Density.NOMINAL, rules: Rules = Rules(), maker: MakerPads | None = None,
           name: str | None = None) -> Footprint:
    """Standing part with two leads on one side: electrolytic, film and disc capacitors, LEDs, inductors, varistors
    and HC-49 crystals.

    shape     "round" with diameter body_x, or "rect" or "oval" with sizes body_x and body_y
    offset    how far pin 2 is shifted across the body, as on some disc parts
    """
    density = Density(density)
    if prefix not in ("CP", "C", "L", "LED", "Y", "R"):
        raise ValueError("prefix must be CP, C, L, LED, Y or R")
    if shape not in ("round", "rect", "oval"):
        raise ValueError("shape must be round, rect or oval")
    if shape == "round":
        body_y = body_x
    elif body_y is None:
        raise ValueError("a body that is not round needs body_y too")
    if pitch <= 0 or offset < 0:
        raise ValueError("the lead spacing must be above 0")
    p = _holes(diagonal(lead_width, lead_thick), density, rules, maker)
    what, pad1 = LEADS[prefix]
    spots = [("1", 0, 0), ("2", pitch, offset)]
    pads = _pads(spots, p, rules, square=bool(pad1))
    cx, cy = pitch / 2, offset / 2
    big, real = (_around(cx, cy, *size) for size in ((body_x.max, body_y.max), (body_x.nom, body_y.nom)))
    silk, line = _Silk(pads, rules), _grown(big, OFF)
    circle = None
    if shape == "rect":
        silk.rect(line)
        silk.fab_rect(real)
    elif shape == "oval":
        for draw, lines, box in ((silk.arc, silk.line, line), (silk.fab_arc, silk.fab, real)):
            _oval(draw, lines, box)
    else:
        r, size = body_x.max / 2 + OFF, body_x.nom / 2
        circle = cx, cy, body_x.max / 2
        if prefix == "LED":  # the flat side is at the cathode
            for draw, lines, radius in ((silk.arc, silk.line, r), (silk.fab_arc, silk.fab, size)):
                half = 32
                x, y = cx - radius * math.cos(math.radians(half)), radius * math.sin(math.radians(half))
                draw(cx, cy, radius, half - 180, 180 - half)
                lines((x, cy - y), (x, cy + y))
        else:
            silk.arc(cx, cy, r)
            silk.fab_arc(cx, cy, size)
    if prefix == "CP":
        y = cy - 0.32 * body_y.max
        edge = cx - math.sqrt((body_x.max / 2 + OFF) ** 2 - (abs(y - cy) - 0.4 if body_x.max > 2.5 else 0) ** 2) \
            if shape == "round" else line[0]
        silk.plus(min(edge, pads[0].box[0] - silk.keep + SILK_WIDTH / 2) - 0.2, y)
    elif prefix == "LED" and shape != "round":
        silk.arrow(pads[0], line[0])
    size = {"round": f"D{body_x.nom:g}mm", "rect": f"L{body_x.nom:g}mm_W{body_y.nom:g}mm",
            "oval": f"{'L' if prefix == 'Y' else 'D'}{body_x.nom:g}mm_W{body_y.nom:g}mm"}[shape]
    form = {"round": "Radial", "rect": "Rect", "oval": "Disc"}[shape]
    steps = f"P{pitch:g}mm" + (f"_Offset{offset:g}mm" if offset else "")
    auto = {"LED": f"LED_{size}_{steps}", "Y": f"Crystal_{size}_{steps}"}.get(prefix, f"{prefix}_{form}_{size}_{steps}")
    body = f"{body_x.nom:g} mm" if shape == "round" else f"{body_x.nom:g}x{body_y.nom:g} mm"
    descr = f"Radial {what}, {body} body, {pitch:g} mm lead spacing" + (f", pad 1 is {pad1}" if pad1 else "")
    thick = lead_thick.nom if lead_thick else lead_width.nom
    usual = {"CP": 1.5 * body_x.nom, "LED": 1.7 * body_x.nom, "Y": 3.5}.get(
        prefix, 1.2 * body_x.nom if shape == "round" else body_x.nom if shape == "oval" else 1.3 * body_x.nom)
    solids = partial(model.radial, prefix, shape, [q[1:] for q in spots], (body_x.nom, body_y.nom),
                     (lead_width.nom, thick, lead_thick is None), height or usual)
    return _done(p, name, auto, descr, f"{what} radial THT", pads, silk, big, (body_x.nom, body_y.nom), density, rules,
                 solids, circle=circle)


def _oval(arc, line, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    r, cx, cy = min(w, h) / 2, (x0 + x1) / 2, (y0 + y1) / 2
    if w >= h:
        arc(x0 + r, cy, r, 90, 270)
        arc(x1 - r, cy, r, -90, 90)
        if w - h > 1e-6:
            line((x0 + r, y0), (x1 - r, y0))
            line((x0 + r, y1), (x1 - r, y1))
    else:
        arc(cx, y0 + r, r, 180, 360)
        arc(cx, y1 - r, r, 0, 180)
        line((x0, y0 + r), (x0, y1 - r))
        line((x1, y0 + r), (x1, y1 - r))


def transistor(body_x: Dim, body_y: Dim, lead_width: Dim, lead_thick: Dim | None, pitch: float, pins: int = 3, *,
               mount: str = "vertical", back: float = 0, stagger: float = 0, body_out: float = 3.8, body_len: float = 15.65,
               tab_hole: float = 0, tab_hole_at: float = 2.8, style: str = "TO-220", height: float | None = None,
               density: Density = Density.NOMINAL, rules: Rules = Rules(), maker: MakerPads | None = None,
               name: str | None = None) -> Footprint:
    """TO-220, TO-247, TO-126 or TO-92: leads in one line, seen from above with the front of the part below.

    mount        "vertical", "horizontal" when it lies on its tab, or "round" for TO-92
    body_y       body thickness
    back         from the middle of the leads to the back of the body, which is the tab or the round side;
                 0 puts the leads in the middle, or in the middle of the circle on TO-92
    stagger      every second lead is moved towards the back by this much
    body_out     lying: from the holes to the body
    body_len     lying: body and tab
    tab_hole     lying: diameter of the hole for the screw, 0 for none; tab_hole_at is its distance from the tab end
    """
    density = Density(density)
    if mount not in ("vertical", "horizontal", "round"):
        raise ValueError("mount must be vertical, horizontal or round")
    if pins < 2 or pitch <= 0 or min(back, stagger, tab_hole) < 0:
        raise ValueError("need at least two leads and a pitch above 0")
    last = (pins - 1) * pitch
    if last + lead_width.max > body_x.max + (pitch if mount == "round" else 0):
        raise ValueError(f"{pins} leads at {pitch:g} mm pitch do not fit on a {body_x.nom:g} mm body")
    p = _holes(diagonal(lead_width, lead_thick), density, rules, maker)
    spots = [(str(i + 1), i * pitch, -stagger if i % 2 else 0) for i in range(pins)]
    pads = _pads(spots, p, rules)
    cx = last / 2
    back = back or (body_x.nom / 2 if mount == "round" else body_y.nom / 2)
    if back > body_y.max:
        raise ValueError("the leads must be inside the body; check the distance to its back")
    extra = (body_y.max - body_y.nom) / 2
    if mount == "horizontal":
        if min(body_out, body_len) <= 0:
            raise ValueError("a lying part needs a body length and a distance from the holes to the body")
        real = (cx - body_x.nom / 2, -body_out - body_len, cx + body_x.nom / 2, -body_out)
        big = (cx - body_x.max / 2, real[1], cx + body_x.max / 2, real[3])
    else:
        real = (cx - body_x.nom / 2, -back, cx + body_x.nom / 2, body_y.nom - back)
        big = (cx - body_x.max / 2, real[1] - extra, cx + body_x.max / 2, real[3] + extra)
    silk, line = _Silk(pads, rules), _grown(big, OFF)
    hole = None
    if mount == "round":
        for draw, lines, box, width in ((silk.arc, silk.line, line, body_x.max + 2 * OFF),
                                        (silk.fab_arc, silk.fab, real, body_x.nom)):
            r = width / 2
            y = box[1] + r
            flat = min(r, max(0.0, box[3] - y))
            a = math.degrees(math.asin(flat / r))
            draw(cx, y, r, 180 - a, 360 + a)
            lines((cx - math.sqrt(r * r - flat * flat), y + flat), (cx + math.sqrt(r * r - flat * flat), y + flat))
    else:
        silk.rect(line)
        silk.fab_rect(real)
        if mount == "vertical":
            plate = real[1] + min(1.3, 0.3 * body_y.nom)
            silk.fab((real[0], plate), (real[2], plate))
        else:
            for _, x, y in spots:
                silk.line((x, y), (x, line[3]))
                silk.fab((x, y), (x, real[3]))
            if tab_hole:
                if not tab_hole / 2 < tab_hole_at < body_len - tab_hole / 2:
                    raise ValueError("the screw hole must be inside the tab")
                hole = cx, real[1] + tab_hole_at, tab_hole
    silk.arrow(pads[0], line[0] if mount != "horizontal" else 0)
    if hole:
        pads.append(Pad("", round(hole[0], 6), round(hole[1], 6), tab_hole, tab_hole, HOLE, drill=tab_hole, corner=0.5,
                        corner_max=math.inf, plated=False))
    turn = {"vertical": "_Vertical", "horizontal": "_Horizontal_TabDown", "round": "_Wide" if pitch > 2 else "_Inline"}[mount]
    if stagger:
        turn += "_Staggered"
    kind = style or "TO-220"
    auto = f"{kind}-{pins}{turn}"
    descr = f"{kind}, {pins} leads, {pitch:g} mm pitch, {body_x.nom:g}x{body_y.nom:g} mm body"
    descr += {"vertical": ", standing", "horizontal": ", lying on its tab", "round": ""}[mount]
    thick = lead_thick.nom if lead_thick else lead_width.nom
    usual = body_y.nom if mount == "horizontal" else 5.0 if mount == "round" else 1.95 * body_x.nom
    solids = partial(model.transistor, mount, [q[1:] for q in spots], real, (lead_width.nom, thick, lead_thick is None),
                     height or usual, hole)
    return _done(p, name, auto, descr, f"{kind} THT", pads, silk, big, (body_x.nom, body_y.nom), density, rules, solids)


def metal_can(body_x: Dim, lead: Dim, circle: float, pins: int, *, step: float = 0, tab_angle: float = 45, can: float = 0,
              tab_out: float = 0.8, tab_width: float = 0.8, style: str = "TO-39", height: float | None = None,
              density: Density = Density.NOMINAL, rules: Rules = Rules(), maker: MakerPads | None = None,
              name: str | None = None) -> Footprint:
    """TO-5, TO-18, TO-39, TO-99: leads on a circle, numbered anticlockwise from above, with pin 1 on the left.

    body_x      diameter of the flange
    circle      diameter of the circle through the leads
    step        degrees between two leads; 0 is 180 for two, 90 for three, else evenly spread
    tab_angle   degrees from the tab to pin 1
    """
    density = Density(density)
    step = step or {1: 0, 2: 180, 3: 90}.get(pins, 360 / max(pins, 1))
    if pins < 2 or circle <= 0 or (pins - 1) * step >= 360:
        raise ValueError("need at least two leads, and all of them within one turn of the circle")
    if circle + lead.max > body_x.max or can > body_x.max:
        raise ValueError("the leads and the can must be inside the flange")
    p = _holes(lead.max, density, rules, maker)
    r, cx = circle / 2, circle / 2
    spots = [(str(i + 1), round(cx - r * math.cos(math.radians(i * step)), 6), round(r * math.sin(math.radians(i * step)), 6))
             for i in range(pins)]
    pads = _pads(spots, p, rules)
    silk = _Silk(pads, rules)
    angle = 180 + tab_angle  # of the tab, on the screen
    for out, arc, radius in ((OFF, silk.arc, body_x.max / 2 + OFF), (0, silk.fab_arc, body_x.nom / 2)):
        half = math.degrees(math.asin(min(1, (tab_width / 2 + out) / radius))) if tab_out > 0 else 0
        arc(cx, 0, radius, angle + half, angle + 360 - half)
        if not half:
            continue
        c, s, v = math.cos(math.radians(angle)), math.sin(math.radians(angle)), tab_width / 2 + out
        u0, u1 = math.sqrt(radius ** 2 - v * v), radius + tab_out
        corners = [(round(cx + u * c - w * s, 4), round(u * s + w * c, 4)) for u, w in ((u0, -v), (u1, -v), (u1, v), (u0, v))]
        layer, width = ("F.SilkS", SILK_WIDTH) if out else ("F.Fab", FAB_WIDTH)
        silk.out += [Poly(layer, width, (a, b)) for a, b in zip(corners, corners[1:])]
    reach = body_x.max / 2 + max(tab_out, 0)
    big = _union(_around(cx, 0, body_x.max, body_x.max),
                 *([_around(cx + reach * math.cos(math.radians(angle)), reach * math.sin(math.radians(angle)), 0.01, 0.01)]
                   if tab_out > 0 else []))
    kind = style or "TO-39"
    descr = f"{kind}, {pins} leads on a {circle:g} mm circle, {body_x.nom:g} mm flange"
    solids = partial(model.metal_can, [q[1:] for q in spots], (cx, 0), body_x.nom, can or 0.9 * body_x.nom, lead.nom,
                     height or 0.6 * body_x.nom, (angle, tab_out, tab_width))
    return _done(p, name, f"{kind}-{pins}", descr, f"{kind} THT", pads, silk, big, (body_x.nom, body_x.nom), density, rules,
                 solids)


def pin_grid(body_x: Dim, body_y: Dim, lead: Dim, pitch: float, columns: int, rows: int, *, omit: tuple[str, ...] = (),
             height: float | None = None, density: Density = Density.NOMINAL, rules: Rules = Rules(),
             maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """PGA, seen from above with A1 at the top left. `omit` takes pins such as "A1" or blocks such as "D4-G7"."""
    density = Density(density)
    if pitch <= 0 or min(columns, rows) < 1:
        raise ValueError("need a positive pitch and at least one row and column")
    for n, body in ((columns, body_x), (rows, body_y)):
        if (n - 1) * pitch + lead.max > body.max:
            raise ValueError(f"{n} pins at {pitch:g} mm pitch do not fit on a {body.nom:g} mm side")
    gone = _balls(omit, columns, rows)
    spots = [(f"{ball_row(r)}{c + 1}", round(c * pitch, 6), round(r * pitch, 6))
             for r in range(rows) for c in range(columns) if (r, c) not in gone]
    if not spots:
        raise ValueError("every pin is omitted")
    p = _holes(lead.max, density, rules, maker)
    pads = _pads(spots, p, rules, square=(0, 0) not in gone)
    cx, cy = (columns - 1) * pitch / 2, (rows - 1) * pitch / 2
    big, real = (_around(cx, cy, *size) for size in ((body_x.max, body_y.max), (body_x.nom, body_y.nom)))
    silk, line = _Silk(pads, rules), _grown(big, OFF)
    silk.rect(line)
    x, y = line[:2]
    silk.out.append(Poly("F.SilkS", SILK_WIDTH, tuple((round(x - a, 4), round(y - b, 4)) for a, b in
                                                      ((0.12, 0.12), (0.36, 0.16), (0.16, 0.36))), True))
    silk.fab_rect(real, pin1=True)
    n, size = len(pads), f"{body_x.nom:g}x{body_y.nom:g}mm"
    descr = f"PGA, {n} pins, {size} body, {columns}x{rows} grid, {pitch:g} mm pitch"
    solids = partial(model.pin_grid, [q[1:] for q in spots], (cx, cy), (body_x.nom, body_y.nom), lead.nom, height or 3.5)
    return _done(p, name, f"PGA-{n}_{size}_Layout{columns}x{rows}_P{pitch:g}mm", descr, "PGA THT", pads, silk, big,
                 (body_x.nom, body_y.nom), density, rules, solids)


def mounting_hole(hole: float, *, pad: float = 0, vias: int = 0, via_drill: float = 0.5, head: float = 0, style: str = "",
                  rules: Rules = Rules(), name: str | None = None) -> Footprint:
    """Hole for a screw.

    pad    copper on both sides, pad 1, with a plated hole; 0 makes a bare hole
    vias   plated holes in a ring around the screw hole, which keep the copper connected when a screw wears it
    head   diameter of the screw head or washer; other parts stay away from it
    style  size for the name, such as M3
    """
    if hole <= 0 or min(pad, vias, head) < 0:
        raise ValueError("the hole must be larger than 0")
    if pad and pad < hole + 2 * GOOD_RING - 1e-9:
        raise ValueError(f"the pad must be at least {2 * GOOD_RING:g} mm larger than the hole")
    if vias and not pad:
        raise ValueError("vias need a pad")
    p = Pattern(Goals(0, 0, 0, 0.25 if rules.courtyard is None else rules.courtyard), hole=hole, ball=pad or hole,
                source="the typed sizes")
    rounded = dict(corner=0.5, corner_max=math.inf)
    pads = [Pad("1" if pad else "", 0, 0, pad or hole, pad or hole, HOLE, drill=hole, plated=bool(pad), **rounded)]
    if vias:
        size, r = round(via_drill + 2 * VIA_RING, 6), round((hole + pad) / 4, 6)
        if via_drill <= 0 or vias < 3:
            raise ValueError("a ring needs at least 3 vias with a drill above 0")
        if size > (pad - hole) / 2 - 0.1 + 1e-9:
            raise ValueError("the vias do not fit between the hole and the edge of the pad")
        if 2 * r * math.sin(math.pi / vias) < via_drill + MIN_HOLE_WEB:
            raise ValueError("the vias are too close together; use fewer")
        pads += [Pad("1", *(round(r * f(2 * math.pi * k / vias), 6) for f in (math.cos, math.sin)), size, size, ("*.Cu",),
                     drill=via_drill, **rounded) for k in range(vias)]
    wide = max(pad, head, hole)
    silk = _Silk([], rules)
    silk.fab_arc(0, 0, wide / 2)
    auto = f"MountingHole_{hole:g}mm" + (f"_{style}" if style else "") + (f"_Pad{pad:g}mm" if pad else "")
    auto += "_Via" if vias else ""
    descr = f"Mounting hole, {hole:g} mm" + (f" for {style}" if style else "")
    descr += f", plated, {pad:g} mm pad" if pad else ", not plated"
    return _done(p, name, auto, descr, "mounting hole", pads, silk, _around(0, 0, wide, wide), (wide, wide), Density.NOMINAL,
                 rules, None, mount="", circle=(0, 0, wide / 2))
