import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from example_board import MAKE, as_library, blocks, main, swap
from ipc_pretty import Density, compare, read_pads

NAME = "SOIC-8_3.9x4.9mm_P1.27mm"


def placed(fp, layer, turn):
    """A footprint as KiCad writes it on a board: pads turned with the part, and mirrored on the back."""
    flip = -1 if layer == "B.Cu" else 1
    pads = "\n".join(f'(pad "{p.number}" smd roundrect (at {p.x} {flip * p.y} {turn}) (size {p.w} {p.h}) '
                     f'(layers "{layer}") (roundrect_rratio 0.2) (net {p.number} "a (b)"))' for p in fp.pads)
    return f'(footprint "Package_SO:{NAME}" (layer "{layer}") (at 50 60 {turn}) {pads} (model "old.step" (offset (xyz 1 0 0))))'


@pytest.mark.parametrize("layer", ["F.Cu", "B.Cu"])
@pytest.mark.parametrize("turn", [0, 90, -135])
def test_swap_on_both_sides_and_turned(layer, turn):
    small, large = MAKE[NAME](Density.LEAST), MAKE[NAME](Density.MOST)
    block = swap(placed(small, layer, turn), large)
    assert [(p.number, p.x, p.y, p.w, p.h) for p in read_pads(as_library(block))] == [
        (p.number, pytest.approx(p.x), pytest.approx(p.y), pytest.approx(p.w), pytest.approx(p.h)) for p in large.pads]
    assert "(at 50 60 " in block and block.count('"a (b)"') == 8
    assert "old.step" not in block and "ipc.3dshapes" in block


def test_blocks_skip_brackets_in_text():
    text = '(a (pad "(" (x)) (padding) (pad ")"))'
    assert [text[a:b] for a, b in blocks(text, "pad")] == ['(pad ")")', '(pad "(" (x))']


def test_writes_a_board_for_each_density(tmp_path, capsys):
    project = tmp_path / "demo"
    project.mkdir()
    old = placed(MAKE[NAME](Density.NOMINAL), "F.Cu", 90)
    (project / "demo.kicad_pro").write_text("{}")
    (project / "demo.kicad_pcb").write_text(f'(kicad_pcb {old} (footprint "x:Hole" (layer "F.Cu") (at 1 1)))')
    main(project, tmp_path)
    report = capsys.readouterr().out
    assert "All 8 pads are within" in report and "Swapped 1 of 2 footprints" in report
    for d in Density:
        folder = tmp_path / f"demo-{d.value}"
        block = (folder / "demo.kicad_pcb").read_text()
        a, b = blocks(block, "footprint")[-1]
        assert compare(as_library(block[a:b]), {e: MAKE[NAME](d) for e in Density}).ok
        assert (folder / "ipc.3dshapes" / f"{NAME}.step").exists() and "x:Hole" in block
