import re

import pytest

from ipc_pretty import step
from ipc_pretty.__main__ import main
from ipc_pretty.forms import FAMILIES, NO_MODEL, THROUGH_HOLE, build, defaults
from ipc_pretty.hole_models import TAIL
from ipc_pretty.kicad_mod import dumps, save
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
    if family in ("melf", "axial") and height:
        pytest.skip("the diameter is the height")
    if family in NO_MODEL:
        pytest.skip("only holes")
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
    if family == "sma":  # around the edge of the board
        assert low[2] < -1.6 and high[2] > 0
        return
    assert low[2] == pytest.approx(TAIL if family in (*THROUGH_HOLE, "jack") else 0, abs=1e-9)
    assert high[2] > 0.3 if not height else high[2] == pytest.approx(height)


@pytest.mark.parametrize("family, size", [("soic", (6, 4.9)), ("qfp", (9, 9)), ("soj", (8.51, 18.415)),
                                          ("plcc", (17.525, 17.525)), ("molded", (5.105, 2.665)),
                                          ("chip", (1.6, 0.8)), ("tab", (9.905, 6.54)), ("bga", (10, 10)),
                                          ("melf", (3.5, 1.475)), ("can", (7.4, 6.6)), ("crystal", (3.2, 2.5))])
def test_model_has_the_datasheet_size(family, size):
    x0, y0, _, x1, y1, _ = corners(build(family, defaults(family)).solids())
    assert (x1 - x0, y1 - y0) == pytest.approx(size, abs=1e-6)
    assert x0 + x1 == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("family", ["qfn", "soic", "qfp", "soj", "plcc", "tab", "bga", "melf"])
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


def test_saved_next_to_the_library(tmp_path):
    fp = build("chip", defaults("chip"))
    path = save(fp, tmp_path / "my.pretty", model=True)
    model = tmp_path / "my.3dshapes" / f"{fp.name}.step"
    assert model.read_text().startswith("ISO-10303-21;")
    assert f'(model "{model.resolve().as_posix()}"' in path.read_text()
    with pytest.raises(FileExistsError):
        save(fp, tmp_path / "my.pretty", model=True)
    path.unlink()
    with pytest.raises(FileExistsError, match="step"):
        save(fp, tmp_path / "my.pretty", model=True)
    assert not path.exists()


def test_library_in_a_project_uses_the_project_folder(tmp_path):
    (tmp_path / "board.kicad_pro").write_text("{}")
    fp = build("chip", defaults("chip"))
    assert f'(model "${{KIPRJMOD}}/my.3dshapes/{fp.name}.step"' in save(fp, tmp_path / "my.pretty", model=True).read_text()


def test_no_model_unless_asked(tmp_path, capsys):
    fp = build("chip", defaults("chip"))
    assert "(model" not in dumps(fp)
    chip = ["chip", "--length", "1.5:1.7", "--width", "0.7:0.9", "--terminal", "0.2:0.4", "--out", str(tmp_path / "a.pretty")]
    assert main(chip) == 0
    assert not (tmp_path / "a.3dshapes").exists()
    assert main(chip + ["--model", "--force"]) == 0
    assert len(list((tmp_path / "a.3dshapes").iterdir())) == 1
