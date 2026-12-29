"""Swap the footprints on one of KiCad's example boards for ours.

usage: python tools/example_board.py <KiCad demos>/kit-dev-coldfire-xilinx_5213 <out folder>
Compares the pads, and writes a copy of the project for each density level. Open a copy in KiCad 10 or newer,
or check it with: kicad-cli pcb drc --refill-zones <board>
"""
import re, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common_packages import PACKAGES
from ipc_pretty import Density, compare, dumps, read_pads, save

MAKE = {name: make for _, name, make in PACKAGES}
# The same outlines under other names. The chips are from StickHub, another example.
MAKE.update({a: MAKE[b] for a, b in {"TQFP-144_20x20mm_P0.5mm": "LQFP-144_20x20mm_P0.5mm", "D_0402": "D_0402_1005Metric",
                                     "R_1005_C": "R_0402_1005Metric",
                                     "1005_C": "C_0402_1005Metric", "1608_C": "C_0603_1608Metric",
                                     "2012_C": "C_0805_2012Metric"}.items()})
AT = re.compile(r"\(at (\S+) ([^\s)]+)(?: ([^\s)]+))?\)")


def blocks(text, kind):
    """Start and end of every (kind ...) in the text, the last one first."""
    opened, found, depth = [], [], 0
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|[()]', text):
        if m[0] == "(":
            depth += 1
            if re.match(rf"\({kind}\s", text[m.start():m.start() + 20]):
                opened.append((depth, m.start()))
        elif m[0] == ")":
            if opened and opened[-1][0] == depth:
                found.append((opened.pop()[1], m.end()))
            depth -= 1
    return found[::-1]


def on_back(block):
    return '(layer "B.Cu")' in block[:block.index("(at ")]


def as_library(block):
    """The pads of a placed footprint as in a library file: not turned, and seen from the top."""
    turn, flip = float(AT.search(block)[3] or 0), -1 if on_back(block) else 1
    pads = []
    for start, end in blocks(block, "pad")[::-1]:
        pad = block[start:end]
        x, y, angle = (float(v or 0) for v in AT.search(pad).groups())
        name, kind = re.match(r'\(pad "(.*?)" (\w+)', pad).groups()
        size = re.search(r"\(size .*?\)", pad)[0]
        pads.append(f'(pad "{name}" {kind} rect (at {x} {flip * y} {angle - turn}) {size} (layers "F.Cu"))')
    return "(footprint x " + " ".join(pads) + ")"


def swap(block, fp):
    """Give a placed footprint our pads and 3D model. Its place, nets and texts stay."""
    turn, flip = float(AT.search(block)[3] or 0), -1 if on_back(block) else 1
    ours = {p.number: p for p in fp.pads}
    for start, end in blocks(block, "pad"):
        pad = block[start:end]
        p = ours[re.match(r'\(pad "(.*?)"', pad)[1]]
        ratio = f"(roundrect_rratio {p.corner_ratio:.6g})"
        pad = AT.sub(f"(at {p.x:g} {flip * p.y + 0:g} {turn:g})", pad, count=1)
        pad = re.sub(r"\(size .*?\)", f"(size {p.w:g} {p.h:g})", pad, count=1)
        if "(roundrect_rratio" in pad:
            pad = re.sub(r"\(roundrect_rratio .*?\)", ratio, pad, count=1)
        block = block[:start] + pad + block[end:]
    models = blocks(block, "model")
    ours = dumps(fp, f"${{KIPRJMOD}}/ipc.3dshapes/{fp.name}.step")
    a, b = blocks(ours, "model")[0]
    for i, (start, end) in enumerate(models):
        block = block[:start] + (ours[a:b] if i == len(models) - 1 else "") + block[end:]
    return block


def size(pads):
    """Outside to outside, gap and pad width of the left and right pads."""
    side = [p for p in pads if len(pads) == 2 or p.w > p.h]
    outer = max(p.box[2] for p in side) - min(p.box[0] for p in side)
    return f"{outer:.2f} / {outer - 2 * side[0].w:.2f} / {side[0].h:.2f}"


def main(project, out):
    project, out = Path(project), Path(out)
    source = next(project.glob("*.kicad_pcb"))
    text = source.read_text(encoding="utf-8")
    placed = [(a, b, re.match(r'\(footprint "(?:[^":]*:)?(.*?)"', text[a:b])[1]) for a, b in blocks(text, "footprint")]
    names = [name for *_, name in placed]
    swapped = sorted({n for n in names if n in MAKE}, key=lambda n: (-names.count(n), n))
    print(f"{source.name}: outside / gap / width of the pads in mm\n")
    print(f"{'Footprint':28}{'Used':>5}  {'On the board':22}{'Ours, N':22}Check")
    for name in swapped:
        fits = {d: MAKE[name](d) for d in Density}
        theirs = as_library(next(text[a:b] for a, b, n in placed if n == name))
        match = compare(theirs, fits)
        print(f"{name:28}{names.count(name):5}  {size(read_pads(theirs)):22}"
              f"{size(fits[Density.NOMINAL].pads):22}{match.summary}")
        for line in match.lines:
            print(f"{'':35}{line}")
    print(f"\nSwapped {sum(n in MAKE for n in names)} of {len(names)} footprints.")
    for d in Density:
        folder, board = out / f"{project.name}-{d.value}", text
        shutil.copytree(project, folder, dirs_exist_ok=True)
        for a, b, name in placed:
            if name in MAKE:
                fp = MAKE[name](d)
                fp.name = name
                save(fp, folder / "ipc.pretty", overwrite=True, model=True)
                board = board[:a] + swap(board[a:b], fp) + board[b:]
        (folder / source.name).write_text(board, encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
