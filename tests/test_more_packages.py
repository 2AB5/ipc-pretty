import pytest

from ipc_pretty import Density, Dim, MakerPads, can_part, crystal, goals_for, melf_part, molded_part, soic, tab_part
from ipc_pretty.__main__ import main
from ipc_pretty.check import compare
from ipc_pretty.forms import build, defaults
from ipc_pretty.kicad_mod import dumps

MINIMELF = Dim(3.3, 3.7), Dim(1.35, 1.6), Dim(.25, .4)
CAN = Dim(7.0, 7.8), Dim(6.4, 6.8), Dim(6.4, 6.8), Dim(2.5, 2.9), Dim(.55, .75)
C3225 = Dim(3.1, 3.3), Dim(2.4, 2.6), Dim(.8, 1.0), Dim(.7, .9)
SOT563 = dict(body_x=Dim(1.1, 1.3), body_y=Dim(1.5, 1.7), span=Dim(1.5, 1.7), lead_len=Dim(.1, .3),
              lead_width=Dim(.15, .3), pitch=.5, pins=6, style="SOT-563")
POWERPAK = dict(span=Dim(6.05, 6.25), body_x=Dim(6.05, 6.25), body_y=Dim(5.05, 5.25), lead_len=Dim(.38, .71),
                lead_width=Dim(.33, .51), tab_len=Dim(3.99, 4.39), tab_width=Dim(3.9, 4.25), tab_out=0, pitch=1.27,
                pins=4, leads="nolead", style="PowerPAK-SO-8")


def land(fp):
    return fp.pattern.x.Z, fp.pattern.x.G, fp.pattern.x.X


def test_minimelf_by_hand():
    fp = melf_part(*MINIMELF, style="MiniMELF")
    # Z = 3.3 + 2*0.4 + sqrt(0.4^2 + 0.0125) = 4.515; X = 1.35 + 0.1 + sqrt(0.25^2 + 0.0125) = 1.724
    # S = 2.85 +- 0.2264; G = 3.0764 - 0.2 - sqrt(0.4528^2 + 0.0125) = 2.410
    assert land(fp) == (4.5, 2.4, 1.7)
    assert fp.name == "D_MiniMELF" and "IPC name DIOMELF3515N" in fp.description and "cathode" in fp.description
    assert melf_part(*MINIMELF, prefix="R").name == "R_MELF_3.5x1.475mm"
    with pytest.raises(ValueError, match="prefix"):
        melf_part(*MINIMELF, prefix="C")


def test_electrolytic_by_hand():
    fp = can_part(*CAN, can=6.3, height=5.4)
    # Z = 7 + 2*0.5 + sqrt(0.8^2 + 0.0125) = 8.808; X = 0.55 + 0.8 + sqrt(0.2^2 + 0.0125) = 1.579
    # S = 2 +- 0.4899; G = 2.4899 + 0.2 - sqrt(0.9798^2 + 0.0125) = 1.704
    assert land(fp) == (8.8, 1.7, 1.6)
    assert fp.name == "CP_Elec_6.3x5.4mm" and "pad 1 is positive" in fp.description and not fp.warnings
    assert "IPC name CAPAE660X540N" in fp.description


def test_tall_cans_get_larger_pads():
    low, tall, unknown = (can_part(*CAN, height=h) for h in (10, 10.5, None))
    assert tall.pattern.x.Z == pytest.approx(low.pattern.x.Z + .4) and tall.pattern.x.X > low.pattern.x.X
    assert land(unknown) == land(low) and "no height" in unknown.warnings[0]


def test_two_lead_crystal_has_no_polarity():
    fp = can_part(*CAN, prefix="Y", height=4)
    assert fp.name == "Crystal_2Lead_6.6x6.6mm" and "pad 1" not in fp.description
    left = [p for g in fp.graphics if g.layer == "F.SilkS" for p in g.points]
    assert sorted(left) == sorted((-x, y) for x, y in left)
    with pytest.raises(ValueError, match="can must fit"):
        can_part(*CAN, can=9)


def test_crystal_by_hand():
    fp = crystal(*C3225, height=.8)
    # Across x: Z = 3.1 + 0.5 + sqrt(0.2^2 + 0.0125) = 3.829; S = 1.4 +- 0.1732; G = 1.5732 - 0.3640 = 1.209
    # Across y: Z = 2.4 + 0.5 + 0.2291 = 3.129; S = 0.9 +- 0.1732; G = 0.709
    assert (fp.pattern.x.Z, fp.pattern.x.G, fp.pattern.y.Z, fp.pattern.y.G) == (3.85, 1.2, 3.15, .7)
    assert [(p.number, p.x > 0, p.y > 0) for p in fp.pads] == [("1", False, True), ("2", True, True), ("3", True, False),
                                                              ("4", False, False)]
    assert fp.name == "Crystal_3225-4Pin_3.2x2.5mm"
    arrow = next(g for g in fp.graphics if g.filled)
    assert all(x < 0 < y for x, y in arrow.points)


def test_crystal_with_two_pads():
    fp = crystal(Dim(3.1, 3.3), Dim(1.4, 1.6), Dim(.4, .6), Dim(1.2, 1.4), pins=2, prefix="X")
    assert [p.number for p in fp.pads] == ["1", "2"] and fp.pads[0].x == -fp.pads[1].x and not fp.pads[0].y
    assert fp.pads[0].h > 1.4 and fp.name == "Oscillator_3215-2Pin_3.2x1.5mm"
    assert not any(g.filled for g in fp.graphics)


@pytest.mark.parametrize("change, message", [
    (dict(pins=6), "2 or 4"), (dict(prefix="R"), "prefix"), (dict(term_x=Dim(1.6, 1.7)), "too large"),
    (dict(term_y=Dim(1.3, 1.35)), "too large")])
def test_crystal_input_is_checked(change, message):
    with pytest.raises(ValueError, match=message):
        crystal(**{**dict(zip(("body_x", "body_y", "term_x", "term_y"), C3225)), **change})


def test_crystal_setback_and_maker_pads():
    assert crystal(*C3225, setback=Dim(.1, .1)).pattern.x.Z == pytest.approx(crystal(*C3225).pattern.x.Z - .2)
    fp = crystal(*C3225, maker=MakerPads(gap=.8, length=1.4, width=1.2, gap_y=.5))
    assert [(round(p.x, 6), round(p.y, 6), p.w, p.h) for p in fp.pads[:2]] == [(-1.1, .85, 1.4, 1.2), (1.1, .85, 1.4, 1.2)]


def test_check_a_crystal():
    levels = {d: crystal(*C3225, density=d) for d in Density}
    assert compare(dumps(levels[Density.NOMINAL]), levels).ok
    assert compare(dumps(levels[Density.LEAST]), levels).ok
    large = crystal(*C3225, maker=MakerPads(gap=1.2, length=1.8, width=1.25, gap_y=.7))
    result = compare(dumps(large), levels)
    assert not result.ok and "outer edge, left and right, 0.38 mm beyond Most" in " ".join(result.lines)


def test_flat_leads():
    fp = soic(**SOT563, leads="flat", height=.6)
    # Z = 1.5 + 0.4 + sqrt(0.2^2 + 0.0125) = 2.129; X = 0.15 + sqrt(0.15^2 + 0.0125) = 0.337
    assert (fp.pattern.x.Z, fp.pattern.x.X) == (2.15, .35)
    assert fp.pattern.goals == goals_for("flat") and "IPC name SOTFL50P160X60-6N" in fp.description
    diode = molded_part(Dim(3.3, 3.7), Dim(2.6, 2.8), Dim(1.7, 1.9), Dim(.35, .85), Dim(.8, 1.05), leads="flat",
                        style="SOD-123F", height=1.15)
    assert "IPC name SODFL3518X115N" in diode.description


def test_powerpak():
    fp = tab_part(**POWERPAK)
    assert fp.pattern.goals == goals_for("nolead") and fp.name == "PowerPAK-SO-8-4_TabPin5"
    assert fp.pattern.x.Z == 6.9 and fp.pattern.x.X == .45       # 6.05 + 0.6 + 0.229, 0.33 - 0.08 + 0.212
    with pytest.raises(ValueError, match="overall length"):
        tab_part(**{**POWERPAK, "leads": "gullwing"})


@pytest.mark.parametrize("family, change", [("soic", dict(leads="flat", body_x_min=5.4, body_x_max=5.6)),
                                            ("molded", dict(leads="flat")), ("can", dict(prefix="Y")),
                                            ("crystal", dict(pins=2)), ("melf", dict(prefix="R"))])
def test_options_reach_the_model(family, change):
    fp = build(family, {**defaults(family), **change})
    low = min(p[2] for s in fp.solids() if hasattr(s, "points") for p in s.points)
    assert low == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("args, name", [
    ("melf --length 3.3:3.7 --diameter 1.35:1.6 --terminal 0.25:0.4 --style MiniMELF", "D_MiniMELF"),
    ("can --span 7:7.8 --body 6.4:6.8 --lead-len 2.5:2.9 --lead-width 0.55:0.75 --can 6.3 --height 5.4", "CP_Elec_6.3x5.4mm"),
    ("crystal --body 3.1:3.3 --body-y 2.4:2.6 --terminal 0.8:1 --terminal-y 0.7:0.9", "Crystal_3225-4Pin_3.2x2.5mm"),
    ("soic --body 1.1:1.3 --body-y 1.5:1.7 --span 1.5:1.7 --lead-len 0.1:0.3 --lead-width 0.15:0.3 --pitch 0.5 "
     "--total-pins 6 --style SOT-563 --flat-leads", "SOT-563-6_1.2x1.6mm_P0.5mm"),
    ("tab --span 6.05:6.25 --body 6.05:6.25 --body-y 5.05:5.25 --lead-len 0.38:0.71 --lead-width 0.33:0.51 --tab-len "
     "3.99:4.39 --tab-width 3.9:4.25 --tab-out 0 --pitch 1.27 --leads 4 --no-lead --style P", "P-4_TabPin5")])
def test_command_line(args, name, tmp_path):
    assert main([*args.split(), "--out", str(tmp_path / "a.pretty"), "--model"]) == 0
    assert (tmp_path / "a.pretty" / f"{name}.kicad_mod").exists() and (tmp_path / "a.3dshapes" / f"{name}.step").exists()
