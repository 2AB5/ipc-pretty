"""Writes a Footprint as a .kicad_mod file.

The file uses the KiCad 7 format, which later versions open and convert when they save.
"""
from __future__ import annotations

import re
from pathlib import Path

from .footprint import Footprint, Pad, Poly, Text

FORMAT = 20221018  # KiCad 7.0


def num(v: float) -> str:
    text = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _text(kind: str, t: Text) -> str:
    return (f"  (fp_text {kind} {quote(t.text)} (at 0 {num(t.y)}) (layer \"{t.layer}\")\n"
            f"    (effects (font (size {num(t.size)} {num(t.size)}) (thickness {num(t.thickness)})))\n  )")


def _graphic(g: Poly) -> str:
    stroke = f"(stroke (width {num(g.width)}) (type solid))"
    if len(g.points) == 2:
        (a, b), (c, d) = g.points
        return f'  (fp_line (start {num(a)} {num(b)}) (end {num(c)} {num(d)}) {stroke} (layer "{g.layer}"))'
    pts = " ".join(f"(xy {num(x)} {num(y)})" for x, y in g.points)
    return (f"  (fp_poly (pts {pts}) {stroke} (fill {'solid' if g.filled else 'none'}) "
            f'(layer "{g.layer}"))')


def _pad(p: Pad) -> str:
    if p.drill:
        return (f"  (pad {quote(p.number)} thru_hole circle (at {num(p.x)} {num(p.y)}) (size {num(p.w)} {num(p.h)}) "
                f"(drill {num(p.drill)}) (layers {' '.join(map(quote, p.layers))}))")
    ratio = p.corner_ratio
    if ratio >= 0.5 and p.w == p.h:
        ratio, shape = 0, "circle"
    else:
        shape = "roundrect" if ratio else "rect"
    layers = " ".join(quote(layer) for layer in p.layers)
    return (f"  (pad {quote(p.number)} smd {shape} (at {num(p.x)} {num(p.y)}) (size {num(p.w)} {num(p.h)}) "
            f"(layers {layers})" + (f" (roundrect_rratio {num(ratio)})" if ratio else "") + ")")


def dumps(fp: Footprint) -> str:
    texts = zip(("reference", "value", "user"), fp.texts())
    lines = [
        f'(footprint {quote(fp.name)} (version {FORMAT}) (generator ipc_pretty)',
        '  (layer "F.Cu")',
        f"  (descr {quote(fp.description)})",
        f"  (tags {quote(fp.tags)})",
        "  (attr smd)",
        *(_text(kind, t) for kind, t in texts),
        *map(_graphic, fp.graphics),
        *map(_pad, fp.pads),
        ")",
    ]
    return "\n".join(lines) + "\n"


def save(fp: Footprint, folder: str | Path, *, overwrite: bool = False) -> Path:
    """Write <folder>/<name>.kicad_mod. Use a folder ending in .pretty as a KiCad library."""
    if not re.fullmatch(r"[\w.+-]+", fp.name):
        raise ValueError(f"{fp.name!r} is not a safe footprint name; use letters, digits and _ . + -")
    path = Path(folder) / f"{fp.name}.kicad_mod"
    if path.exists() and not overwrite:
        raise FileExistsError(f"{path} already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(fp), encoding="utf-8")
    return path
