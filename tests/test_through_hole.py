import math

import pytest

from ipc_pretty import Density, Dim, MakerPads
from ipc_pretty.__main__ import main
from ipc_pretty.check import compare
from ipc_pretty.footprint import Arc
from ipc_pretty.forms import THROUGH_HOLE, build, defaults
from ipc_pretty.kicad_mod import dumps
from ipc_pretty.through_hole import axial, dual, header, metal_can, mounting_hole, pin_grid, radial, transistor

DIP = Dim(6.1, 6.6), Dim(9.02, 9.9), Dim(.36, .56), Dim(.2, .36), 2.54, 8
PIN = Dim(.61, .67)
ROUND = Dim(4.8, 5.2), Dim(.45, .55), 2
TO220 = Dim(9.9, 10.4), Dim(4.3, 4.6), Dim(.7, .95), Dim(.45, .6), 2.54


def spots(fp):
    return [(q.number, q.x, q.y) for q in fp.pads]


@pytest.mark.parametrize("density, hole, pad", [("M", .8, 1.5), ("N", .75, 1.35), ("L", .7, 1.2)])
def test_hole_and_pad_by_hand(density, hole, pad):
    # Largest lead 0.55 mm: hole + 0.25, 0.20 or 0.15; pad + 2 x 0.05 ring and 0.6, 0.5 or 0.4 for the board maker.
    q = radial(Dim(9.8, 10.2), Dim(.45, .55), 5, density=density).pads[0]
    assert (q.drill, q.w, q.h) == (hole, pad, pad)


def test_flat_leads_count_by_their_diagonal():
    # sqrt(0.56^2 + 0.36^2) = 0.666; 0.666 + 0.20 = 0.866, rounded up to 0.90
    assert dual(*DIP).pads[0].drill == .9
    # sqrt(2) x 0.67 = 0.948; + 0.20 = 1.148, rounded up to 1.15
    assert header(PIN, 2.54, 3).pads[0].drill == 1.15 and header(PIN, 2.54, 3, round_pins=True).pads[0].drill == .9


def test_dip_is_numbered_around_from_the_origin():
    fp = dual(*DIP)
    assert spots(fp) == [("1", 0, 0), ("2", 0, 2.54), ("3", 0, 5.08), ("4", 0, 7.62), ("5", 7.62, 7.62), ("6", 7.62, 5.08),
                         ("7", 7.62, 2.54), ("8", 7.62, 0)]
    assert fp.name == "DIP-8_W7.62mm" and fp.mount == "through_hole" and not fp.warnings
    assert fp.pads[0].corner_ratio < .5 and all(q.corner_ratio == .5 for q in fp.pads[1:])


def test_sip_and_oscillator():
    assert spots(dual(Dim(3, 3.3), Dim(20, 22), *DIP[2:], rows=1))[-1] == ("8", 0, 17.78)
    can = dual(Dim(12.6, 13), Dim(20.4, 20.8), Dim(.4, .5), Dim(.4, .5), 2.54, 14, omit=(*range(2, 7), *range(9, 14)),
               style="Oscillator")
    assert spots(can) == [("1", 0, 0), ("7", 0, 15.24), ("8", 7.62, 15.24), ("14", 7.62, 0)]
    renumbered = dual(*DIP, omit=(3,), keep_numbers=False)
    assert [q.number for q in renumbered.pads] == list("1234567")


@pytest.mark.parametrize("kind, numbers, second", [("PinHeader", "across", (2.54, 0)), ("PinSocket", "across", (-2.54, 0)),
                                                   ("PinHeader", "along", (0, 2.54)), ("PinHeader", "around", (0, 2.54))])
def test_header_numbering(kind, numbers, second):
    fp = header(PIN, 2.54, 3, 2, kind=kind, numbers=numbers)
    assert (fp.pads[1].x, fp.pads[1].y) == second
    last = {"across": (fp.pads[1].x, 5.08), "along": (2.54, 5.08), "around": (2.54, 0)}[numbers]
    assert (fp.pads[5].x, fp.pads[5].y) == last


def test_angled_header_and_socket_point_away_from_the_pins():
    pins, socket = (header(PIN, 2.54, 3, 2, kind=k, angled=True) for k in ("PinHeader", "PinSocket"))
    assert pins.center[0] > 2.54 and socket.center[0] < -2.54
    # Last row at 2.54, plastic from 4.04 to 6.58, pins to 12.58.
    assert max(x for g in pins.graphics if g.layer == "F.Fab" for x, _ in g.points) == pytest.approx(12.58)


def test_axial_spacing_leaves_room_for_the_bends():
    # 6.6 + 2 x (0.8 straight + 0.65 radius + 0.325) = 10.15, so the next 2.54 mm step is 10.16
    fp = axial(Dim(6, 6.6), Dim(2.2, 2.5), Dim(.55, .65))
    assert fp.pads[1].x == 10.16 and not fp.warnings
    assert "tight bends" in axial(Dim(6, 6.6), Dim(2.2, 2.5), Dim(.55, .65), pitch=7.62).warnings[0]
    diode = axial(Dim(4.1, 5.2), Dim(2, 2.7), Dim(.7, .86), prefix="D", style="DO-41")
    assert "pad 1 is the cathode" in diode.description and diode.name.startswith("D_DO-41_P")


def test_two_lead_parts_without_polarity_have_two_round_pads():
    assert radial(*ROUND, prefix="C").pads[0].corner_ratio == .5 and radial(*ROUND).pads[0].corner_ratio < .5


def test_offset_leads():
    fp = radial(Dim(7, 7.5), Dim(.55, .65), 5, body_y=Dim(2.3, 2.7), shape="oval", prefix="C", offset=1.5)
    assert spots(fp) == [("1", 0, 0), ("2", 5, 1.5)] and fp.center == pytest.approx((2.5, .75), abs=.03)


def test_pads_get_narrower_at_a_small_pitch():
    fp = transistor(Dim(4.45, 5.2), Dim(3.2, 4.2), Dim(.38, .48), Dim(.36, .45), 1.27, mount="round", style="TO-92")
    q = fp.pads[0]
    assert q.w < q.h and 1.27 - q.w >= .15 - 1e-9 and (q.w - q.drill) / 2 >= .1
    assert "copper around the holes" in fp.warnings[0]
    with pytest.raises(ValueError, match="overlap|touch"):
        header(PIN, 1.0, 4)


def test_to220_matches_its_drawing():
    lying = transistor(*TO220, mount="horizontal", tab_hole=3.6)
    screw = lying.pads[-1]
    assert (screw.number, screw.plated, screw.x, screw.y) == ("", False, 2.54, pytest.approx(-3.8 - 15.65 + 2.8))
    assert '(pad "" np_thru_hole circle' in dumps(lying)
    standing = transistor(*TO220, back=3.15)
    ys = [y for g in standing.graphics if g.layer == "F.Fab" for _, y in g.points]
    assert (min(ys), max(ys)) == (-3.15, pytest.approx(1.3))


def test_round_can_runs_anticlockwise():
    fp = metal_can(Dim(8.5, 9.4), Dim(.41, .53), 5.08, 3)
    assert spots(fp) == [("1", 0, 0), ("2", 2.54, 2.54), ("3", 5.08, 0)]
    eight = metal_can(Dim(8.5, 9.4), Dim(.41, .53), 5.84, 8).pads
    assert (eight[1].x, eight[1].y) == pytest.approx((.855248, 2.064752))


def test_pga_and_mounting_hole():
    fp = pin_grid(Dim(33, 34), Dim(33, 34), Dim(.42, .5), 2.54, 13, 13, omit=("D4-K10",))
    assert len(fp.pads) == 120 and fp.pads[0].number == "A1" and (fp.pads[-1].number, fp.pads[-1].x) == ("N13", 30.48)
    bare, plated = mounting_hole(3.2, head=6), mounting_hole(3.2, pad=6.4, vias=8)
    assert not bare.pads[0].plated and bare.pads[0].w == 3.2 and bare.courtyard == (6.5, 6.5)
    assert len(plated.pads) == 9 and all(math.hypot(q.x, q.y) == pytest.approx(2.4) for q in plated.pads[1:])
    assert "exclude_from_bom" in dumps(bare) and plated.solids is None
    with pytest.raises(ValueError, match="vias"):
        mounting_hole(3.2, pad=6.4, vias=40)


@pytest.mark.parametrize("family", [*THROUGH_HOLE, "jack"])
def test_silkscreen_stays_off_the_pads(family):
    fp = build(family, defaults(family))
    for g in fp.graphics:
        if g.layer != "F.SilkS" or getattr(g, "filled", False):
            continue
        if isinstance(g, Arc):
            points = [g.at(g.start + (g.end - g.start) * k / 90) for k in range(91)]
        else:
            (a, b), (c, d) = g.points
            points = [(a + (c - a) * k / 50, b + (d - b) * k / 50) for k in range(51)]
        for x, y in points:
            for q in fp.pads:
                x0, y0, x1, y1 = q.box
                assert math.hypot(max(x0 - x, x - x1, 0), max(y0 - y, y - y1, 0)) >= .2 + g.width / 2 - .02


def test_maker_holes_are_used_as_they_are():
    fp = dual(*DIP, maker=MakerPads(hole=.8, width=1.6))
    assert (fp.pads[3].drill, fp.pads[3].w) == (.8, 1.6) and "from the datasheet" in fp.description
    with pytest.raises(ValueError, match="larger than the hole"):
        dual(*DIP, maker=MakerPads(hole=.8, width=.8))


def test_check_a_footprint_with_holes():
    levels = {d: dual(*DIP, density=d) for d in Density}
    assert compare(dumps(levels[Density.NOMINAL]), levels).summary == "All 8 pads are within the IPC hole and pad rules"
    small = compare(dumps(dual(*DIP, maker=MakerPads(hole=.6, width=1.0))), levels)
    assert "hole 0.6 mm instead of 0.85 to 0.95 mm" in small.lines[0]
    with pytest.raises(ValueError, match="no through-hole pads"):
        compare(dumps(build("soic", defaults("soic"))), levels)


@pytest.mark.parametrize("args, name", [
    ("dip --body-x 6.1:6.6 --body-y 9:9.9 --lead-width 0.36:0.56 --lead-thick 0.2:0.36 --pins 8", "DIP-8_W7.62mm"),
    ("header --lead-width 0.61:0.67 --rows 1 --pins 4 --angle angled", "PinHeader_1x04_P2.54mm_Horizontal"),
    ("radial --body-x 4.8:5.2 --body-y 1 --lead-width 0.5 --prefix LED --pitch 2.54", "LED_D5mm_P2.54mm"),
    ("dip --body-x 6.1:6.6 --body-y 9:9.9 --lead-width 0.36:0.56 --lead-thick 0.2:0.36 --density L --no-keep-numbers --omit 3",
     "DIP-7_W7.62mm_L")])
def test_command_line(args, name, tmp_path):
    assert main([*args.split(), "--out", str(tmp_path / "a.pretty"), "--model"]) == 0
    assert (tmp_path / "a.pretty" / f"{name}.kicad_mod").exists() and (tmp_path / "a.3dshapes" / f"{name}.step").exists()


def test_mounting_hole_from_the_command_line(tmp_path):
    assert main(["hole", "--pad", "0", "--vias", "0", "--model", "--out", str(tmp_path / "a.pretty")]) == 0
    assert [p.name for p in tmp_path.rglob("*.*") if p.is_file()] == ["MountingHole_3.2mm_M3.kicad_mod"]


@pytest.mark.parametrize("density", "MNL")
@pytest.mark.parametrize("pitch", [1.27, 1.6, 2.0, 2.54])
def test_pads_in_a_slanted_row_keep_their_distance(pitch, density):
    fp = transistor(Dim(4.45, 5.2), Dim(3.2, 4.2), Dim(.38, .48), Dim(.36, .45), pitch, mount="round", stagger=1.27,
                    density=density)

    def outline(q):
        """Points on the edge of the pad, with its rounded corners."""
        r = q.corner_ratio * min(q.w, q.h)
        for k in range(360):
            c, s = math.cos(math.radians(k)), math.sin(math.radians(k))
            yield q.x + math.copysign(q.w / 2 - r, c) + r * c, q.y + math.copysign(q.h / 2 - r, s) + r * s
    a, b, c = (list(outline(q)) for q in fp.pads)
    assert min(math.dist(u, v) for one, two in ((a, b), (b, c)) for u in one for v in two) >= .15 - 2e-3 or fp.warnings
    assert min(math.dist(u, v) for one, two in ((a, b), (b, c)) for u in one for v in two) >= .11
