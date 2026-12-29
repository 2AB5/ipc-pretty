import re

import pytest

from ipc_pretty import step
from ipc_pretty.forms import FAMILIES, build, defaults
from ipc_pretty.model import Round


def volume(solid):
    """Positive only when every face points outward."""
    total = 0
    for face in solid.faces:
        a, *rest = (solid.points[i] for i in face)
        for b, c in zip(rest, rest[1:]):
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
    return total


def corners(solids):
    points = [p for s in solids if not isinstance(s, Round) for p in s.points]
    points += [(s.x + d * s.r0, s.y + d * s.r0, z) for s in solids if isinstance(s, Round)
               for d in (-1, 1) for z in (s.z0, s.z1)]
    return [f(p[i] for p in points) for f in (min, max) for i in range(3)]


@pytest.mark.parametrize("height", [0, 0.4, 3])
@pytest.mark.parametrize("family", FAMILIES)
def test_solids_are_closed_and_stand_on_the_board(family, height):
    fp = build(family, {**defaults(family), "height": height})
    solids = fp.solids()
    for s in solids:
        if isinstance(s, Round):
            assert s.z1 > s.z0 and min(s.r0, s.r1) > 0
            continue
        edges = [(a, b) for f in s.faces for a, b in zip(f, f[1:] + f[:1])]
        assert len(set(edges)) == len(edges) and {(b, a) for a, b in edges} == set(edges)
        assert volume(s) > 0
    low, high = corners(solids)[:3], corners(solids)[3:]
    assert low[2] == pytest.approx(0, abs=1e-9)
    assert high[2] > 0.3 if not height else high[2] == pytest.approx(height)


@pytest.mark.parametrize("family, size", [("soic", (6, 4.9)), ("qfp", (9, 9)), ("soj", (8.51, 18.415)),
                                          ("plcc", (17.525, 17.525)), ("molded", (5.105, 2.665)),
                                          ("chip", (1.6, 0.8)), ("tab", (9.905, 6.54)), ("bga", (10, 10))])
def test_model_has_the_datasheet_size(family, size):
    x0, y0, _, x1, y1, _ = corners(build(family, defaults(family)).solids())
    assert (x1 - x0, y1 - y0) == pytest.approx(size, abs=1e-6)
    assert x0 + x1 == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("family", ["qfn", "soic", "qfp", "soj", "plcc", "tab", "bga"])
def test_every_lead_stands_on_its_pad(family):
    fp = build(family, {**defaults(family), **({"omit": "5"} if family == "soic" else {})})
    metal = [s for s in fp.solids() if s.colour == "metal"]
    pads = [q for q in fp.pads if q.number and "F.Cu" in q.layers and not q.drill]
    assert len(metal) == len(pads)
    for q in pads:
        def inside(s):
            if isinstance(s, Round):
                return abs(s.x - q.x) < 1e-6 and abs(s.y + q.y) < 1e-6
            low = [p for p in s.points if p[2] < 0.01]
            x, y = (sum(p[i] for p in low) / len(low) for i in (0, 1))
            return abs(x - q.x) < q.w / 2 and abs(y + q.y) < q.h / 2
        assert sum(map(inside, metal)) == 1, q


def test_step_references_exist():
    fp = build("bga", defaults("bga"))
    text = step.dumps("it's \u00b5", fp.solids())
    made = set(re.findall(r"^#(\d+)=", text, re.M))
    assert set(re.findall(r"#(\d+)", text)) == made
    assert text.count("MANIFOLD_SOLID_BREP") == len(fp.solids()) == text.count("STYLED_ITEM")
    assert "'it''s \\X4\\000000B5\\X0\\'" in text and text.isascii()
