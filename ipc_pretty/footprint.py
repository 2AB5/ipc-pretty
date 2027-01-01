"""Turns a solved land pattern into a complete footprint: copper, paste, silk, fab, courtyard.

Coordinates follow KiCad: millimetres, origin at the package centre, y pointing down.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from functools import partial

from . import model
from .dims import Dim
from .families import MakerPads, Pattern, Rules, ball_grid, chip, corner_pads, gullwing, nolead, tabbed, two_lead
from .goals import TALL_CAN, Density, Goals, goals_for
from .solver import Process, snap

SILK_WIDTH, FAB_WIDTH, COURTYARD_WIDTH = 0.12, 0.10, 0.05
SILK_TO_BODY = 0.05      # largest body edge to silk edge, so the outline stays visible
MIN_SILK_LINE = 0.25
PASTE_COVERAGE = 0.65
MAX_PASTE_WINDOW = 1.30  # exposed pad length served by one paste window
MIN_PASTE_WEB = 0.15
VIA_DRILL, VIA_RING = 0.30, 0.15  # hole diameter (KiCad's default minimum), and copper around it
MIN_HOLE_WEB = 0.25      # warn when two holes are closer, edge to edge; KiCad's default limit

COPPER, PASTE_ONLY, ALL_COPPER = ("F.Cu", "F.Mask", "F.Paste"), ("F.Paste",), ("*.Cu",)
HOLE = ("*.Cu", "*.Mask")  # the pad of a through-hole lead


@dataclass(frozen=True)
class Pad:
    number: str
    x: float
    y: float
    w: float
    h: float
    layers: tuple[str, ...] = COPPER
    rounded: bool = True
    drill: float = 0.0
    corner: float = Rules.corner
    corner_max: float = Rules.corner_max
    plated: bool = True

    @property
    def corner_ratio(self) -> float:
        return min(self.corner, self.corner_max / min(self.w, self.h)) if self.rounded else 0.0

    @property
    def box(self) -> tuple[float, float, float, float]:
        return (self.x - self.w / 2, self.y - self.h / 2, self.x + self.w / 2, self.y + self.h / 2)


@dataclass(frozen=True)
class Vias:
    """A grid of plated holes in the exposed pad, joined to the same copper area on the back."""
    x: int
    y: int
    drill: float = VIA_DRILL
    pitch: float | None = None


@dataclass(frozen=True)
class Poly:
    """A closed outline, or an open line when it has two points."""
    layer: str
    width: float
    points: tuple[tuple[float, float], ...]
    filled: bool = False


@dataclass(frozen=True)
class Arc:
    """A circle, or the part of it from `start` to `end`. Degrees, from the right and then down."""
    layer: str
    width: float
    x: float
    y: float
    r: float
    start: float = 0.0
    end: float = 360.0
    filled: bool = False

    def at(self, angle: float) -> tuple[float, float]:
        a = math.radians(angle)
        return round(self.x + self.r * math.cos(a), 6), round(self.y + self.r * math.sin(a), 6)

    @property
    def full(self) -> bool:
        return self.end - self.start >= 360

    @property
    def points(self) -> tuple[tuple[float, float], ...]:
        """The outermost points."""
        turns = range(math.ceil(self.start / 90), math.floor(self.end / 90) + 1)
        return (self.at(self.start), *(self.at(90 * k) for k in turns), self.at(self.end))


@dataclass(frozen=True)
class Text:
    text: str
    x: float
    y: float
    layer: str
    size: float
    thickness: float


@dataclass
class Footprint:
    name: str
    description: str
    tags: str
    pads: list[Pad]
    graphics: list[Poly | Arc]
    body: tuple[float, float]
    courtyard: tuple[float, float]
    pattern: Pattern
    warnings: list[str] = field(default_factory=list)
    solids: partial | None = field(default=None, compare=False)  # makes the 3D model
    center: tuple[float, float] = (0.0, 0.0)  # of the courtyard; through-hole parts have pin 1 at the origin
    mount: str = "smd"  # or "through_hole", or "" for a mounting hole

    def texts(self) -> tuple[Text, Text, Text]:
        # On very small parts the pin 1 arrow reaches past the courtyard; keep the text off it.
        cx, cy = self.center
        silk = max((abs(y - cy) + g.width / 2 for g in self.graphics for _, y in g.points), default=0)
        y = max(self.courtyard[1] / 2, silk) + 0.75
        size = max(0.25, min(1.0, round(self.body[0] / 4, 2)))
        return (Text("REF**", cx, round(cy - y, 4), "F.SilkS", 1, 0.15), Text(self.name, cx, round(cy + y, 4), "F.Fab", 1, 0.15),
                Text("${REFERENCE}", cx, cy, "F.Fab", size, round(size * 0.15, 3)))


def qfn(body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, pitch: float,
        pins_x: int, pins_y: int, *, lead_len_y: Dim | None = None, setback: Dim | None = None,
        pitch_x: float | None = None, pin1_top: bool = False, omit: tuple[int, ...] = (),
        keep_numbers: bool = False, ep: tuple[float, float] | None = None,
        ep_mask: tuple[float, float] | None = None, vias: Vias | None = None, height: float | None = None,
        density: Density = Density.NOMINAL, process: Process = Process(), goals: Goals | None = None,
        paste_windows: tuple[int, int] | None = None, paste_coverage: float = PASTE_COVERAGE,
        rules: Rules = Rules(), maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """QFN, or DFN when pins_x is 0. pins_x is per top/bottom row, pins_y per left/right column.

    Pin 1 is top left and numbering runs counter-clockwise; the exposed pad comes last.
    setback       body edge to terminal, for pull-back parts
    pitch_x       pitch of the top and bottom rows when it differs from the columns
    pin1_top      pin 1 is the left pin of the top row, not the top pin of the left column
    omit          positions with no pin, counted in the full numbering; the pins after them move
                  up unless keep_numbers is set
    ep, ep_mask   exposed pad copper, and the solder mask opening when that is smaller
    vias          thermal vias in the exposed pad
    maker         pads from the datasheet, used as they are instead of the calculated ones
    """
    density = Density(density)
    pitch_x = pitch if pitch_x is None else pitch_x
    _check_perimeter(body_x, body_y, lead_width, pitch, pitch_x, pins_x, pins_y, ep, ep_mask)
    p = nolead(body_x, body_y, lead_len, lead_width, pitch, pins_x, pins_y, lead_len_y=lead_len_y,
               pitch_x=pitch_x, setback=setback, ep=ep, density=density, process=process, goals=goals,
               rules=rules, maker=maker)
    kind = "QFN" if pins_x and pins_y else "DFN"
    style = ("P" if setback and setback.max > 0 else "") + ("SON" if kind == "DFN" else kind)
    ipc = height and ipc_name(style, pitch, (body_x.nom, body_y.nom), height,
                              2 * (pins_x + pins_y) - len(set(omit)) + bool(ep), density)
    fp = _build(p, kind, f"{kind} NoLead", body_x, body_y, pitch, pitch_x, pins_x, pins_y,
                "top" if pin1_top else "left", omit, keep_numbers, ep, ep_mask, vias, density, ipc,
                paste_windows, paste_coverage, rules, name)
    inset = setback.nom if setback else 0
    fp.solids = partial(model.perimeter, "nolead", _leads(fp), p, fp.body, [v / 2 - inset for v in fp.body],
                        (lead_len.nom, (lead_len_y or lead_len).nom), lead_width.nom, height or 0.9, ep)
    return fp


def soic(body_x: Dim, body_y: Dim, span: Dim, lead_len: Dim, lead_width: Dim, pitch: float, pins: int,
         *, omit: tuple[int, ...] = (), keep_numbers: bool = False, ep: tuple[float, float] | None = None,
         ep_mask: tuple[float, float] | None = None, vias: Vias | None = None, height: float | None = None,
         style: str = "SOIC", leads: str = "gullwing",
         density: Density = Density.NOMINAL, process: Process = Process(), goals: Goals | None = None,
         paste_windows: tuple[int, int] | None = None, paste_coverage: float = PASTE_COVERAGE,
         rules: Rules = Rules(), maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """SOIC, SSOP, TSSOP, MSOP: gullwing leads left and right.

    `pins` counts all positions, including any in `omit` (see qfn). `span` is lead tip to lead tip.
    `style` only sets the name. `leads` is "gullwing", or "flat" for SOT-563 and SOT-23F.
    """
    if pins < 2 or pins % 2:
        raise ValueError("the pin count must be even; count empty positions too and list them in omit")
    if leads == "flat":
        goals = goals or goals_for("flat", Density(density))
    return _gullwing(style, body_x, body_y, span, None, lead_len, lead_width, pitch, 0, pins // 2, "left", omit,
                     keep_numbers, ep, ep_mask, vias, height, Density(density), process, goals, paste_windows,
                     paste_coverage, rules, maker, name, leads)


def qfp(body_x: Dim, body_y: Dim, span_x: Dim, span_y: Dim, lead_len: Dim, lead_width: Dim, pitch: float,
        pins_x: int, pins_y: int, *, omit: tuple[int, ...] = (), keep_numbers: bool = False,
        ep: tuple[float, float] | None = None, ep_mask: tuple[float, float] | None = None,
        vias: Vias | None = None, height: float | None = None, style: str = "QFP",
        density: Density = Density.NOMINAL, process: Process = Process(),
        goals: Goals | None = None, paste_windows: tuple[int, int] | None = None,
        paste_coverage: float = PASTE_COVERAGE, rules: Rules = Rules(), maker: MakerPads | None = None,
        name: str | None = None, pin1: str = "left") -> Footprint:
    """QFP, LQFP, TQFP: gullwing leads on four sides. pins_x is per top/bottom row, pins_y per side."""
    if min(pins_x, pins_y) < 1:
        raise ValueError("a QFP needs pins on all four sides; use soic for two rows")
    return _gullwing(style, body_x, body_y, span_x, span_y, lead_len, lead_width, pitch, pins_x, pins_y, pin1,
                     omit, keep_numbers, ep, ep_mask, vias, height, Density(density), process, goals, paste_windows,
                     paste_coverage, rules, maker, name)


def soj(body_x: Dim, body_y: Dim, span: Dim, lead_len: Dim, lead_width: Dim, pitch: float, pins: int, *,
        style: str = "SOJ", density: Density = Density.NOMINAL, goals: Goals | None = None, **options) -> Footprint:
    """SOJ: J-leads left and right. `span` is over the outside of the bends and `lead_len` runs from there to
    the lead tip under the body. Takes the options of soic."""
    return soic(body_x, body_y, span, lead_len, lead_width, pitch, pins, style=style, density=density,
                goals=goals or goals_for("jlead", density), **options)


def plcc(body_x: Dim, body_y: Dim, span_x: Dim, span_y: Dim, lead_len: Dim, lead_width: Dim, pitch: float,
         pins_x: int, pins_y: int, *, style: str = "PLCC", density: Density = Density.NOMINAL,
         goals: Goals | None = None, **options) -> Footprint:
    """PLCC: J-leads on four sides, with pin 1 in the middle of the top row. Dimensions as for soj, options
    as for qfp."""
    return qfp(body_x, body_y, span_x, span_y, lead_len, lead_width, pitch, pins_x, pins_y, style=style,
               density=density, goals=goals or goals_for("jlead", density), pin1="middle", **options)


def _gullwing(style, body_x, body_y, span_x, span_y, lead_len, lead_width, pitch, pins_x, pins_y, pin1, omit,
              keep_numbers, ep, ep_mask, vias, height, density, process, goals, paste_windows,
              paste_coverage, rules, maker, name, leads="gullwing") -> Footprint:
    _check_perimeter(body_x, body_y, lead_width, pitch, pitch, pins_x, pins_y, ep, ep_mask)
    for span, body in ((span_x, body_x), (span_y, body_y)):
        if span and span.nom <= body.nom:
            raise ValueError("the lead span must be larger than the body; it is measured tip to tip")
    p = gullwing(body_x, body_y, lead_len, lead_width, pitch, pins_x, pins_y, span_x=span_x, span_y=span_y,
                 ep=ep, density=density, process=process, goals=goals, rules=rules, maker=maker)
    ipc = None
    if height:
        ipc_style = style if style in ("SOJ", "PLCC") else "QFP" if span_y else "SOIC" if style == "SOIC" else "SOP"
        if leads == "flat":
            ipc_style = "SOTFL" if style.upper().startswith("SOT") else "SOPFL"
        spans = (span_x.nom, span_y.nom) if span_y else (span_x.nom,)
        ipc = ipc_name(ipc_style, pitch, spans, height, 2 * (pins_x + pins_y) - len(set(omit)) + bool(ep), density)
    tags = style if style in ("SOJ", "PLCC") else f"{style} {'QFP' if span_y else 'SO'}"
    fp = _build(p, style, tags, body_x, body_y, pitch, pitch, pins_x, pins_y, pin1, omit,
                keep_numbers, ep, ep_mask, vias, density, ipc, paste_windows, paste_coverage, rules, name)
    usual = {"SOJ": 3.5, "PLCC": 4.4}.get(style) or (0.6 if leads == "flat" else 1.6 if span_y else 1.75 if pitch > 1 else 1.1)
    fp.solids = partial(model.perimeter, "jlead" if style in ("SOJ", "PLCC") else leads, _leads(fp), p, fp.body,
                        (span_x.nom / 2, span_y.nom / 2 if span_y else 0), (lead_len.nom, lead_len.nom),
                        lead_width.nom, height or usual, ep)
    return fp


# Chip sizes with a standard code: nominal body in mm to (inch code, metric code).
CHIP_CODES = {(0.4, 0.2): ("01005", "0402"), (0.6, 0.3): ("0201", "0603"), (1.0, 0.5): ("0402", "1005"),
              (1.6, 0.8): ("0603", "1608"), (2.0, 1.25): ("0805", "2012"), (3.2, 1.6): ("1206", "3216"),
              (3.2, 2.5): ("1210", "3225"), (4.5, 3.2): ("1812", "4532"), (5.0, 2.5): ("2010", "5025"),
              (6.35, 3.2): ("2512", "6332")}


# Name prefix of two-pad parts: IPC name for a chip, tags, and what pad 1 is when the part has a polarity.
CHIP_KINDS = {"R": ("RESC", "resistor", ""), "C": ("CAPC", "capacitor", ""), "L": ("INDC", "inductor", ""),
              "D": ("DIOC", "diode", "cathode"), "LED": ("LEDC", "LED", "cathode")}
MOLDED_KINDS = {"D": ("DIOM", "diode", "cathode"), "CP": ("CAPMP", "capacitor tantalum", "positive")}


def chip_part(length: Dim, width: Dim, *, terminal: Dim | None = None, gap: Dim | None = None,
              prefix: str = "R", height: float | None = None, density: Density = Density.NOMINAL,
              process: Process = Process(), goals: Goals | None = None,
              rules: Rules = Rules(), maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """Two-terminal chip: resistor, capacitor, inductor, diode or LED. Diodes and LEDs get a polarity
    mark at pad 1, the cathode."""
    density = Density(density)
    if prefix not in CHIP_KINDS:
        raise ValueError(f"prefix must be one of {', '.join(CHIP_KINDS)}")
    ipc_style, tags, pad1 = CHIP_KINDS[prefix]
    p = chip(length, width, terminal=terminal, gap=gap, density=density, process=process, goals=goals,
             rules=rules, maker=maker)
    size = f"{length.nom:g}x{width.nom:g}mm"
    codes = next((c for (a, b), c in CHIP_CODES.items()
                  if abs(length.nom - a) <= 0.05 * a + 1e-9 and abs(width.nom - b) <= 0.05 * b + 1e-9), None)
    auto = f"{prefix}_{codes[0]}_{codes[1]}Metric" if codes else f"{prefix}_{size}"
    ipc = None
    if height:
        l, w, h = (int(snap(v * k, 1)) for v, k in ((length.nom, 10), (width.nom, 10), (height, 100)))
        ipc = f"{ipc_style}{l:02d}{w:02d}X{h}{density.value}"
    fp = _two_pads(p, name or auto + _suffix(density), f"Chip {prefix}, {size} body", tags, pad1, length, width,
                   density, ipc, rules)
    usual = min(0.6 * width.nom, 0.6) if prefix == "R" else 0.8 * width.nom
    fp.solids = partial(model.chip, prefix, length.nom, width.nom,
                        terminal.nom if terminal else (length.nom - gap.nom) / 2, height or usual)
    return fp


def molded_part(span: Dim, body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, *, prefix: str = "D",
                style: str = "", leads: str = "molded", height: float | None = None,
                density: Density = Density.NOMINAL, process: Process = Process(), goals: Goals | None = None,
                rules: Rules = Rules(), maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """Molded diode (SMA, SMB, SMC, SOD-123, SOD-123F) or tantalum capacitor, with a polarity mark at pad 1.

    Pad 1 is the cathode of a diode and the positive end of a capacitor. `span` is the length over
    the leads; `leads` is "molded", "gullwing" or "flat", see two_lead.
    """
    density = Density(density)
    if prefix not in MOLDED_KINDS:
        raise ValueError(f"prefix must be one of {', '.join(MOLDED_KINDS)}")
    ipc_style, tags, pad1 = MOLDED_KINDS[prefix]
    p = two_lead(span, body_x, body_y, lead_len, lead_width, leads=leads, density=density, process=process,
                 goals=goals, rules=rules, maker=maker)
    l, w = (int(snap(v.nom * 10, 1)) for v in (span, body_y))
    auto = f"{prefix}_{style}" if style else f"{prefix}_{span.nom:g}x{body_y.nom:g}mm"
    if prefix == "CP" and not style:  # EIA case code: length, width and highest height in tenths of a mm
        auto = f"CP_EIA-{l:02d}{w:02d}" + (f"-{int(snap(height * 10, 1)):02d}" if height else "")
    ipc = None
    if height:
        ipc_style = {"gullwing": "SOD", "flat": "SODFL"}.get(leads, ipc_style) if prefix == "D" else ipc_style
        ipc = f"{ipc_style}{l:02d}{w:02d}X{int(snap(height * 100, 1))}{density.value}"
    size = f"{body_x.nom:g}x{body_y.nom:g} mm body, {span.nom:g} mm over the leads"
    fp = _two_pads(p, name or auto + _suffix(density), f"Molded {tags}, {size}", tags, pad1, body_x, body_y,
                   density, ipc, rules)
    usual = min((0.85 if leads == "molded" else 0.7) * body_y.nom, 2.8 if prefix == "CP" else 2.3)
    fp.solids = partial(model.molded_two, leads, prefix == "CP", span.nom, fp.body, lead_len.nom, lead_width.nom,
                        height or usual)
    return fp


def tab_part(span: Dim, body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, tab_len: Dim, tab_width: Dim,
             tab_out: float, pitch: float, pins: int, *, omit: tuple[int, ...] = (), tab_number: int = 0,
             joined: int = 0, style: str = "TO-252", vias: Vias | None = None, height: float | None = None,
             paste_coverage: float = PASTE_COVERAGE, density: Density = Density.NOMINAL,
             process: Process = Process(), goals: Goals | None = None, rules: Rules = Rules(),
             maker: MakerPads | None = None, name: str | None = None, leads: str = "gullwing") -> Footprint:
    """SOT-223, SOT-89, DPAK, D2PAK, PowerPAK: leads on the left, tab on the right, origin halfway along the span.

    span         lead tips to the end of the tab
    tab_len      soldered length of the tab, measured from its end
    tab_out      how far the tab sticks out of the body
    pins, omit   lead positions, and those without a lead, such as the cut middle lead of a DPAK
    tab_number   0 takes the number of the joined lead or a single omitted lead, or else the one after the last
    joined       the lead that runs on into the tab, such as 2 on SOT-89; its pad reaches the tab pad
    leads        "gullwing", or "nolead" for flat terminals under the body, as on PowerPAK and TOLL
    """
    density = Density(density)
    if (pins - 1) * pitch + lead_width.max > body_y.max:
        raise ValueError(f"{pins} leads at {pitch} mm pitch do not fit on a {body_y.nom:g} mm side")
    leads_out = span.nom - body_x.nom - tab_out
    if leads == "nolead":
        goals = goals or goals_for("nolead", density)
        leads_out = round(leads_out, 6)
    if tab_out < 0 or leads_out < 0 or (leads_out == 0 and leads != "nolead"):
        raise ValueError("the overall length must be larger than the body plus the tab outside it")
    if any(not 1 <= n <= pins for n in omit) or len(set(omit)) >= pins:
        raise ValueError(f"omitted leads must be between 1 and {pins}, and at least one lead must stay")
    if joined and (not 1 <= joined <= pins or joined in omit):
        raise ValueError(f"the lead joined to the tab must be one of the leads, 1 to {pins}")
    if tab_number < 0:
        raise ValueError("the tab number cannot be negative")
    p = tabbed(span, body_y, lead_len, lead_width, tab_len, tab_width, pitch, pins, density=density,
               process=process, goals=goals, rules=rules, maker=maker)
    pads = [Pad(str(n), -p.x.center, round((n - (pins + 1) / 2) * pitch, 6), p.x.length, p.x.X)
            for n in range(1, pins + 1) if n not in omit]
    number = str(tab_number or joined or (omit[0] if len(set(omit)) == 1 else pins + 1))
    warnings, size, at = list(p.warnings), (p.tab.length, p.tab.X), p.tab.center
    gap = min((math.hypot(max(at - size[0] / 2 - q.box[2], 0), max(abs(q.y) - (q.h + size[1]) / 2, 0))
               for q in pads if q.number != str(joined)), default=math.inf)
    if gap <= 0:
        raise ValueError("the leads and the tab would share copper; check the lead and tab lengths")
    if gap < rules.pad_gap - 1e-9:
        warnings.append(f"only {gap:.3f} mm between the leads and the tab")
    if joined:
        i = next(i for i, q in enumerate(pads) if q.number == str(joined))
        left, right = pads[i].box[0], at - size[0] / 2 + min(size[0] / 2, rules.corner_max)
        pads[i] = replace(pads[i], number=number, x=round((left + right) / 2, 6), w=round(right - left, 6))
    split = min(size) > 2 * MAX_PASTE_WINDOW
    pads.append(Pad(number, at, 0, *size, layers=("F.Cu", "F.Mask") if split else COPPER))
    windows = [Pad("", 0, 0, *size)]
    if split:
        windows, note = _paste_windows(size, None, paste_coverage)
        pads += [replace(q, x=round(q.x + at, 6)) for q in windows]
        warnings += note
    if vias:
        holes, note = _vias(number, size, vias, windows)
        pads += [replace(q, x=round(q.x + at, 6)) for q in holes]
        warnings += note
    pads = _shaped(pads, rules)
    middle = round((leads_out - tab_out) / 2, 4)
    graphics = _silk([replace(q, x=q.x - middle) for q in pads], body_x, body_y, rules, pin1="left")
    graphics += _fab(body_x.nom, body_y.nom)
    graphics = [replace(g, points=tuple((round(x + middle, 4), y) for x, y in g.points)) for g in graphics]
    if tab_out:
        edge, end, half = middle + body_x.nom / 2, span.nom / 2, tab_width.nom / 2
        graphics.append(Poly("F.Fab", FAB_WIDTH, tuple((round(x, 4), round(y, 4)) for x, y in (
            (edge, -half), (end, -half), (end, half), (edge, half)))))
    count = pins - len(set(omit))
    auto = f"{style}-{count}_TabPin{number}{'_ThermalVias' if vias else ''}{_suffix(density)}"
    ipc = height and ipc_name("SOT" if style.upper().startswith("SOT") else "TO", pitch, (span.nom,), height,
                              count + 1, density)
    descr = f"{style}, {count} leads and a tab, {body_x.nom:g}x{body_y.nom:g} mm body, {pitch:g} mm pitch"
    fp = _finish(p, name or auto, descr, style, pads, graphics, body_x, body_y, density, ipc, warnings)
    at = {n: round((n - (pins + 1) / 2) * pitch, 6) for n in range(1, pins + 1) if n not in omit}
    usual = 1.0 if leads == "nolead" else 1.6 if body_x.nom < 5 else 2.3 if body_x.nom < 8 else 4.4
    fp.solids = partial(model.tab, list(at.values()), at[joined] if joined else None, span.nom, fp.body, lead_len.nom,
                        lead_width.nom, tab_len.nom, tab_width.nom, tab_out, height or usual, leads == "nolead")
    return fp


def melf_part(length: Dim, diameter: Dim, terminal: Dim, *, prefix: str = "D", style: str = "",
              density: Density = Density.NOMINAL, process: Process = Process(), goals: Goals | None = None,
              rules: Rules = Rules(), maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """MELF, MiniMELF or MicroMELF resistor or diode: round, with a metal cap on each end. Pad 1 is the cathode."""
    density = Density(density)
    if prefix not in ("R", "D"):
        raise ValueError("prefix must be R or D")
    _, tags, pad1 = CHIP_KINDS[prefix]
    p = chip(length, diameter, terminal=terminal, density=density, process=process,
             goals=goals or goals_for("melf", density), rules=rules, maker=maker)
    l, d = (int(snap(v.nom * 10, 1)) for v in (length, diameter))
    auto = f"{prefix}_{style or 'MELF'}{'' if style else f'_{length.nom:g}x{diameter.nom:g}mm'}"
    fp = _two_pads(p, name or auto + _suffix(density), f"MELF {tags}, {length.nom:g} mm long, {diameter.nom:g} mm thick",
                   f"{tags} MELF", pad1, length, diameter, density, f"{prefix}{'IO' if prefix == 'D' else 'ES'}MELF"
                   f"{l:02d}{d:02d}{density.value}", rules)
    fp.solids = partial(model.melf, prefix, length.nom, diameter.nom, terminal.nom)
    return fp


def can_part(span: Dim, body_x: Dim, body_y: Dim, lead_len: Dim, lead_width: Dim, *, prefix: str = "CP",
             can: float = 0, height: float | None = None, density: Density = Density.NOMINAL,
             process: Process = Process(), goals: Goals | None = None, rules: Rules = Rules(),
             maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """Aluminum electrolytic capacitor (CP, pad 1 is the positive end) or two-lead crystal in a metal can (Y).

    span     over the ends of both leads
    body     the plastic base
    can      diameter of the can, for the name and the 3D model
    height   parts above 10 mm get larger pads
    """
    density = Density(density)
    if prefix not in ("CP", "Y"):
        raise ValueError("prefix must be CP or Y")
    if can < 0 or can > max(body_x.max, body_y.max) + 1e-9:
        raise ValueError("the can must fit on the base")
    p = two_lead(span, body_x, body_y, lead_len, lead_width, density=density, process=process, rules=rules,
                 maker=maker, goals=goals or goals_for("can_tall" if height and height > TALL_CAN else "can", density))
    if not height and not maker:
        p.warnings.append(f"no height given; the pads are for parts up to {TALL_CAN:g} mm high")
    size = f"{body_x.nom:g}x{body_y.nom:g}"
    if prefix == "CP":
        auto = f"CP_Elec_{can:g}" + (f"x{height:g}" if height else "") + "mm" if can else f"CP_Elec_{size}mm"
        tags, pad1, descr = "capacitor aluminum electrolytic", "positive", f"Aluminum electrolytic capacitor, {size} mm base"
    else:
        auto, tags, pad1, descr = f"Crystal_2Lead_{size}mm", "crystal", "", f"Two-lead crystal, {size} mm base"
    ipc = None
    if height and prefix == "CP":
        ipc = f"CAPAE{int(snap(body_x.nom * 100, 1))}X{int(snap(height * 100, 1))}{density.value}"
    fp = _two_pads(p, name or auto + _suffix(density), descr, tags, pad1, body_x, body_y, density, ipc, rules)
    fp.solids = partial(model.can, prefix, span.nom, fp.body, lead_len.nom, lead_width.nom,
                        can or 0.95 * min(fp.body), height or (0.9 * body_x.nom if prefix == "CP" else 4))
    return fp


def crystal(body_x: Dim, body_y: Dim, term_x: Dim, term_y: Dim, *, pins: int = 4, setback: Dim | None = None,
            prefix: str = "Y", height: float | None = None, density: Density = Density.NOMINAL,
            process: Process = Process(), goals: Goals | None = None, rules: Rules = Rules(),
            maker: MakerPads | None = None, name: str | None = None) -> Footprint:
    """Ceramic crystal (Y) or oscillator (X) with four terminals under the corners, or two under the ends.

    Terminal 1 is at the bottom left and the numbers run counter-clockwise, as in the makers' top views.
    `setback` is the distance from the body edges to the terminals.
    """
    density = Density(density)
    if pins not in (2, 4):
        raise ValueError("a crystal has 2 or 4 pads here; use DFN for other oscillators")
    if prefix not in ("X", "Y"):
        raise ValueError("prefix must be X or Y")
    p = corner_pads(body_x, body_y, term_x, term_y, pins=pins, setback=setback, density=density, process=process,
                    goals=goals, rules=rules, maker=maker)
    x, w, h = p.x.center, p.x.length, p.x.X
    y = p.y.center if p.y else 0
    spots = [(-x, y), (x, y), (x, -y), (-x, -y)][:pins]
    pads = _shaped([Pad(str(n), *at, w, h) for n, at in enumerate(spots, 1)], rules)
    if pins == 4:  # made with pad 1 at the top left, then turned over
        upside_down = [replace(q, y=-q.y) for q in pads]
        graphics = _silk(upside_down, body_x, body_y, rules, pin1="left") + _fab(body_x.nom, body_y.nom)
        graphics = [replace(g, points=tuple((a, -b) for a, b in g.points)) for g in graphics]
    else:
        graphics = _silk(pads, body_x, body_y, rules) + _fab(body_x.nom, body_y.nom, pin1=False)
    kind, size = {"Y": "Crystal", "X": "Oscillator"}[prefix], f"{body_x.nom:g}x{body_y.nom:g}"
    code = "".join(f"{math.floor(v.nom * 10 + 1e-6):02d}" for v in (body_x, body_y))
    fp = _finish(p, name or f"{kind}_{code}-{pins}Pin_{size}mm{_suffix(density)}", f"{kind}, {pins} pads, {size} mm body",
                 kind.lower(), pads, graphics, body_x, body_y, density, None, list(p.warnings))
    fp.solids = partial(model.crystal, [(a, -b) for a, b in spots], fp.body, (term_x.nom, term_y.nom),
                        setback.nom if setback else 0, height or 0.3 * min(fp.body))
    return fp


BALL_ROWS = "ABCDEFGHJKLMNPRTUVWY"


def ball_row(i: int) -> str:
    """JEDEC row letters: A to Y without I, O, Q, S, X and Z, then AA, AB and so on."""
    n = len(BALL_ROWS)
    return (ball_row(i // n - 1) if i >= n else "") + BALL_ROWS[i % n]


def _balls(omit, columns, rows) -> set[tuple[int, int]]:
    row = {ball_row(i): i for i in range(rows)}

    def spot(name):
        m = re.fullmatch(r"([A-Z]+)(\d+)", name)
        if not m or m[1] not in row or not 1 <= int(m[2]) <= columns:
            raise ValueError(f"omitted balls: {name or 'an empty name'} is not on the grid")
        return row[m[1]], int(m[2]) - 1

    out = set()
    for item in omit:
        ends = [spot(name) for name in item.upper().split("-")]
        if len(ends) > 2:
            raise ValueError(f"omitted balls: {item} is not a ball or a block such as D4-G7")
        (a, b), (c, d) = ends[0], ends[-1]
        out |= {(r, k) for r in range(min(a, c), max(a, c) + 1) for k in range(min(b, d), max(b, d) + 1)}
    return out


def bga(body_x: Dim, body_y: Dim, ball: Dim, pitch: float, columns: int, rows: int, *, pitch_y: float | None = None,
        stagger: str = "", omit: tuple[str, ...] = (), height: float | None = None,
        density: Density = Density.NOMINAL, rules: Rules = Rules(), maker: MakerPads | None = None,
        name: str | None = None) -> Footprint:
    """BGA with collapsing balls, seen from above with A1 at the top left.

    pitch_y   distance between the rows when it differs from the columns
    stagger   "A1" or "A2" when only every second position has a ball, starting with that one
    omit      balls that are not there: names such as "A1", or blocks such as "D4-G7"
    """
    density = Density(density)
    pitch_y = pitch if pitch_y is None else pitch_y
    if min(pitch, pitch_y) <= 0 or min(columns, rows) < 1:
        raise ValueError("need a positive pitch and at least one row and column")
    if stagger not in ("", "A1", "A2"):
        raise ValueError("stagger must be empty, A1 or A2")
    for n, step, body in ((columns, pitch, body_x), (rows, pitch_y, body_y)):
        if (n - 1) * step + ball.max > body.max:
            raise ValueError(f"{n} balls at {step} mm pitch do not fit on a {body.nom:g} mm side")
    gone = _balls(omit, columns, rows)
    if stagger:
        gone |= {(r, c) for r in range(rows) for c in range(columns) if (r + c) % 2 != (stagger == "A2")}
    nearest = min(2 * pitch, 2 * pitch_y, math.hypot(pitch, pitch_y)) if stagger else min(pitch, pitch_y)
    p = ball_grid(body_x, body_y, ball, nearest, density=density, rules=rules, maker=maker)
    pads = [Pad(f"{ball_row(r)}{c + 1}", round((c - (columns - 1) / 2) * pitch, 6),
                round((r - (rows - 1) / 2) * pitch_y, 6), p.ball, p.ball, corner=0.5, corner_max=p.ball)
            for r in range(rows) for c in range(columns) if (r, c) not in gone]
    if not pads:
        raise ValueError("every ball is omitted")
    n = len(pads)
    graphics = _silk(pads, body_x, body_y, rules, pin1="corner") + _fab(body_x.nom, body_y.nom)
    size, grid = f"{body_x.nom:g}x{body_y.nom:g}mm", f"{columns}x{rows}"
    steps = f"{pitch:g}" if pitch == pitch_y else f"{pitch:g}x{pitch_y:g}"
    ipc = None
    if height and pitch == pitch_y and not stagger:
        p100, x, y, h = (int(snap(v * 100, 1)) for v in (pitch, body_x.nom, body_y.nom, height))
        ipc = f"BGA{n}C{p100}P{columns}X{rows}_{x}X{y}X{h}{density.value}"
    layout = f"{'staggered ' if stagger else ''}{grid} grid"
    descr = f"BGA, {n} balls, {size} body, {layout}, {steps} mm pitch, {ball.nom:g} mm balls"
    auto = f"BGA-{n}_{size}_Layout{grid}_P{steps}mm{'_Stagger' if stagger else ''}{_suffix(density)}"
    fp = _finish(p, name or auto, descr, "BGA", pads, graphics, body_x, body_y, density, ipc, list(p.warnings))
    fp.solids = partial(model.bga, [(q.x, q.y) for q in pads], fp.body, ball.nom, height or 0.8 * ball.nom + 0.8)
    return fp


def _two_pads(p, name, descr, tags, pad1, body_x, body_y, density, ipc, rules) -> Footprint:
    pads = [Pad(n, s * p.x.center, 0, p.x.length, p.x.X) for n, s in (("1", -1), ("2", 1))]
    warnings = list(p.warnings)
    if p.x.G < rules.pad_gap - 1e-9:
        warnings.append(f"only {p.x.G:.3f} mm between the two pads")
    if p.x.G <= 0:
        raise ValueError("the two pads would overlap; check the terminal or lead length")
    pads = _shaped(pads, rules)
    silk = _polarity(pads, body_x, body_y, rules) if pad1 else _silk(pads, body_x, body_y, rules)
    if pad1:
        descr += f", pad 1 is {'the ' if pad1 == 'cathode' else ''}{pad1}"
    return _finish(p, name, descr, tags, pads, silk + _fab(body_x.nom, body_y.nom, pin1=bool(pad1)),
                   body_x, body_y, density, ipc, warnings)


def _polarity(pads, body_x: Dim, body_y: Dim, rules: Rules) -> list[Poly]:
    """A bracket around pad 1, open at pad 2."""
    keep, off = rules.silk_gap + SILK_WIDTH / 2, SILK_TO_BODY + SILK_WIDTH / 2
    left, top, _, _ = pads[0].box
    x = snap(max(body_x.max / 2 + off, keep - left), 0.01)
    y = snap(max(body_y.max / 2 + off, keep - top), 0.01)
    end = round(body_x.nom / 2, 4)
    return [Poly("F.SilkS", SILK_WIDTH, line) for line in
            (((-x, -y), (-x, y)), ((-x, -y), (end, -y)), ((-x, y), (end, y)))]


def _check_perimeter(body_x, body_y, lead_width, pitch, pitch_x, pins_x, pins_y, ep, ep_mask):
    if ep and (min(ep) <= 0 or ep[0] >= body_x.max or ep[1] >= body_y.max):
        raise ValueError("the exposed pad must be larger than zero and smaller than the body")
    if ep_mask and not ep:
        raise ValueError("a mask opening needs an exposed pad")
    if ep_mask and (min(ep_mask) <= 0 or ep_mask[0] > ep[0] or ep_mask[1] > ep[1]):
        raise ValueError("the mask opening must be larger than zero and no larger than the exposed pad")
    if not pins_y:
        raise ValueError("pins on the top and bottom only: swap x and y so the rows are left and right")
    for pins, step, body in ((pins_x, pitch_x, body_x), (pins_y, pitch, body_y)):
        if pins and (pins - 1) * step + lead_width.max > body.max:
            raise ValueError(f"{pins} pins at {step} mm pitch do not fit on a {body.nom:g} mm side")


def _build(p, kind, tags, body_x, body_y, pitch, pitch_x, pins_x, pins_y, pin1, omit, keep_numbers,
           ep, ep_mask, vias, density, ipc, paste_windows, paste_coverage, rules, name) -> Footprint:
    warnings = [w for w in p.warnings if p.maker or not w.startswith("corner")]
    pads, cut = _perimeter_pads(p, None if p.maker else rules.pad_gap, pitch, pitch_x, pins_x, pins_y, pin1,
                                omit, keep_numbers)
    if cut:
        warnings.append(f"corner: the pads next to each corner are {cut:g} mm shorter at the heel, "
                        f"to keep {rules.pad_gap} mm between adjacent sides")
    pins = len(pads)
    if vias and not ep:
        raise ValueError("thermal vias need an exposed pad")
    if ep:
        opening = ep_mask or ep
        number = str(max(int(q.number) for q in pads) + 1)
        layers = ("F.Cu",) if ep_mask else ("F.Cu", "F.Mask")
        pads.append(Pad(number, 0, 0, *ep, layers=layers, rounded=False))
        if ep_mask:
            pads.append(Pad("", 0, 0, *ep_mask, layers=("F.Mask",), rounded=False))
        windows, note = _paste_windows(opening, paste_windows, paste_coverage)
        pads += windows
        warnings += note
        if vias:
            holes, note = _vias(number, ep, vias, windows)
            pads += holes
            warnings += note
    pads = _shaped(pads, rules)
    graphics = _silk(pads, body_x, body_y, rules, pin1=pin1, four_sided=bool(pins_x))
    graphics += _fab(body_x.nom, body_y.nom)
    auto = kicad_name(kind, pins, body_x.nom, body_y.nom, pitch, ep, density, ep_mask, vias)
    descr = f"{kind}, {pins} pins, {body_x.nom:g}x{body_y.nom:g} mm body, {pitch:g} mm pitch"
    return _finish(p, name or auto, descr, tags, pads, graphics, body_x, body_y, density, ipc, warnings)


def _shaped(pads, rules: Rules) -> list[Pad]:
    return [q if q.drill else replace(q, corner=rules.corner, corner_max=rules.corner_max) for q in pads]


def _leads(fp) -> list[Pad]:
    """The pads of the leads, without the exposed pad and its paste and vias."""
    return [q for q in fp.pads if q.number and q.layers == COPPER]


def _finish(p, name, descr, tags, pads, graphics, body_x, body_y, density, ipc, warnings) -> Footprint:
    w, h = p.courtyard[0] / 2, p.courtyard[1] / 2
    graphics.append(Poly("F.CrtYd", COURTYARD_WIDTH, ((-w, -h), (w, -h), (w, h), (-w, h))))
    descr += ", pads from the datasheet" if p.maker else f", IPC-7351B density level {density.value}"
    descr += ", generated by ipc-pretty"
    if ipc and not p.maker:
        descr += f", IPC name {ipc}"
    return Footprint(name, descr, tags, pads, graphics, (body_x.nom, body_y.nom), p.courtyard, p, warnings)


def _suffix(density) -> str:
    """M and L are marked so the three densities can share a library."""
    return "" if density is Density.NOMINAL else f"_{density.value}"


def kicad_name(kind, pins, body_x, body_y, pitch, ep=None, density=Density.NOMINAL, ep_mask=None, vias=None) -> str:
    name = f"{kind}-{pins}{'-1EP' if ep else ''}_{body_x:g}x{body_y:g}mm_P{pitch:g}mm"
    if ep:
        name += f"_EP{ep[0]:g}x{ep[1]:g}mm"
    if ep_mask:
        name += f"_Mask{ep_mask[0]:g}x{ep_mask[1]:g}mm"
    if vias:
        name += "_ThermalVias"
    return name + _suffix(density)


def ipc_name(style, pitch, sizes, height, pins, density=Density.NOMINAL) -> str:
    """IPC-7351B style, in hundredths of a millimetre. `pins` includes the exposed pad.

    `sizes` is the body for no-lead parts and the lead span for gullwing parts.
    """
    p, *rest = (int(snap(v * 100, 1)) for v in (pitch, *sizes, height))
    return f"{style}{p}P{'X'.join(map(str, rest))}-{pins}{density.value}"


def _perimeter_pads(p: Pattern, min_gap, pitch, pitch_x, pins_x, pins_y, pin1, omit, keep_numbers):
    def row(n, step):
        return [round((i - (n - 1) / 2) * step, 6) for i in range(n)]
    c, w, h = p.x.center, p.x.length, p.x.X
    left = [(-c, y, w, h) for y in row(pins_y, pitch)]
    right = [(c, y, w, h) for y in reversed(row(pins_y, pitch))]
    if p.y:
        c, w, h = p.y.center, p.y.X, p.y.length
        bottom = [(x, c, w, h) for x in row(pins_x, pitch_x)]
        top = [(x, -c, w, h) for x in reversed(row(pins_x, pitch_x))]
    else:
        bottom = top = []
    spots = [(side, *spot) for side, group in (("left", left), ("bottom", bottom), ("right", right), ("top", top))
             for spot in group]
    if pin1 != "left":
        if not top:
            raise ValueError("pin 1 cannot be in the top row: there is no top row")
        k = 1 if pin1 == "top" else (pins_x + 1) // 2
        spots = spots[-k:] + spots[:-k]
    if any(not 1 <= n <= len(spots) for n in omit):
        raise ValueError(f"omitted positions must be between 1 and {len(spots)}")
    if 1 in omit:
        raise ValueError("position 1 cannot be omitted, because the pin 1 mark points at it")
    kept = [(n, spot) for n, spot in enumerate(spots, 1) if n not in omit]
    sides = {side: [] for side in ("left", "bottom", "right", "top")}
    for i, (n, (side, *spot)) in enumerate(kept, 1):
        sides[side].append(Pad(str(n if keep_numbers else i), *spot))
    cut = 0 if min_gap is None else _cut_corners(sides, min_gap)
    return sorted((q for group in sides.values() for q in group), key=lambda q: int(q.number)), cut


def _cut_corners(sides, min_gap) -> float:
    """Shorten the heels of the pads next to each corner until adjacent rows are min_gap apart.

    Changes the lists in `sides` and returns the cut, which is the same at all corners. The toe
    stays put, so a pad's centre moves out by half the cut.
    """
    step, steps, ends = 0.005, 0, set()
    for column, sx in (("left", -1), ("right", 1)):
        for row, sy in (("top", -1), ("bottom", 1)):
            if not (sides[column] and sides[row]):
                continue
            i, a = max(enumerate(sides[column]), key=lambda e: sy * e[1].y)
            j, b = max(enumerate(sides[row]), key=lambda e: sx * e[1].x)
            ends |= {(column, i), (row, j)}
            dx = (sx * a.x - a.w / 2) - (sx * b.x + b.w / 2)
            dy = (sy * b.y - b.h / 2) - (sy * a.y + a.h / 2)
            while math.hypot(max(dx + steps * step, 0), max(dy + steps * step, 0)) < min_gap - 1e-9:
                steps += 1
    cut = round(steps * step, 6)
    if cut:
        for side, i in ends:
            q = sides[side][i]
            axis, size, sign = {"left": ("x", "w", -1), "right": ("x", "w", 1),
                                "top": ("y", "h", -1), "bottom": ("y", "h", 1)}[side]
            if cut > getattr(q, size) / 2:
                raise ValueError("the rows collide at the corners; check pin count, pitch and lead length")
            sides[side][i] = replace(q, **{axis: round(getattr(q, axis) + sign * cut / 2, 6),
                                           size: round(getattr(q, size) - cut, 6)})
    return cut


def _paste_windows(ep, count, coverage):
    if not 0 < coverage <= 1:
        raise ValueError("paste coverage must be above 0 and at most 1")
    if count is None:
        count = tuple(max(1, math.ceil(s / MAX_PASTE_WINDOW - 1e-9)) for s in ep)
    if min(count) < 1:
        raise ValueError("need at least one paste window in each direction")
    cell = [s / n for s, n in zip(ep, count)]
    # The same margin on all sides of every cell, solved so the total area is right.
    a, b = cell
    margin = ((a + b) - math.sqrt((a + b) ** 2 - 4 * a * b * (1 - coverage))) / 4
    w, h = (snap(c - 2 * margin, 0.01) for c in cell)
    notes = []
    if max(count) > 1 and 2 * margin < MIN_PASTE_WEB - 1e-9:
        notes.append(f"paste: only {2 * margin:.2f} mm of stencil between windows")
    return [Pad("", round((i - (count[0] - 1) / 2) * a, 6), round((j - (count[1] - 1) / 2) * b, 6),
                w, h, layers=PASTE_ONLY)
            for i in range(count[0]) for j in range(count[1])], notes


def _vias(number, ep, vias: Vias, windows):
    count, size = (vias.x, vias.y), round(vias.drill + 2 * VIA_RING, 6)
    if min(count) < 1 or vias.drill <= 0:
        raise ValueError("thermal vias need at least one per direction and a drill above 0")
    if vias.pitch is not None and vias.pitch <= 0:
        raise ValueError("the via pitch must be above 0")
    # Evenly spread, but with the outer vias kept inside the pad.
    steps = [vias.pitch or min(s / n, (s - size) / max(n - 1, 1)) for s, n in zip(ep, count)]
    for s, n, step in zip(ep, count, steps):
        if size > s + 1e-9 or (n - 1) * step + size > s + 1e-9:
            raise ValueError(f"{n} vias of {size:g} mm do not fit on {s:g} mm of exposed pad")
        if n > 1 and step <= vias.drill:
            raise ValueError("the via holes overlap; use fewer vias or a larger pitch")
    notes = []
    web = min((step - vias.drill for n, step in zip(count, steps) if n > 1), default=MIN_HOLE_WEB)
    if web < MIN_HOLE_WEB - 1e-9:
        notes.append(f"vias: only {web:.2f} mm between holes")
    holes = [Pad(number, round((i - (vias.x - 1) / 2) * steps[0], 6), round((j - (vias.y - 1) / 2) * steps[1], 6),
                 size, size, ALL_COPPER, drill=vias.drill, corner=0.5, corner_max=size) for i in range(vias.x) for j in range(vias.y)]
    r = vias.drill / 2
    wet = sum(any(a - r < v.x < c + r and b - r < v.y < d + r for a, b, c, d in (w.box for w in windows))
              for v in holes)
    if wet:
        notes.append(f"vias: {wet} of {len(holes)} are under solder paste; have them filled or plugged")
    return [Pad(number, 0, 0, *ep, layers=("B.Cu",), rounded=False), *holes], notes


def _silk(pads, body_x: Dim, body_y: Dim, rules: Rules, pin1=None, four_sided=False) -> list[Poly]:
    off = SILK_TO_BODY + SILK_WIDTH / 2
    x, y = (snap(b.max / 2 + off, 0.01) for b in (body_x, body_y))
    keep = rules.silk_gap + SILK_WIDTH / 2
    boxes = [(a - keep, b - keep, c + keep, d + keep)
             for a, b, c, d in (q.box for q in pads if "F.Mask" in q.layers)]
    out = []
    for s in (-1, 1):
        for a, b in _clip(-x, x, [(q[0], q[2]) for q in boxes if q[1] < s * y < q[3]]):
            if four_sided and s < 0 and a == -x and b != x:
                continue
            out.append(Poly("F.SilkS", SILK_WIDTH, ((a, s * y), (b, s * y))))
        for a, b in _clip(-y, y, [(q[1], q[3]) for q in boxes if q[0] < s * x < q[2]]):
            if pin1 and s < 0 and a == -y and b != y:
                continue
            out.append(Poly("F.SilkS", SILK_WIDTH, ((s * x, a), (s * x, b))))
    if not pin1:
        return out
    # Pin 1 arrow, outside the body and pointing along the row at pin 1.
    first, size = pads[0].box, 0.30
    if pin1 == "corner":
        tri = ((-x - 0.12, -y - 0.12), (-x - 0.36, -y - 0.16), (-x - 0.16, -y - 0.36))
    elif pin1 == "top":
        tip, cy = first[0] - keep, min(first[1] + size / 2, -y - size / 2)
        tri = ((tip, cy), (tip - size, cy - size / 2), (tip - size, cy + size / 2))
    else:
        tip, cx = first[1] - keep, min(first[0] + size / 2, -x - size / 2)
        if pin1 == "middle":
            cx = pads[0].x
        tri = ((cx, tip), (cx - size / 2, tip - size), (cx + size / 2, tip - size))
    out.append(Poly("F.SilkS", SILK_WIDTH, tuple((round(a, 4), round(b, 4)) for a, b in tri), True))
    return out


def _clip(lo, hi, blocked):
    """Parts of lo..hi outside the blocked spans, dropping very short ones."""
    parts, at = [], lo
    for a, b in sorted(blocked) + [(hi, hi)]:
        if min(a, hi) - at >= MIN_SILK_LINE:
            parts.append((round(at, 4), round(min(a, hi), 4)))
        at = max(at, b)
    return parts


def _fab(w, h, pin1=True) -> list[Poly]:
    x, y, c = w / 2, h / 2, min(1.0, min(w, h) / 4)
    if not pin1:
        return [Poly("F.Fab", FAB_WIDTH, ((-x, -y), (x, -y), (x, y), (-x, y)))]
    return [Poly("F.Fab", FAB_WIDTH, ((-x + c, -y), (x, -y), (x, y), (-x, y), (-x, -y + c)))]
