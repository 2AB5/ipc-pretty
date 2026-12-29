import pytest

from ipc_pretty import Density, Dim, MakerPads, Vias, tab_part

SOT223 = dict(span=Dim(6.7, 7.3), body_x=Dim(3.3, 3.7), body_y=Dim(6.3, 6.7), lead_len=Dim(.75, 1.15),
              lead_width=Dim(.6, .8), tab_len=Dim(.75, 1.15), tab_width=Dim(2.9, 3.1), tab_out=1.75, pitch=2.3, pins=3,
              style="SOT-223")
DPAK = dict(span=Dim(9.4, 10.41), body_x=Dim(5.97, 6.22), body_y=Dim(6.35, 6.73), lead_len=Dim(1.4, 1.78),
            lead_width=Dim(.64, .89), tab_len=Dim(5.21, 5.72), tab_width=Dim(4.95, 5.46), tab_out=1.08, pitch=2.29,
            pins=3, omit=(2,))
SOT89 = dict(span=Dim(3.94, 4.25), body_x=Dim(2.4, 2.6), body_y=Dim(4.4, 4.6), lead_len=Dim(.8, 1.2),
             lead_width=Dim(.36, .56), tab_len=Dim(2, 3.1), tab_width=Dim(1.4, 1.8), tab_out=.6, pitch=1.5, pins=3,
             joined=2, style="SOT-89")


def copper(fp):
    return [p for p in fp.pads if "F.Cu" in p.layers and not p.drill]


def test_sot223_by_hand():
    fp = tab_part(**SOT223)
    x, tab = fp.pattern.x, fp.pattern.tab
    # Z = 6.7 + 2*0.35 + sqrt(0.6^2 + 0.1^2 + 0.05^2) = 8.0104
    # X = 0.6 + 2*0.03 + sqrt(0.2^2 + 0.0125) = 0.8891 and 2.9 + 0.06 + 0.2291 = 3.1891
    # S = 4.4 to 5.8, narrowed to 5.1 +- 0.4123; G = 5.5123 - 0.7 - sqrt(0.8246^2 + 0.0125) = 3.9801
    assert (x.Z, x.G, x.X) == (8.0, 4.0, .9)
    assert (tab.Z, tab.G, tab.X) == (8.0, 4.0, 3.2)
    assert fp.name == "SOT-223-3_TabPin4" and [p.number for p in fp.pads] == ["1", "2", "3", "4"]
    assert "F.Paste" in fp.pads[-1].layers


def test_dpak():
    fp = tab_part(**DPAK, height=2.39)
    one, three, tab = copper(fp)
    assert (one.number, three.number, tab.number) == ("1", "3", "2") and fp.name == "TO-252-2_TabPin2"
    assert -one.box[0] == pytest.approx(tab.box[2])                 # origin halfway along the span
    assert one.y == -2.29 and three.y == 2.29 and tab.y == 0
    paste = [p for p in fp.pads if p.layers == ("F.Paste",)]
    assert sum(p.w * p.h for p in paste) == pytest.approx(.65 * tab.w * tab.h, rel=.03)
    for p in paste:
        assert tab.box[0] < p.box[0] and p.box[2] < tab.box[2]
    assert "IPC name TO229P991X239-3N" in fp.description
    body = next(g for g in fp.graphics if g.layer == "F.Fab")
    right = max(x for x, _ in body.points)
    assert right == pytest.approx(9.905 / 2 - 1.08, abs=1e-3)       # the tab sticks out of the body


def test_tab_number_vias_and_density():
    assert tab_part(**SOT223, tab_number=2).pads[-1].number == "2"
    assert tab_part(**DPAK, tab_number=4).name == "TO-252-2_TabPin4"
    fp = tab_part(**DPAK, vias=Vias(4, 3))
    tab = copper(fp)[2]
    holes = [p for p in fp.pads if p.drill]
    assert len(holes) == 12 and all(tab.box[0] <= p.box[0] and p.box[2] <= tab.box[2] for p in holes)
    assert any(p.layers == ("B.Cu",) and p.x == tab.x for p in fp.pads)
    m, n, l = (tab_part(**DPAK, density=d).pattern for d in Density)
    assert m.x.Z > n.x.Z > l.x.Z and m.tab.length > n.tab.length > l.tab.length


def test_tab_pads_from_the_datasheet():
    maker = MakerPads(gap=1.3, length=2.2, width=1.2, tab_length=6.4, tab_width=5.8)
    one, _, tab = copper(tab_part(**DPAK, maker=maker))
    assert (one.w, one.h, tab.w, tab.h) == (2.2, 1.2, 6.4, 5.8)
    assert tab.box[0] - one.box[2] == pytest.approx(1.3)
    with pytest.raises(ValueError, match="leads and the tab"):
        tab_part(**DPAK, maker=MakerPads(gap=1, length=1, width=1))


@pytest.mark.parametrize("changes, message", [
    (dict(tab_out=4), "overall length"), (dict(omit=(4,)), "between 1 and 3"), (dict(omit=(1, 2, 3)), "at least one"),
    (dict(tab_len=Dim(8, 8.5)), "share copper"), (dict(pitch=4), "do not fit"), (dict(tab_number=-1), "negative")])
def test_bad_tab_input(changes, message):
    with pytest.raises(ValueError, match=message):
        tab_part(**{**DPAK, **changes})


def test_sot89_middle_lead_reaches_the_tab():
    fp = tab_part(**SOT89)
    lead, tab = [p for p in fp.pads if p.number == "2"]
    assert lead.box[2] > tab.box[0] and fp.name == "SOT-89-3_TabPin2" and not fp.warnings
    for other in (p for p in fp.pads if p.number in "13"):
        assert abs(other.y) - other.h / 2 - tab.h / 2 >= .15
    with pytest.raises(ValueError, match="joined"):
        tab_part(**{**SOT89, "joined": 4})
    with pytest.raises(ValueError, match="share copper"):
        tab_part(**{**SOT89, "tab_width": Dim(2.6, 3)})
