"""Compares the pads of an existing .kicad_mod file with calculated footprints."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace

from .footprint import Footprint, Pad
from .goals import Density

TOLERANCE = 0.05   # rounding of the calculated pads
EDGES = ("outer", "inner", "width")


def _parse(text: str) -> list:
    stack = [[]]
    for quoted, bracket, word in re.findall(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', text):
        if bracket == "(":
            stack.append([])
        elif bracket == ")":
            if len(stack) < 2:
                raise ValueError("this is not a KiCad footprint file")
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(word or quoted)
    if len(stack) != 1 or not stack[0] or not isinstance(stack[0][0], list):
        raise ValueError("this is not a KiCad footprint file")
    return stack[0][0]


def read_pads(text: str, holes: bool = False) -> list[Pad]:
    """The numbered pads of a .kicad_mod file, either surface-mount or with holes. Turned pads are read as their
    outline box."""
    tree = _parse(text)
    if tree[:1] == ["kicad_footprint_lib"]:  # KiCad 11
        tree = next((x for x in tree if isinstance(x, list) and x[:1] == ["footprint"]), [])
    if tree[:1] not in (["footprint"], ["module"]):
        raise ValueError("this is not a KiCad footprint file")
    pads = []
    for item in tree:
        if not (isinstance(item, list) and item[:1] == ["pad"] and len(item) > 3 and item[1]
                and item[2] == ("thru_hole" if holes else "smd")):
            continue
        part = {x[0]: x[1:] for x in item if isinstance(x, list) and x}
        if not {"F.Cu", "*.Cu", "B.Cu"} & set(part.get("layers", [])):
            continue
        try:
            x, y, *turn = map(float, part["at"][:3])
            w, h = map(float, part["size"][:2])
            drill = [float(d) for d in part["drill"] if isinstance(d, str) and d != "oval"] if holes else [0]
            box = [(-w / 2, -h / 2), (w / 2, h / 2)]
            for shape in part.get("primitives", []):
                for points in shape[1:]:
                    if points[:1] == ["pts"]:
                        box += [(float(p[1]), float(p[2])) for p in points[1:] if p[:1] == ["xy"]]
        except (KeyError, ValueError, IndexError):
            raise ValueError(f"pad {item[1]} in this file cannot be read") from None
        x0, x1 = min(p[0] for p in box), max(p[0] for p in box)
        y0, y1 = min(p[1] for p in box), max(p[1] for p in box)
        a = math.radians(turn[0] if turn else 0)
        c, s = math.cos(a), math.sin(a)
        mx, my, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        pads.append(Pad(item[1], round(x + mx * c + my * s, 6), round(y - mx * s + my * c, 6),
                        round(abs(w * c) + abs(h * s), 6), round(abs(w * s) + abs(h * c), 6), drill=min(drill)))
    if not pads:
        raise ValueError(f"this footprint has no {'through-hole' if holes else 'surface-mount'} pads with a number")
    return pads


@dataclass
class Match:
    """How a footprint compares. `lines` is the report; `pads` are its pads, moved onto the calculated ones."""
    ok: bool
    summary: str
    lines: list[str] = field(default_factory=list)
    pads: list[Pad] = field(default_factory=list)


def _bounds(pads):
    boxes = [p.box for p in pads]
    return [f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max))]


def _turned(pads, quarter):
    for _ in range(quarter):
        pads = [replace(p, x=p.y, y=-p.x, w=p.h, h=p.w) for p in pads]
    return pads


def _aligned(pads, target):
    """`pads` turned by quarter turns and moved so that pads with the same number lie on each other."""
    shared = {p.number for p in pads} & {p.number for p in target}
    if not shared:
        raise ValueError("no pad number is the same in both footprints; check the package type and the pin count")
    goal = _bounds([p for p in target if p.number in shared])
    best = None
    for quarter in range(4):
        turned = _turned(pads, quarter)
        now = _bounds([p for p in turned if p.number in shared])
        dx, dy = ((goal[i] + goal[i + 2] - now[i] - now[i + 2]) / 2 for i in (0, 1))
        moved = [replace(p, x=round(p.x + dx, 6), y=round(p.y + dy, 6)) for p in turned]
        off = sum(min(math.hypot(p.x - q.x, p.y - q.y) for q in target if q.number == p.number)
                  for p in moved if p.number in shared)
        if best is None or off < best[0] - 1e-6:
            best = off, moved
    return best[1]


def _copper(fp: Footprint) -> list[Pad]:
    if fp.pattern.hole:
        return [p for p in fp.pads if p.number and p.plated and "*.Mask" in p.layers]
    bare = fp.pattern.source == "IPC-7351B"  # an exposed pad can have its mask opening apart
    return [p for p in fp.pads if p.number and "F.Cu" in p.layers and not p.drill and (bare or "F.Mask" in p.layers)]


def _edges(pad: Pad, along: str, side: int) -> tuple[float, float, float]:
    """Outer edge, inner edge and width of a pad; the edges are measured from the middle of the part."""
    at, length, width = (pad.x, pad.w, pad.h) if along == "x" else (pad.y, pad.h, pad.w)
    return side * at + length / 2, side * at - length / 2, width


def _direction(pad: Pad, fp: Footprint):
    """The axis a perimeter pad points along and its side, or None for a pad in the middle and for balls."""
    p = fp.pattern
    if p.corners:
        return None
    if p.ball or (abs(pad.x) < 1e-9 and abs(pad.y) < 1e-9):
        return None
    for along, land, at in (("x", p.x, pad.x), ("x", p.tab, pad.x), ("y", p.y, pad.y)):
        across = pad.h if along == "x" else pad.w
        outer = abs(at) + (pad.w if along == "x" else pad.h) / 2
        if land and abs(across - land.X) < 1e-6 and abs(outer - land.Z / 2) < 1e-6:
            return along, 1 if at > 0 else -1
    return None


def _merged(pads, numbers) -> list[Pad]:
    out = [p for p in pads if p.number not in numbers]
    for n in sorted(numbers):
        a, b, c, d = _bounds([p for p in pads if p.number == n])
        out.append(Pad(n, round((a + c) / 2, 6), round((b + d) / 2, 6), round(c - a, 6), round(d - b, 6)))
    return out


def _numbers(names) -> str:
    """1, 2, 3, 5 becomes 1-3, 5."""
    if not all(n.isdigit() for n in names):
        return ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")
    runs = []
    for n in sorted({int(n) for n in names}):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def compare(text: str, footprints: dict[Density, Footprint]) -> Match:
    """Compare a .kicad_mod file with the same part calculated at all three density levels.

    A pad is fine when its outer edge, inner edge and width are all between Least and Most, give or
    take the 0.05 mm that calculated pads are rounded to.
    """
    levels = {d: _copper(footprints[d]) for d in Density}
    nominal = levels[Density.NOMINAL]
    fp = footprints[Density.NOMINAL]
    theirs = _aligned(read_pads(text, bool(fp.pattern.hole)), nominal)
    both = {p.number for p in theirs}, {p.number for p in nominal}
    if 2 * len(both[0] & both[1]) < max(map(len, both)):
        raise ValueError(f"the file has {len(both[0])} pads and the calculated footprint {len(both[1])}; "
                         "check the package type and the pin count")
    # One pad in the file can stand for several of ours, such as the lead and the tab of a SOT-89.
    single = {n for n in both[0] if sum(q.number == n for q in theirs) < sum(q.number == n for q in nominal)}
    levels = {d: _merged(pads, single) for d, pads in levels.items()}
    nominal = levels[Density.NOMINAL]
    groups, missing, bad, used = defaultdict(list), [], set(), set()
    for i, ours in enumerate(nominal):
        found = [(math.hypot(q.x - ours.x, q.y - ours.y), k) for k, q in enumerate(theirs)
                 if q.number == ours.number and k not in used]
        if not found:
            missing.append(ours.number)
            continue
        used.add(min(found)[1])
        pad = theirs[min(found)[1]]
        found_direction = _direction(ours, fp)
        notes = []
        if found_direction:
            along, side = found_direction
            across = pad.y - ours.y if along == "x" else pad.x - ours.x
            if abs(across) > TOLERANCE:
                notes.append(f"{abs(across):.2f} mm off along the row")
            want = {d: _edges(levels[d][i], along, side) for d in Density}
            have = _edges(pad, along, side)
            for k, edge in enumerate(EDGES):
                # A larger pad has its outer edge further out and its inner edge further in.
                sign = -1 if edge == "inner" else 1
                least, most = (sign * want[d][k] for d in (Density.LEAST, Density.MOST))
                least, most = min(least, most), max(least, most)
                if sign * have[k] < least - TOLERANCE - 1e-6:
                    notes.append(_note(edge, "short", least - sign * have[k]))
                elif sign * have[k] > most + TOLERANCE + 1e-6:
                    notes.append(_note(edge, "long", sign * have[k] - most))
        elif fp.pattern.hole:
            off = math.hypot(pad.x - ours.x, pad.y - ours.y)
            if off > TOLERANCE:
                notes.append(f"{off:.2f} mm from where it should be")
            for what, have, want in (("hole", pad.drill, [levels[d][i].drill for d in Density]),
                                     ("pad", min(pad.w, pad.h), [min(levels[d][i].w, levels[d][i].h) for d in Density])):
                if not min(want) - TOLERANCE - 1e-6 <= have <= max(want) + TOLERANCE + 1e-6:
                    notes.append(f"{what} {have:g} mm instead of {min(want):g} to {max(want):g} mm")
        elif fp.pattern.corners:
            for along, name in (("x", "left and right"), ("y", "top and bottom")):
                side = 1 if (ours.x if along == "x" else ours.y) > 0 else -1
                want = {d: _edges(levels[d][i], along, side) for d in Density}
                have = _edges(pad, along, side)
                for k, sign in enumerate((1, -1)):
                    least, most = (sign * want[d][k] for d in (Density.LEAST, Density.MOST))
                    edge = f"{'outer' if sign > 0 else 'inner'} edge, {name},"
                    if sign * have[k] < least - TOLERANCE - 1e-6:
                        notes.append(f"{edge} {least - sign * have[k]:.2f} mm short of Least")
                    elif sign * have[k] > most + TOLERANCE + 1e-6:
                        notes.append(f"{edge} {sign * have[k] - most:.2f} mm beyond Most")
        else:
            off = math.hypot(pad.x - ours.x, pad.y - ours.y)
            if off > TOLERANCE:
                notes.append(f"{off:.2f} mm from where it should be")
            sizes = [(q.w, q.h) for q in (levels[d][i] for d in Density)]
            if any(not min(s) - TOLERANCE - 1e-6 <= v <= max(s) + TOLERANCE + 1e-6
                   for v, s in zip((pad.w, pad.h), zip(*sizes))):
                notes.append(f"{pad.w:g} mm across instead of {ours.w:g} mm" if fp.pattern.ball else
                             f"{pad.w:g} x {pad.h:g} mm instead of {ours.w:g} x {ours.h:g} mm")
        if notes:
            bad.add(i)
            groups["; ".join(notes)].append(ours.number)
    extra = sorted({q.number for q in theirs} - {p.number for p in nominal})
    lines = [f"Pad{'s' if len(n) > 1 else ''} {_numbers(n)}: {note}" for note, n in groups.items()]
    if missing:
        lines.append(f"Missing: {_numbers(missing)}")
    if extra:
        lines.append(f"Not in the calculated footprint: {_numbers(extra)}")
    total = len(nominal)
    rules = fp.pattern.source
    if not lines:
        return Match(True, f"All {total} pads are within {rules}", [], theirs)
    fine = total - len(bad) - len(missing)
    return Match(False, f"{fine} of {total} pads are within {rules}", lines, theirs)


def _note(edge, kind, by) -> str:
    size = f"{by:.2f} mm"
    if edge == "width":
        return f"{size} narrower than Least" if kind == "short" else f"{size} wider than Most"
    return f"{edge} edge {size} " + ("short of Least" if kind == "short" else "beyond Most")
