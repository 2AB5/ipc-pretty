"""Package families: datasheet dimensions in, lands and courtyard out."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .dims import Dim
from .goals import BALL_LANDS, BGA_COURTYARD, FINE_PITCH, SMALL_CHIP_LENGTH, Density, Goals, goals_for
from .solver import Land, Process, gap_from_lead_length, snap, solve


@dataclass(frozen=True)
class Rules:
    """Clearances and pad corners."""
    pad_gap: float = 0.15
    ep_gap: float = 0.20
    silk_gap: float = 0.20
    courtyard: float | None = None  # excess on every side; None takes it from the density level
    corner: float = 0.25
    corner_max: float = 0.25

    def __post_init__(self):
        if min(self.pad_gap, self.ep_gap, self.silk_gap, self.courtyard or 0, self.corner_max) < 0:
            raise ValueError("clearances cannot be negative")
        if not 0 <= self.corner <= 0.5:
            raise ValueError("the pad corner radius must be 0 to 50 % of the pad width")


@dataclass(frozen=True)
class MakerPads:
    """Pads from the datasheet's recommended layout."""
    gap: float = 0     # between the inner edges of the left and right pads
    length: float = 0
    width: float = 0   # the diameter on a BGA
    gap_y: float | None = None  # the same for the top and bottom rows, when it differs
    tab_length: float = 0
    tab_width: float = 0
    hole: float = 0    # through-hole parts: the hole, with the pad in `width`

    def land(self, axis: str) -> Land:
        gap = self.gap_y if axis == "y" and self.gap_y is not None else self.gap
        if min(gap, self.length, self.width) <= 0:
            raise ValueError("the recommended pads need a gap, a length and a width above 0")
        return Land(round(gap + 2 * self.length, 6), gap, self.width)


@dataclass
class Pattern:
    """`x` is the land for the left/right columns, `y` for the top/bottom rows.

    Parts with a tab have their leads on the left of `x` and the tab on the right of `tab`.
    """
    goals: Goals
    x: Land | None = None
    y: Land | None = None
    exact_x: Land | None = None
    exact_y: Land | None = None
    courtyard: tuple[float, float] = (0.0, 0.0)
    warnings: list[str] = field(default_factory=list)
    maker: bool = False
    tab: Land | None = None
    ball: float | None = None
    corners: bool = False  # every pad lies in both a row of `x` and a row of `y`
    hole: float | None = None
    source: str = "IPC-7351B"  # the rules behind the pads


def chip(length: Dim, width: Dim, *, terminal: Dim | None = None, gap: Dim | None = None,
         density: Density = Density.NOMINAL, process: Process = Process(),
         goals: Goals | None = None, rules: Rules = Rules(), maker: MakerPads | None = None) -> Pattern:
    """Two-terminal chip. Give either the terminal length or the gap between terminals."""
    if (terminal is None) == (gap is None):
        raise ValueError("give exactly one of terminal or gap")
    if goals is None:
        small = length.nom < SMALL_CHIP_LENGTH - 1e-9
        goals = goals_for("chip_small" if small else "chip", density)
    gap = gap or gap_from_lead_length(length, terminal)
    exact = solve(length, gap, width, goals, process)
    p = Pattern(goals, x=maker.land("x") if maker else exact.rounded(goals.grid), exact_x=exact,
                maker=bool(maker))
    p.courtyard = _courtyard(p, rules, length, width, 0, 1, 1)
    return p


def two_lead(span: Dim, body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, *, leads: str = "molded",
             density: Density = Density.NOMINAL, process: Process = Process(), goals: Goals | None = None,
             rules: Rules = Rules(), maker: MakerPads | None = None) -> Pattern:
    """Part with one lead at each end. `leads` is "molded" when they bend in under the body, as on SMA
    diodes, "gullwing" when they reach outward, as on SOD-123, "flat" for SOD-123F, and "can" or "can_tall"
    for electrolytic capacitors."""
    goals = goals or goals_for(leads, density)
    exact = solve(span, gap_from_lead_length(span, lead_len), lead_width, goals, process)
    p = Pattern(goals, x=maker.land("x") if maker else exact.rounded(goals.grid), exact_x=exact,
                maker=bool(maker))
    p.courtyard = _courtyard(p, rules, body_x, body_y, 0, 1, 1)
    return p


def gullwing(body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, pitch: float,
             pins_x: int, pins_y: int, *, span_x: Dim | None = None, span_y: Dim | None = None,
             ep: tuple[float, float] | None = None, density: Density = Density.NOMINAL,
             process: Process = Process(), goals: Goals | None = None, rules: Rules = Rules(),
             maker: MakerPads | None = None) -> Pattern:
    """SOIC, SSOP, TSSOP (one of pins_x/pins_y is 0) and QFP. Pins are per side."""
    goals = goals or goals_for("gullwing_fine" if pitch <= FINE_PITCH else "gullwing", density)
    return _perimeter(span_x, span_y, body_x, body_y, lead_len, lead_len, lead_width, pitch,
                      pins_x, pins_y, ep, goals, process, rules, maker)


def nolead(body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, pitch: float,
           pins_x: int, pins_y: int, *, lead_len_y: Dim | None = None, pitch_x: float | None = None,
           setback: Dim | None = None, ep: tuple[float, float] | None = None,
           density: Density = Density.NOMINAL, process: Process = Process(),
           goals: Goals | None = None, rules: Rules = Rules(), maker: MakerPads | None = None) -> Pattern:
    """QFN, DFN and SON. `setback` is the distance from the body edge to the terminal, for
    pull-back parts; leave it out when the terminals reach the edge. `pitch_x` is the pitch of the
    top and bottom rows when it differs.
    """
    if setback is not None and setback.min < 0:
        raise ValueError("the set-back cannot be negative")
    if setback is not None and setback.max == 0:
        setback = None
    goals = goals or goals_for("nolead_setback" if setback else "nolead", density)
    span_x, span_y = ((gap_from_lead_length(b, setback) if setback else b) for b in (body_x, body_y))
    return _perimeter(span_x, span_y, body_x, body_y, lead_len, lead_len_y or lead_len,
                      lead_width, pitch, pins_x, pins_y, ep, goals, process, rules, maker, pitch_x)


def tabbed(span: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, tab_len: Dim, tab_width: Dim, pitch: float,
           pins: int, *, density: Density = Density.NOMINAL, process: Process = Process(),
           goals: Goals | None = None, rules: Rules = Rules(), maker: MakerPads | None = None) -> Pattern:
    """SOT-223, DPAK, D2PAK: a row of leads on one side and a wide tab on the other.

    `span` runs from the lead tips to the end of the tab. Both pads use the gullwing goals.
    """
    if pitch <= 0 or pins < 1:
        raise ValueError("need a positive pitch and at least one lead")
    goals = goals or goals_for("gullwing_fine" if pitch <= FINE_PITCH else "gullwing", density)
    exact = solve(span, gap_from_lead_length(span, lead_len), lead_width, goals, process)
    p = Pattern(goals, exact_x=exact, maker=bool(maker))
    if maker:
        if min(maker.gap, maker.length, maker.width, maker.tab_length, maker.tab_width) <= 0:
            raise ValueError("the recommended pads need a gap, and a length and width for the leads and the tab")
        z = round(maker.length + maker.gap + maker.tab_length, 6)
        p.x = Land(z, round(z - 2 * maker.length, 6), maker.width)
        p.tab = Land(z, round(z - 2 * maker.tab_length, 6), maker.tab_width)
    else:
        p.x = exact.rounded(goals.grid)
        p.tab = solve(span, gap_from_lead_length(span, tab_len), tab_width, goals, process).rounded(goals.grid)
    if pins > 1 and pitch - p.x.X < rules.pad_gap - 1e-9:
        p.warnings.append(f"only {pitch - p.x.X:.3f} mm between pads")
    excess = goals.courtyard if rules.courtyard is None else rules.courtyard
    height = max(body_y.max, p.tab.X, (pins - 1) * pitch + p.x.X)
    p.courtyard = (snap(p.x.Z + 2 * excess, 0.02), snap(height + 2 * excess, 0.02))
    return p


def corner_pads(body_x: Dim, body_y: Dim, term_x: Dim, term_y: Dim, *, pins: int = 4, setback: Dim | None = None,
                density: Density = Density.NOMINAL, process: Process = Process(), goals: Goals | None = None,
                rules: Rules = Rules(), maker: MakerPads | None = None) -> Pattern:
    """Crystal or oscillator with terminals under its four corners, or under its two ends."""
    if setback is not None and setback.min < 0:
        raise ValueError("the set-back cannot be negative")
    goals = goals or goals_for("corner", density)
    exact = []
    for body, term in ((body_x, term_x), (body_y, term_y))[:pins // 2]:
        span = gap_from_lead_length(body, setback) if setback and setback.max else body
        if 2 * term.max >= span.max:
            raise ValueError("the terminals are too large for this body")
        exact.append(solve(span, gap_from_lead_length(span, term), term, goals, process))
    p = Pattern(goals, maker=bool(maker), corners=pins == 4)
    if pins == 2:
        width = solve(term_y, Dim.exact(0), term_y, goals, process).Z
        p.exact_x = Land(exact[0].Z, exact[0].G, width)
        p.x = p.exact_x.rounded(goals.grid)
    else:
        p.exact_x, p.exact_y = (Land(a.Z, a.G, b.length) for a, b in (exact, exact[::-1]))
        x, y = (e.rounded(goals.grid) for e in exact)
        p.x, p.y = Land(x.Z, x.G, y.length), Land(y.Z, y.G, x.length)
    if maker:
        p.x = maker.land("x")
        gap = maker.gap if maker.gap_y is None else maker.gap_y
        p.y = p.y and Land(round(gap + 2 * maker.width, 6), gap, maker.length)
    for land, label in ((p.x, "left and right"), (p.y, "top and bottom")):
        if land and land.G <= 0:
            raise ValueError("the pads would overlap; check the terminal size")
        if land and land.G < rules.pad_gap - 1e-9:
            p.warnings.append(f"only {land.G:.3f} mm between the {label} pads")
    excess = goals.courtyard if rules.courtyard is None else rules.courtyard
    size = p.x.Z, p.y.Z if p.y else p.x.X
    p.courtyard = tuple(snap(max(b.max, v) + 2 * excess, 0.02) for b, v in zip((body_x, body_y), size))
    return p


def ball_land(ball: float) -> float:
    """Land diameter for a collapsing ball: 25 % smaller for large balls, 15 % for the smallest."""
    for size, land in BALL_LANDS:
        if abs(ball - size) < 1e-6:
            return land
    if ball < 0.25:
        return snap(ball * 0.85, 0.01)
    return snap(ball * (0.75 if ball >= 0.55 else 0.80), 0.05)


def ball_grid(body_x: Dim, body_y: Dim, ball: Dim, nearest: float, *, density: Density = Density.NOMINAL,
              rules: Rules = Rules(), maker: MakerPads | None = None) -> Pattern:
    """BGA. `nearest` is the distance between two neighbouring balls, centre to centre. The density
    level only changes the courtyard."""
    if maker and maker.width <= 0:
        raise ValueError("the recommended pad needs a diameter above 0")
    land = maker.width if maker else ball_land(ball.nom)
    excess = BGA_COURTYARD[Density(density)] if rules.courtyard is None else rules.courtyard
    p = Pattern(Goals(0, 0, 0, excess), maker=bool(maker), ball=land)
    if land >= nearest - 1e-9:
        raise ValueError("the pads would touch; check the ball diameter and the pitch")
    if nearest - land < rules.pad_gap - 1e-9:
        p.warnings.append(f"only {nearest - land:.3f} mm between pads")
    p.courtyard = tuple(snap(b.max + 2 * excess, 0.02) for b in (body_x, body_y))
    return p


def _perimeter(span_x, span_y, body_x, body_y, len_x, len_y, width, pitch,
               pins_x, pins_y, ep, goals, process, rules, maker, pitch_x=None) -> Pattern:
    pitch_x = pitch if pitch_x is None else pitch_x
    if min(pitch, pitch_x) <= 0 or min(pins_x, pins_y) < 0 or pins_x + pins_y == 0:
        raise ValueError("need a positive pitch and at least one side with pins")
    p = Pattern(goals, maker=bool(maker))
    for axis, pins, step, span, lead, slug in (("x", pins_y, pitch, span_x, len_x, ep and ep[0]),
                                               ("y", pins_x, pitch_x, span_y, len_y, ep and ep[1])):
        if not pins:
            continue
        if span is None:
            raise ValueError(f"span_{axis} is required when that direction has pins")
        exact = solve(span, gap_from_lead_length(span, lead), width, goals, process)
        land = maker.land(axis) if maker else exact.rounded(goals.grid)
        if slug and maker:
            if land.G < slug + 2 * rules.ep_gap - 1e-9:
                p.warnings.append(f"{axis}: only {(land.G - slug) / 2:.3f} mm to the exposed pad")
        elif slug and land.G < slug + 2 * rules.ep_gap - 1e-9:
            # Move the inner edge out; the toe, which is what gets inspected, stays put.
            land = Land(land.Z, round(slug + 2 * rules.ep_gap, 6), land.X)
            p.warnings.append(f"{axis}: heel trimmed to keep {rules.ep_gap} mm to exposed pad")
            if land.Z <= land.G:
                raise ValueError("the exposed pad leaves no room for the perimeter pads")
        if pins > 1 and step - land.X < rules.pad_gap - 1e-9:
            p.warnings.append(f"{axis}: only {step - land.X:.3f} mm between pads")
        setattr(p, axis, land)
        setattr(p, "exact_" + axis, exact)
    if p.x and p.y:
        dx = p.x.G / 2 - ((pins_x - 1) * pitch_x + p.y.X) / 2
        dy = p.y.G / 2 - ((pins_y - 1) * pitch + p.x.X) / 2
        gap = math.hypot(max(dx, 0), max(dy, 0))
        if gap < rules.pad_gap - 1e-9:
            p.warnings.append(f"corner: only {gap:.3f} mm between adjacent sides")
    p.courtyard = _courtyard(p, rules, body_x, body_y, pins_x, pins_y, pitch, pitch_x)
    return p


def _courtyard(p: Pattern, rules: Rules, body_x: Dim, body_y: Dim, pins_x, pins_y, pitch, pitch_x=None):
    w, h = [body_x.max], [body_y.max]
    if p.x:
        w.append(p.x.Z)
        h.append((pins_y - 1) * pitch + p.x.X)
    if p.y:
        h.append(p.y.Z)
        w.append((pins_x - 1) * (pitch_x or pitch) + p.y.X)
    excess = p.goals.courtyard if rules.courtyard is None else rules.courtyard
    return tuple(snap(max(v) + 2 * excess, 0.02) for v in (w, h))
