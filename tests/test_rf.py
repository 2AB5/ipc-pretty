import math

import pytest

from ipc_pretty import Density, Dim, compare, dumps
from ipc_pretty.rf import LIGHT, board_connector, edge_connector, shield, via_fence


def test_edge_connector_follows_the_layout():
    fp = edge_connector(1.5, 7, 10, 5.08)
    signal, *ground = [q for q in fp.pads if "F.Mask" in q.layers]
    assert signal.box == pytest.approx((-5.08, -.75, 0, .75)) and signal.number == "1"
    assert [q.box for q in ground] == [pytest.approx((-5.08, -5, 0, -3.5)), pytest.approx((-5.08, 3.5, 0, 5))]
    assert sum("B.Mask" in q.layers for q in fp.pads) == 2 and sum(bool(q.drill) for q in fp.pads) == 6
    assert "beta" in fp.warnings[-1] and "beta" in fp.description
    assert all(q.box[2] <= -.3 + 1e-9 for q in edge_connector(1.5, 7, 10, 5.08, edge=.3).pads)
    with pytest.raises(ValueError, match="outside the signal"):
        edge_connector(1.5, 7, 6, 5)


SMA = dict(pin=Dim(1.22, 1.32), leg=Dim(.97, 1.07), spacing=5.08)


def test_board_connector_has_a_pin_and_four_legs():
    fp = board_connector(**SMA)
    pin, *legs = fp.pads
    assert (pin.number, pin.x, pin.y, pin.drill, pin.w) == ("1", 0, 0, 1.55, 2.15)  # 1.32 + 0.20, up to 0.05, + 0.60
    assert {(q.x, q.y) for q in legs} == {(a, b) for a in (-2.54, 2.54) for b in (-2.54, 2.54)}
    assert {(q.number, q.drill, q.w) for q in legs} == {("2", 1.75, 2.35)}  # 1.07 x 1.414 + 0.20
    assert fp.mount == "through_hole" and "IPC-7351 has no rules" in fp.warnings[-1]


def test_board_connector_takes_the_makers_holes():
    fp = board_connector(**SMA, pin_hole=1.5, leg_hole=1.7)  # Wurth 60312002641503
    assert [q.drill for q in fp.pads] == [1.5, 1.7, 1.7, 1.7, 1.7] and "from the datasheet" in fp.description
    assert any("leg hole is smaller" in w for w in board_connector(**SMA, leg_hole=1.4).warnings)
    assert board_connector(**SMA, angled=True).courtyard[0] > 20
    with pytest.raises(ValueError, match="touch"):
        board_connector(**{**SMA, "spacing": 2.54})
    levels = {d: board_connector(**SMA, density=d) for d in Density}
    assert compare(dumps(fp), levels).ok


@pytest.mark.parametrize("segment, pads", [(4, 16), (0, 4)])
def test_shield_pads_are_centred_on_the_wall(segment, pads):
    fp = shield(20, 15, 1, segment=segment)
    assert len(fp.pads) == pads and {q.number for q in fp.pads} == {"1"}
    assert max(q.box[2] for q in fp.pads) == pytest.approx(10 - .1 + .5)
    assert max(q.box[3] for q in fp.pads) == pytest.approx(7.5 - .1 + .5)
    boxes = [q.box for q in fp.pads]
    gaps = [math.hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))
            for i, a in enumerate(boxes) for b in boxes[:i]]
    assert min(gaps) == pytest.approx(1 if segment else 0, abs=1e-6)


@pytest.mark.parametrize("options", [{}, {"left": 1}, {"left": 2, "right": 1, "rows": 2}, {"shape": "round", "right": 1}])
def test_fence_follows_the_wavelength(options):
    fp = via_fence(10, 8, 6, **options)
    limit = LIGHT / 6 / math.sqrt(4.3) / 20  # 299.79 / 6 / 2.0736 / 20 = 1.205 mm
    assert limit == pytest.approx(1.205, abs=.001)
    for q in fp.pads:
        x, y = abs(q.x), abs(q.y)
        assert (math.hypot(x, y) if options.get("shape") else max(x / 5, y / 4) * 5) >= 5 + 1e-6
    if options.get("rows") != 2:
        at = [(q.x, q.y) for q in fp.pads]
        wide = max(options.get("left", 0), options.get("right", 0)) + .6
        for a in at:
            nearest = sorted(math.dist(a, b) for b in at if b != a)[:2]
            assert nearest[0] <= limit and nearest[1] <= max(limit, wide) + 1e-3
    for side, sign in (("left", -1), ("right", 1)):
        if options.get(side):
            edge = min(abs(q.y) - q.h / 2 for q in fp.pads if q.x * sign > 4.5 and abs(q.y) < 3)
            assert edge == pytest.approx(options[side] / 2, abs=1e-3)


def test_fence_explains_what_does_not_fit():
    with pytest.raises(ValueError, match="60 GHz"):
        via_fence(10, 8, 60)
