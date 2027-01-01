"""Real parts, checked against the makers' printed land patterns (see tools/compare_vendor.py)."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compare_vendor import land, rows
from ipc_pretty import Density

ROWS = [pytest.param(*r, id=r[1].split()[0]) for r in rows()]


@pytest.mark.parametrize("maker,drawing,inputs,ref,fits", ROWS)
def test_pad_reaches_past_the_largest_part(maker, drawing, inputs, ref, fits):
    if "setback" in inputs:
        pytest.skip("these terminals end inside the body")
    span = inputs.get("span") or inputs.get("span_x") or inputs.get("length") or inputs["body_x"]
    for fp in fits.values():
        assert fp.pattern.x.Z > span.max


@pytest.mark.parametrize("maker,drawing,inputs,ref,fits", [r for r in ROWS if r.values[0] == "TI" and "span" in "".join(r.values[2])
                                                           and r.values[1].split()[0] not in ("PK", "FN0044A")])
def test_ti_gullwing_toe_and_width_agree(maker, drawing, inputs, ref, fits):
    pad = land(drawing, fits[Density.NOMINAL])
    assert pad.Z == pytest.approx(ref[0], abs=.051) and pad.X == pytest.approx(ref[2], abs=.051)


@pytest.mark.parametrize("maker,drawing,inputs,ref,fits", [r for r in ROWS if not {"span", "span_x", "setback", "length"} & r.values[2].keys()])
def test_nolead_width_agrees_and_least_is_closest(maker, drawing, inputs, ref, fits):
    assert fits[Density.NOMINAL].pattern.x.X == pytest.approx(ref[2], abs=.051)
    assert min(fits, key=lambda d: abs(fits[d].pattern.x.Z - ref[0])) is Density.LEAST
