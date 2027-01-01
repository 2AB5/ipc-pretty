"""Writes a Footprint as a .kicad_mod file.

The file uses the KiCad 7 format, which later versions open and convert when they save.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import step
from .footprint import Arc, Footprint, Pad, Poly, Text

FORMAT = 20221018  # KiCad 7.0


def num(v: float) -> str:
    text = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _text(kind: str, t: Text) -> str:
    return (f"  (fp_text {kind} {quote(t.text)} (at {num(t.x)} {num(t.y)}) (layer \"{t.layer}\")\n"
            f"    (effects (font (size {num(t.size)} {num(t.size)}) (thickness {num(t.thickness)})))\n  )")


def _graphic(g: Poly | Arc) -> str:
    stroke = f"(stroke (width {num(g.width)}) (type solid))"
    if isinstance(g, Arc):
        place = (("center", (g.x, g.y)), ("end", g.at(0))) if g.full else tuple(
            (name, g.at(a)) for name, a in (("start", g.start), ("mid", (g.start + g.end) / 2), ("end", g.end)))
        points = " ".join(f"({name} {num(x)} {num(y)})" for name, (x, y) in place)
        fill = f" (fill {'solid' if g.filled else 'none'})" if g.full else ""
        return f'  (fp_{"circle" if g.full else "arc"} {points} {stroke}{fill} (layer "{g.layer}"))'
    if len(g.points) == 2:
        (a, b), (c, d) = g.points
        return f'  (fp_line (start {num(a)} {num(b)}) (end {num(c)} {num(d)}) {stroke} (layer "{g.layer}"))'
    pts = " ".join(f"(xy {num(x)} {num(y)})" for x, y in g.points)
    return (f"  (fp_poly (pts {pts}) {stroke} (fill {'solid' if g.filled else 'none'}) "
            f'(layer "{g.layer}"))')


def _pad(p: Pad) -> str:
    ratio = p.corner_ratio
    if ratio >= 0.5 and (p.drill or p.w == p.h):
        ratio, shape = 0, "circle" if p.w == p.h else "oval"
    else:
        shape = "roundrect" if ratio else "rect"
    layers = " ".join(quote(layer) for layer in p.layers)
    kind = "smd" if not p.drill else "thru_hole" if p.plated else "np_thru_hole"
    drill = f"(drill {num(p.drill)}) " if p.drill else ""
    return (f"  (pad {quote(p.number)} {kind} {shape} (at {num(p.x)} {num(p.y)}) (size {num(p.w)} {num(p.h)}) {drill}"
            f"(layers {layers})" + (f" (roundrect_rratio {num(ratio)})" if ratio else "") + ")")


def dumps(fp: Footprint, model: str = "") -> str:
    """`model` is the path of the 3D model, as KiCad should look for it."""
    texts = zip(("reference", "value", "user"), fp.texts())
    lines = [
        f'(footprint {quote(fp.name)} (version {FORMAT}) (generator ipc_pretty)',
        '  (layer "F.Cu")',
        f"  (descr {quote(fp.description)})",
        f"  (tags {quote(fp.tags)})",
        f"  (attr {fp.mount or 'exclude_from_pos_files exclude_from_bom'})",
        *(_text(kind, t) for kind, t in texts),
        *map(_graphic, fp.graphics),
        *map(_pad, fp.pads),
        *([f"  (model {quote(model)} (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))"] if model else []),
        ")",
    ]
    return "\n".join(lines) + "\n"


def files(fp: Footprint, folder: str | Path, model: bool = False) -> list[Path]:
    """What save writes: the footprint, and the 3D model in a .3dshapes folder next to the library."""
    folder = Path(folder)
    out = [folder / f"{fp.name}.kicad_mod"]
    return out + [folder.resolve().with_suffix(".3dshapes") / f"{fp.name}.step"] if model and fp.solids else out


def _model_path(path: Path) -> str:
    """KiCad finds a model from the project folder when the library is in one, and from the full path otherwise."""
    path = path.resolve()
    project = path.parents[1]
    return f"${{KIPRJMOD}}/{path.parent.name}/{path.name}" if any(project.glob("*.kicad_pro")) else path.as_posix()


def save(fp: Footprint, folder: str | Path, *, overwrite: bool = False, model: bool = False) -> Path:
    """Write <folder>/<name>.kicad_mod, and its 3D model if asked. Use a folder ending in .pretty as a KiCad library."""
    if not re.fullmatch(r"[\w.+-]+", fp.name):
        raise ValueError(f"{fp.name!r} is not a safe footprint name; use letters, digits and _ . + -")
    model = model and fp.solids is not None
    paths = files(fp, folder, model)
    for path in paths:
        if path.exists() and not overwrite:
            raise FileExistsError(f"{path} already exists")
        path.parent.mkdir(parents=True, exist_ok=True)
    if model:
        paths[1].write_text(step.dumps(fp.name, fp.solids()), encoding="ascii")
    paths[0].write_text(dumps(fp, _model_path(paths[1]) if model else ""), encoding="utf-8")
    return paths[0]
