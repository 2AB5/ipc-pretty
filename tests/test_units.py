"""The same part in mm, mil and inch, and in every output, has to be the same size."""
import random
import re

import pytest

pytest.importorskip("tkinter")

from ipc_pretty import gui  # noqa: E402
from ipc_pretty.forms import FAMILIES, build, defaults  # noqa: E402
from ipc_pretty.kicad_mod import dumps  # noqa: E402

SIZE = {"mm": 1, "mil": .0254, "inch": 25.4}


@pytest.fixture(scope="module")
def app(root):
    window = gui.App(root)
    yield window
    window.destroy()


def use(app, unit):
    app.unit.set(unit)
    app.switch_unit()


@pytest.mark.parametrize("family", FAMILIES)
def test_changing_the_unit_keeps_the_footprint(app, family):
    use(app, "mm")
    app.load(family)
    first = dumps(app.footprint)
    for unit in ("mil", "inch", "mm", "inch", "mil", "mm"):
        use(app, unit)
        assert dumps(app.footprint) == first, unit


@pytest.mark.parametrize("unit", SIZE)
@pytest.mark.parametrize("family", FAMILIES)
def test_typing_in_any_unit_gives_the_library_footprint(app, family, unit):
    """Type every size of the example in this unit, and compare with the library, which only knows mm."""
    use(app, unit)
    app.load(family)
    values = defaults(family)
    for p in FAMILIES[family][1]:
        key = p["key"]
        if p["kind"] == "DISTANCE":
            app.vars[key].set(f"{values[key] / SIZE[unit]:.10f}")
        elif p["kind"] in ("INTEGER", "REAL"):
            app.vars[key].set(f"{values[key]:g}")
    app.refresh()
    assert app.footprint and dumps(app.footprint) == dumps(build(family, values))
    use(app, "mm")


@pytest.mark.parametrize("unit, typed", [("mm", "2.54"), ("mil", "100"), ("inch", "0.1"), ("inch", "0,1")])
def test_a_tenth_of_an_inch(app, unit, typed):
    use(app, unit)
    app.load("header")
    app.vars["pitch"].set(typed)
    app.refresh()
    assert app.footprint.pads[2].y == 2.54
    use(app, "mm")


def test_every_length_survives_a_round_trip(app):
    rng = random.Random(7351)
    for value in [0.0001, 0.0127, 2.54, 199.9999, *(round(rng.uniform(0, 200), 4) for _ in range(2000))]:
        for unit in SIZE:
            app.shown_unit = unit
            assert app.mm(app.text(value)) == value
    app.shown_unit = "mm"


def test_messages_are_converted_completely(app):
    app.shown_unit = "mil"
    try:
        assert app.in_unit("hole 0.6 mm instead of 0.85 to 0.95 mm") == "hole 23.622 mil instead of 33.465 to 37.402 mil"
        assert app.in_unit("1.27 x 2.54 mm instead of 1x1 mm") == "50 x 100 mil instead of 39.37x39.37 mil"
        assert app.in_unit("3 leads at 2.54 mm pitch, 5 pads") == "3 leads at 100 mil pitch, 5 pads"
    finally:
        app.shown_unit = "mm"


def test_recommended_pads_and_rules_are_converted(app):
    for unit in SIZE:
        use(app, unit)
        app.load("dip")
        app.use_maker.set(True)
        app.maker["hole"].set(str(.8 / SIZE[unit]))
        app.maker["width"].set(str(1.6 / SIZE[unit]))
        app.rules["silk_gap"].set(str(.3 / SIZE[unit]))
        app.refresh()
        assert (app.footprint.pads[0].drill, app.footprint.pads[0].w) == (.8, 1.6) and app.settings()["rules"].silk_gap == .3
    use(app, "mm")
    app.reset_rules()


@pytest.mark.parametrize("family", FAMILIES)
def test_the_file_has_the_same_numbers(family):
    fp = build(family, defaults(family))
    pads = re.findall(r'\(pad "([^"]*)" \S+ \S+ \(at (\S+) (\S+)\) \(size (\S+) (\S+)\)(?: \(drill (\S+)\))?', dumps(fp))
    assert [(n, *map(float, rest[:4]), float(rest[4] or 0)) for n, *rest in pads] == \
        [(q.number, *(pytest.approx(v, abs=1e-6) for v in (q.x, q.y, q.w, q.h, q.drill))) for q in fp.pads]
