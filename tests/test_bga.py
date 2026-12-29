import pytest

from ipc_pretty import Density, Dim, MakerPads, Rules, bga, dumps
from ipc_pretty.families import ball_land
from ipc_pretty.footprint import ball_row

BGA = dict(body_x=Dim(9.9, 10.1), body_y=Dim(9.9, 10.1), ball=Dim(.45, .55), pitch=.8, columns=12, rows=12)


def test_ball_lands():
    # IPC-7351B, collapsing balls
    table = {.75: .55, .65: .50, .60: .45, .55: .40, .50: .40, .45: .35, .40: .30, .35: .30, .30: .25, .25: .20,
             .20: .17, .17: .15, .15: .13}
    assert {ball: ball_land(ball) for ball in table} == table
    assert ball_land(.76) == .55 and ball_land(.62) == .45 and ball_land(.22) == .19


def test_ball_rows():
    assert "".join(map(ball_row, range(20))) == "ABCDEFGHJKLMNPRTUVWY"
    assert [ball_row(i) for i in (20, 21, 39, 40)] == ["AA", "AB", "AY", "BA"]


def test_bga():
    fp = bga(**BGA, height=1.7)
    pads = {p.number: p for p in fp.pads}
    assert len(pads) == 144 and (pads["A1"].x, pads["A1"].y) == (-4.4, -4.4)
    assert (pads["A12"].x, pads["A12"].y) == (4.4, -4.4) and (pads["M1"].x, pads["M1"].y) == (-4.4, 4.4)
    assert {(p.w, p.h) for p in fp.pads} == {(.4, .4)} and dumps(fp).count("smd circle") == 144
    assert fp.name == "BGA-144_10x10mm_Layout12x12_P0.8mm" and fp.courtyard == (12.1, 12.1)
    assert "IPC name BGA144C80P12X12_1000X1000X170N" in fp.description
    assert [bga(**BGA, density=d).courtyard[0] for d in Density] == [14.1, 12.1, 11.1]


def test_bga_empty_positions():
    fp = bga(**BGA, omit=("a1", "E5-H8", "H8-E5"))
    names = {p.number for p in fp.pads}
    assert len(names) == 144 - 17 and not names & {"A1", "E5", "F6", "H8"} and {"D4", "J9", "E4"} <= names
    assert fp.name.startswith("BGA-127_")
    for bad in ("I1", "A13", "A1-B2-C3", "5"):
        with pytest.raises(ValueError, match="omitted balls"):
            bga(**BGA, omit=(bad,))


def test_bga_limits():
    with pytest.raises(ValueError, match="do not fit"):
        bga(**{**BGA, "columns": 14})
    with pytest.raises(ValueError, match="touch"):
        bga(**BGA, maker=MakerPads(width=.8))
    with pytest.raises(ValueError, match="every ball"):
        bga(**BGA, omit=("A1-M12",))
    assert bga(**BGA, maker=MakerPads(width=.7)).warnings == ["only 0.100 mm between pads"]
    assert bga(**BGA, rules=Rules(courtyard=.2)).courtyard == (10.5, 10.5)


def test_staggered_bga():
    # the positions of KiCad's Fujitsu WLP-15
    fp = bga(Dim(2.18, 2.38), Dim(2.99, 3.19), Dim(.25, .3), .4, 3, 5, pitch_y=.3, stagger="A1")
    assert {p.number: (p.x, p.y) for p in fp.pads} == {
        "A1": (-.4, -.6), "A3": (.4, -.6), "B2": (0, -.3), "C1": (-.4, 0), "C3": (.4, 0), "D2": (0, .3),
        "E1": (-.4, .6), "E3": (.4, .6)}
    assert fp.name == "BGA-8_2.28x3.09mm_Layout3x5_P0.4x0.3mm_Stagger" and not fp.warnings
    other = bga(Dim.exact(3), Dim.exact(3), Dim.exact(.3), .5, 3, 3, stagger="A2")
    assert [p.number for p in other.pads] == ["A2", "B1", "B3", "C2"]
