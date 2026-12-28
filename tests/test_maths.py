import math
import pytest
from ipc_pretty import Density, Dim, Process, chip, goals_for, gullwing, nolead, solve
from ipc_pretty.solver import gap_from_lead_length, snap


def test_equations_by_hand():
    # 3-4-12-13 numbers make the root sum square exact.
    land = solve(Dim(6, 9), Dim(2, 5), Dim(1, 4), goals_for("gullwing"), Process(4, 12))
    assert land.Z == pytest.approx(6 + 0.70 + 13)
    assert land.G == pytest.approx(5 - 0.70 - 13)
    assert land.X == pytest.approx(1 + 0.06 + 13)


def test_soic8_worked_example():
    # JEDEC MS-012: span 6.0+/-0.2, lead 0.4..1.27, width 0.31..0.51
    p = gullwing(Dim.pm(3.9, .1), Dim(4.8, 5), Dim(.4, 1.27), Dim(.31, .51), 1.27, 0, 4,
                 span_x=Dim.pm(6, .2))
    assert p.exact_x.Z == pytest.approx(5.8 + .7 + math.sqrt(.4**2 + .1**2 + .05**2))
    s_band = math.sqrt(.4**2 + 2 * .87**2)
    s_max = 6 - 1.67 + s_band / 2
    assert p.exact_x.G == pytest.approx(s_max - .7 - math.sqrt(s_band**2 + .0125))


def test_rss_gap_is_narrower_than_worst_case():
    g = gap_from_lead_length(Dim(5.8, 6.2), Dim(.4, 1.27))
    assert 5.8 - 2 * 1.27 < g.min < g.max < 6.2 - 2 * .4


def test_most_density_has_the_largest_pads():
    a = [chip(Dim.pm(2, .1), Dim.pm(1.25, .1), terminal=Dim.pm(.5, .1), density=d).exact_x
         for d in Density]
    assert a[0].Z > a[1].Z > a[2].Z and a[0].X > a[1].X > a[2].X


def test_exposed_pad_trims_heel_not_toe():
    a = dict(body_x=Dim.pm(5, .1), body_y=Dim.pm(5, .1), lead_len=Dim(.3, .5),
             lead_width=Dim(.15, .25), pitch=.4, pins_x=10, pins_y=10)
    free, trimmed = nolead(**a), nolead(**a, ep=(3.8, 3.8))
    assert trimmed.x.G == pytest.approx(4.2) and trimmed.x.Z == free.x.Z
    assert any("trimmed" in w for w in trimmed.warnings)


@pytest.mark.parametrize("v,g,r", [(1.025, .05, 1.05), (-1.025, .05, -1.05), (.3, .05, .3),
                                   (1.234, 0, 1.234)])
def test_snap(v, g, r):
    assert snap(v, g) == pytest.approx(r)


def test_bad_inputs():
    with pytest.raises(ValueError): Dim(2, 1)
    with pytest.raises(ValueError): Dim(1, 2, 3)
    with pytest.raises(ValueError): chip(Dim.exact(2), Dim.exact(1))
    with pytest.raises(ValueError):
        gullwing(Dim.exact(4), Dim.exact(5), Dim.exact(.5), Dim.exact(.4), 1.27, 0, 4)


# Regression points: results that also match KiCad's published footprints.
@pytest.mark.parametrize("make,axis,zgx", [
    (lambda: nolead(Dim.exact(5), Dim.exact(5), Dim(.3, .5), Dim(.17, .25), .4, 10, 10, ep=(3.6, 3.6)),
     "x", (5.70, 4.05, 0.25)),   # QFN-40-1EP_5x5mm_P0.4mm_EP3.6x3.6mm
    (lambda: nolead(Dim.exact(5), Dim.exact(5), Dim(.3, .5), Dim(.17, .25), .4, 10, 10, ep=(3.6, 3.6)),
     "y", (5.70, 4.05, 0.25)),
])
def test_matches_kicad_library(make, axis, zgx):
    land = getattr(make(), axis)
    assert (land.Z, land.G, land.X) == pytest.approx(zgx)
