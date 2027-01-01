"""Beta: footprints for RF boards. IPC-7351 has no rules for these, so the sizes come from the maker's layout."""
from __future__ import annotations

import math
from functools import partial

from . import hole_models as model
from .dims import Dim
from .families import Pattern, Rules
from .footprint import COPPER, MIN_HOLE_WEB, SILK_WIDTH, VIA_RING, Footprint, Pad, Poly, _shaped
from .goals import HOLES, Density, Goals
from .through_hole import HOLE, OFF, _around, _done, _grown, _holes, _Silk, _union, diagonal

LIGHT = 299.792458  # mm in a nanosecond
BETA = "beta: IPC-7351 has no rules for this part, so check it against the maker's layout before you order boards"


def _pattern(rules: Rules, **fields) -> Pattern:
    return Pattern(Goals(0, 0, 0, 0.25 if rules.courtyard is None else rules.courtyard), source="the typed layout", **fields)


def _via(x, y, drill, number) -> Pad:
    size = round(drill + 2 * VIA_RING, 6)
    return Pad(number, round(x, 6), round(y, 6), size, size, ("*.Cu",), drill=drill, corner=0.5, corner_max=size)


def edge_connector(signal: float, inner: float, outer: float, length: float, *, edge: float = 0, vias: int = 3,
                   via_drill: float = 0.3, via_pitch: float = 1.0, body_width: float = 9.5, body_out: float = 9.5,
                   board: float = 1.6, style: str = "SMA", rules: Rules = Rules(), name: str | None = None) -> Footprint:
    """Coaxial connector on the edge of the board, such as SMA. The origin is on the board edge and the board on the left.

    signal       width of the middle pad, pad 1, on the front
    inner, outer across the two ground pads, pad 2, from their inner and over their outer edges; front and back
    length       of the pads, from the board edge inwards; `edge` keeps them away from the edge
    vias         plated holes behind each ground pad, in a row next to the track
    body_width, body_out, board   the connector outside the board and the board thickness, for the outline and 3D model
    """
    if min(signal, inner, length, body_width, body_out, board) <= 0 or min(edge, vias) < 0:
        raise ValueError("the pad sizes must be larger than 0")
    if not signal < inner < outer:
        raise ValueError("the ground pads must lie outside the signal pad; check the three widths")
    p = _pattern(rules)
    gap, wide = (inner - signal) / 2, (outer - inner) / 2
    if edge >= length:
        raise ValueError("the pads must be longer than their distance to the edge")
    x, w, y = -(edge + length) / 2, length - edge, (inner + outer) / 4
    pads = [Pad("1", x, 0, w, signal)]
    for s in (-1, 1):
        pads += [Pad("2", x, s * y, w, wide, layers) for layers in (COPPER, ("B.Cu", "B.Mask", "B.Paste"))]
    if gap < rules.pad_gap - 1e-9:
        p.warnings.append(f"only {gap:.3f} mm between the signal and the ground pads")
    if vias:
        size = via_drill + 2 * VIA_RING
        if via_drill <= 0 or size > wide + 1e-9:
            raise ValueError(f"vias of {size:g} mm do not fit on ground pads of {wide:g} mm")
        if vias > 1 and via_pitch < via_drill + MIN_HOLE_WEB - 1e-9:
            raise ValueError("the vias are too close together")
        deep = (vias - 1) * via_pitch + size + 0.2
        for s in (-1, 1):
            # Copper under the solder mask, which overlaps the pad a little to join it.
            pads += [Pad("2", round(-length - deep / 2 + 0.05, 6), s * y, round(deep + 0.1, 6), wide, (layer,), rounded=False)
                     for layer in ("F.Cu", "B.Cu")]
            pads += [_via(-length - 0.1 - size / 2 - i * via_pitch, s * (inner + size) / 2, via_drill, "2") for i in range(vias)]
    pads = _shaped(pads, rules)
    silk = _Silk(pads, rules)
    half = max(outer, body_width) / 2 + 0.5
    silk.out.append(Poly("Dwgs.User", 0.1, ((0, round(-half, 4)), (0, round(half, 4)))))
    silk.fab_rect((0, -body_width / 2, body_out, body_width / 2))
    silk.fab((-length, -signal / 2), (0, -signal / 2), (0, signal / 2), (-length, signal / 2))
    low, end = min(q.box[0] for q in pads), -max(edge, 0.3) - SILK_WIDTH / 2
    for s in (-1, 1):
        silk.line((low, s * (outer / 2 + silk.keep)), (end, s * (outer / 2 + silk.keep)))
    silk.arrow(pads[0], low)
    p.warnings.append(BETA)
    auto = f"{style or 'RF'}_EdgeMount_S{signal:g}mm_G{inner:g}x{outer:g}mm_L{length:g}mm"
    descr = (f"{style or 'RF'} edge connector, {signal:g} mm signal pad, ground pads from {inner:g} to {outer:g} mm, "
             f"{length:g} mm long, beta")
    solids = partial(model.edge_connector, signal, inner, outer, length, body_width, body_out, board)
    return _done(p, name, auto, descr, f"{style} coaxial edge RF", pads, silk, (-length, -half + 0.5, body_out, half - 0.5),
                 (length + body_out, body_width), Density.NOMINAL, rules, solids, mount="smd")


def board_connector(pin: Dim, leg: Dim, spacing: float, *, angled: bool = False, body: float = 7.0, out: float = 16.5,
                    pin_hole: float = 0, leg_hole: float = 0, height: float | None = None, style: str = "SMA",
                    density: Density = Density.NOMINAL, rules: Rules = Rules(), name: str | None = None) -> Footprint:
    """Coaxial connector with a middle pin and four legs in holes, such as SMA. The origin is the pin.

    pin        diameter of the middle pin, pad 1
    leg        width of the square legs, pad 2
    spacing    between two neighbouring legs, which stand in a square
    angled     points to the right; otherwise straight up
    body       width of the square body
    out        from the pin to the end of an angled connector
    pin_hole, leg_hole   the maker's holes; 0 works them out from the pin and the legs
    """
    if min(pin.min, leg.min, spacing, body) <= 0 or min(pin_hole, leg_hole) < 0:
        raise ValueError("the pin, the legs, their spacing and the body must be larger than 0")
    if angled and out <= body / 2:
        raise ValueError("the connector must reach further out than its body")
    p = _holes(pin.max, density, rules, None)
    ring, sizes = HOLES[density][1], []
    for what, lead, typed in (("pin", pin.max, pin_hole), ("leg", diagonal(leg, leg), leg_hole)):
        hole = typed or _holes(lead, density, rules, None).hole
        if hole < lead - 1e-9:
            p.warnings.append(f"the {what} hole is smaller than the largest {what}, {lead:.2f} mm")
        sizes.append((hole, round(hole + ring, 6)))
    p.maker = bool(pin_hole and leg_hole)
    half = spacing / 2
    places = [("1", 0, 0, *sizes[0])] + [("2", x, y, *sizes[1]) for x in (-half, half) for y in (-half, half)]
    pads = [Pad(n, x, y, size, size, HOLE, drill=hole, corner=0.5, corner_max=size) for n, x, y, hole, size in places]
    gap = min(math.hypot(half, half) - (sizes[0][1] + sizes[1][1]) / 2, spacing - sizes[1][1])
    if gap <= 1e-9:
        raise ValueError("the pads would touch; check the spacing, the pin and the legs")
    if gap < rules.pad_gap - 1e-9:
        p.warnings.append(f"only {gap:.3f} mm between pads")
    silk = _Silk(pads, rules)
    box = _around(0, 0, body, body)
    silk.rect(_grown(box, OFF))
    silk.fab_rect(box)
    whole, barrel = box, min(6.35, 0.9 * body)
    if angled:
        silk.fab_rect((body / 2, -barrel / 2, out, barrel / 2))
        whole = box[0], box[1], out, box[3]
    p.warnings.append(BETA)
    way = "Horizontal" if angled else "Vertical"
    auto = f"{style or 'RF'}_THT_P{spacing:g}mm_{way}"
    descr = (f"{style or 'RF'} connector, {'angled' if angled else 'straight'}, pin and four legs in holes, "
             f"{spacing:g} mm between the legs, beta")
    solids = partial(model.board_connector, pin.nom, leg.nom, spacing, body, barrel, out if angled else 0,
                     height or (body if angled else 9.5))
    return _done(p, name, auto, descr, f"{style} coaxial THT RF", pads, silk, whole, (whole[2] - whole[0], body), density, rules,
                 solids)


def shield(x: float, y: float, pad: float, *, wall: float = 0.2, segment: float = 4.0, gap: float = 1.0,
           height: float | None = None, style: str = "", rules: Rules = Rules(), name: str | None = None) -> Footprint:
    """Frame of a shield can with the outside size x by y. All pads have number 1.

    pad       width of the pads, which are centred on the wall
    segment   longest pad; longer sides are split, with `gap` between the pads for tracks; 0 gives an unbroken frame
    """
    if min(x, y, pad, wall) <= 0 or min(segment, gap) < 0:
        raise ValueError("the can, the pads and the wall must be larger than 0")
    if min(x, y) < 2 * pad + wall:
        raise ValueError("the can is too small for these pads")
    if segment and segment < pad:
        raise ValueError("the pads must be at least as long as they are wide")
    p = _pattern(rules)
    u, v = x / 2 - wall / 2, y / 2 - wall / 2
    pads = []

    def row(length, place):
        """Pads along one side; the outer ones reach to both ends."""
        n = max(1, math.ceil((length + gap) / (segment + gap) - 1e-9)) if segment else 1
        size = (length - (n - 1) * gap) / n
        for i in range(n):
            pads.append(Pad("1", *(round(q, 6) for q in place(-length / 2 + size / 2 + i * (size + gap), size))))

    for s in (-1, 1):
        row(2 * u + pad, lambda at, size, s=s: (at, s * v, size, pad))
    space = gap if segment else 0
    for s in (-1, 1):
        row(2 * v - pad - 2 * space, lambda at, size, s=s: (s * u, at, pad, size))
    if segment and gap < rules.pad_gap - 1e-9:
        p.warnings.append(f"only {gap:.3f} mm between pads")
    pads = [q if segment else Pad(q.number, q.x, q.y, q.w, q.h, rounded=False) for q in pads]
    pads = _shaped(pads, rules)
    silk = _Silk(pads, rules)
    box = _around(0, 0, x, y)
    silk.rect(_grown(_union(box, *(q.box for q in pads)), silk.keep))
    silk.fab_rect(box)
    p.warnings.append(BETA)
    auto = f"Shield_{style + '_' if style else ''}{x:g}x{y:g}mm" + ("" if segment else "_Closed")
    descr = f"Shield can frame, {x:g}x{y:g} mm outside, {pad:g} mm wide pads, beta"
    return _done(p, name, auto, descr, "shield can EMI RF", pads, silk, box, (x, y), Density.NOMINAL, rules,
                 partial(model.shield, (x, y), wall, height or 3.0), mount="smd")


def via_fence(x: float, y: float, frequency: float, *, shape: str = "rect", dielectric: float = 4.3, pitch: float = 0,
              via_drill: float = 0.3, rows: int = 1, left: float = 0, right: float = 0, rules: Rules = Rules(),
              name: str | None = None) -> Footprint:
    """Ground vias around an area, with the free size x by y, or the diameter x when `shape` is "round".

    frequency     highest frequency in GHz; the vias are at most a twentieth of the wavelength in the board apart
    dielectric    relative permittivity of the board
    pitch         asks for an even smaller distance; 0 for none
    rows          1, or 2 with the second row in between the first
    left, right   free width of an opening in the middle of these sides, for a track
    """
    if min(x, y, frequency, via_drill) <= 0 or dielectric < 1 or min(pitch, left, right) < 0:
        raise ValueError("the area, the frequency and the via drill must be larger than 0, and the permittivity at least 1")
    if shape not in ("rect", "round") or rows not in (1, 2):
        raise ValueError("the shape must be rect or round, with 1 or 2 rows")
    size = via_drill + 2 * VIA_RING
    limit = LIGHT / (frequency * math.sqrt(dielectric)) / 20
    step = min(limit, pitch or limit)
    least = via_drill + MIN_HOLE_WEB
    if step < least:
        raise ValueError(f"at {frequency:g} GHz the vias must be {step:.2f} mm apart, but {via_drill:g} mm holes need {least:g} mm; "
                         "use smaller vias")
    spots, used = [], 0.0

    def spread(a, b, distance, shifted):
        """Places from a to b, both included; the second row goes in between them."""
        n = max(1, math.ceil((b - a) / distance - 1e-9))
        return [a + (b - a) * (i + shifted / 2) / n for i in range(n + (not shifted))], (b - a) / n

    for k in range(rows):
        w, h = (q + size + 2 * k * max(size + 0.1, 0.8 * step) for q in (x, x if shape == "round" else y))
        for side, width in ((-1, left), (1, right)):
            clear = (width + size) / 2 if width else 0  # the first via sits right at the edge of the opening
            if clear > h / 2:
                raise ValueError("the opening is wider than the side")
            if shape == "round":
                start = math.asin(clear / (w / 2))
                angles, turn = spread(start, math.pi / 2, 2 * math.asin(min(1, step / w)), k)
                used = max(used, w * math.sin(turn / 2))
                spots += [(side * w / 2 * math.cos(a), s * w / 2 * math.sin(a)) for a in angles for s in (-1, 1)]
            else:
                places, gap = spread(clear, h / 2, step, k)
                used = max(used, gap)
                spots += [(side * w / 2, s * a) for a in places for s in (-1, 1)]
        if shape == "rect":
            places, gap = spread(-w / 2, w / 2, step, k)
            used = max(used, gap)
            spots += [(a, s * h / 2) for a in places for s in (-1, 1)]
    spots = list(dict.fromkeys((round(a, 4) + 0.0, round(b, 4) + 0.0) for a, b in spots))
    p = _pattern(rules, hole=via_drill, ball=size)
    pads = [_via(a, b, via_drill, "1") for a, b in spots]
    silk = _Silk(pads, rules)
    reach = [max(abs(s[i]) for s in spots) + size / 2 for i in (0, 1)]
    silk.fab_arc(0, 0, x / 2) if shape == "round" else silk.fab_rect(_around(0, 0, x, y))
    p.warnings += [f"vias up to {used:.2f} mm apart; a twentieth of the wavelength at {frequency:g} GHz is {limit:.2f} mm",
                   "beta: IPC-7351 has no rules for this, so check it before you order boards"]
    area = f"D{x:g}mm" if shape == "round" else f"{x:g}x{y:g}mm"
    descr = f"Ground vias around {area}, up to {used:.2f} mm apart, for {frequency:g} GHz with permittivity {dielectric:g}, beta"
    return _done(p, name, f"ViaFence_{area}_{frequency:g}GHz", descr, "via fence stitching ground RF", pads, silk,
                 _around(0, 0, 2 * reach[0], 2 * reach[1]), (x, x if shape == "round" else y), Density.NOMINAL, rules, None, mount="")
