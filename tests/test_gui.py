"""The window, without a person: needs Tk and a display (CI uses xvfb-run)."""
import pytest

tk = pytest.importorskip("tkinter")
from ipc_pretty import gui  # noqa: E402
from ipc_pretty.forms import FAMILIES  # noqa: E402


@pytest.fixture
def app(root):
    window = gui.App(root)
    root.update()
    yield window
    window.destroy()


@pytest.mark.parametrize("family", FAMILIES)
def test_every_form_opens_with_a_footprint(app, family):
    app.load(family)
    app.update()
    assert set(app.vars) >= {p["key"] for p in FAMILIES[family][1]}
    assert app.footprint and app.preview.find_all()


def test_typing_updates_the_footprint_and_errors_block_saving(app):
    app.vars["body_x_max"].set("oops")
    app.refresh()
    assert app.footprint is None and "enter a number" in app.notes["text"] and app.button.instate(["disabled"])
    app.vars["body_x_min"].set("3,9")
    app.vars["body_x_max"].set("4.1")
    app.refresh()
    assert "_4x3mm_" in app.footprint.name and app.button.instate(["!disabled"])


def test_tolerance_fills_min_and_max_and_back(app):
    v = app.vars
    v["body_x_nom"].set("5")
    v["body_x_tol"].set("0.15")
    assert (v["body_x_min"].get(), v["body_x_max"].get()) == ("4.85", "5.15")
    v["body_x_nom"].set("6")
    assert (v["body_x_min"].get(), v["body_x_max"].get()) == ("5.85", "6.15")
    v["body_x_max"].set("6.3")
    assert (v["body_x_nom"].get(), v["body_x_tol"].get()) == ("6", "")
    app.refresh()
    assert "_6x3mm_" in app.footprint.name
    v["body_y_max"].set("3.3")
    assert v["body_y_nom"].get() == "3.1"
    v["body_x_nom"].set("9")
    app.refresh()
    assert app.footprint is None and "nominal is outside" in app.notes["text"]


def test_clear_leaves_no_example_value(app):
    app.clear()
    assert app.footprint is None and app.vars["body_x_min"].get() == app.vars["pitch"].get() == ""
    assert app.drawing.find_all()


OTHER_FORMS = {"header": {"angle": "angled"}, "radial": {"shape": "rect", "offset": 1, "lead_t": 0.5},
               "to": {"mount": "horizontal"}, "fence": {"right": 1},
               "jack": {"angle": "angled", "pin_hole": 1.5, "leg_hole": 1.7}}


@pytest.mark.parametrize("family", FAMILIES)
def test_drawing_shows_every_letter_and_picks_its_field(app, family):
    drawn = set()
    for values in ({}, OTHER_FORMS.get(family, {})):
        app.load(family, values)
        app.update()
        drawn |= {app.drawing.itemcget(i, "text") for i in app.drawing.find_all() if app.drawing.type(i) == "text"}
    ep = {"D2", "E2"} if not app.vars.get("ep_w") or app.vars["ep_w"].get() == "0" else set()
    never = {"S", "H" if family == "to" else "A"} | ({"c"} if family == "radial" else set())
    assert {s for s, _, _ in gui.TABLE[family]} - never - ep <= drawn
    for _, _, key in gui.TABLE[family]:
        app.pick(key)


def test_check_a_footprint(app, tmp_path):
    from ipc_pretty import save
    app.load("soic")
    path = save(app.footprint, tmp_path)
    app.check(path)
    assert "All 8 pads" in app.checking["text"] and len(app.preview.other) == 8
    app.vars["span_x_min"].set("4.6")
    app.vars["span_x_max"].set("5.0")
    app.refresh()
    assert "0 of 8" in app.checking["text"] and "beyond Most" in app.checking["text"]
    app.load("qfp")
    assert "pin count" in app.checking["text"] and app.preview.other == []
    app.check(None)
    assert not app.checking.winfo_ismapped() and app.footprint


def test_recommended_pads_for_tab_and_bga(app):
    app.load("bga")
    app.use_maker.set(True)
    app.switch_pads()
    assert app.maker["width"].get() == "0.4" and app.maker_entries["length"].instate(["disabled"])
    app.maker["width"].set("0.45")
    app.refresh()
    assert app.footprint.pads[0].w == 0.45
    app.load("tab")
    calculated = [p.box for p in app.footprint.pads]
    app.use_maker.set(True)
    app.switch_pads()
    assert app.footprint.pattern.maker and [p.box for p in app.footprint.pads] == calculated
    app.maker["tab_width"].set("6")
    app.refresh()
    assert app.footprint.pattern.tab.X == 6


@pytest.mark.parametrize("family", ["qfn", "soic", "qfp"])
def test_with_and_without_tab(app, family):
    app.load(family)
    app.has_tab.set(True)
    app.vars["ep_w"].set("0")
    app.vars["ep_h"].set("0")
    app.switch_tab()
    assert app.footprint is None and "exposed pad" in app.notes["text"]
    app.vars["ep_w"].set("1.5")
    app.vars["ep_h"].set("1.6")
    app.vars["vias_x"].set("2")
    app.vars["vias_y"].set("2")
    app.refresh()
    assert "-1EP_" in app.footprint.name and "ThermalVias" in app.footprint.name
    app.has_tab.set(False)
    app.switch_tab()
    assert "EP" not in app.footprint.name and "Vias" not in app.footprint.name
    assert app.entries["ep_w"].instate(["disabled"])
    app.has_tab.set(True)
    app.switch_tab()
    assert "EP1.5x1.6mm" in app.footprint.name


def test_recommended_pads_are_used_as_given(app):
    app.use_maker.set(True)
    app.switch_pads()
    assert app.maker["length"].get() and app.maker["gap_y"].get()
    for key, value in dict(length="0.63", width="0.28", gap="2.1", gap_y="2.1", ep_w="1.6", ep_h="1.6").items():
        app.maker[key].set(value)
    app.refresh()
    p = app.footprint.pads[0]
    assert (round(p.w, 3), p.h, round(p.x, 3)) == (0.63, 0.28, -1.365)
    assert "EP1.6x1.6mm" in app.footprint.name and "pads from the datasheet" in app.footprint.description
    app.load("chip")
    assert not app.use_maker.get() and "IPC-7351B" in app.footprint.description


def test_rules_reach_the_footprint_and_reset(app):
    before = app.footprint
    app.rules["courtyard"].set("0.5")
    app.rules["corner"].set("0")
    app.refresh()
    assert app.footprint.courtyard[0] > before.courtyard[0] and app.footprint.pads[0].corner_ratio == 0
    app.rules["corner"].set("80")
    app.refresh()
    assert app.footprint is None
    app.reset_rules()
    app.refresh()
    assert app.footprint == before


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("unit", ["mil", "inch"])
def test_units_do_not_change_the_footprint(app, family, unit):
    app.load(family)
    before, texts = app.footprint, {k: v.get() for k, v in app.vars.items()}
    rules = {k: v.get() for k, v in app.rules.items()}
    app.unit.set(unit)
    app.switch_unit()
    assert app.footprint == before
    app.load(family)
    assert app.footprint == before
    app.unit.set("mm")
    app.switch_unit()
    assert {k: v.get() for k, v in app.vars.items()} == texts
    assert {k: v.get() for k, v in app.rules.items()} == rules


def test_mils_can_be_typed(app):
    app.unit.set("mil")
    app.switch_unit()
    app.vars["body_x_nom"].set("200")
    app.vars["body_x_tol"].set("4")
    app.vars["ep_w"].set("100")
    app.refresh()
    assert app.vars["body_x_min"].get() == "196" and "_5.08x3mm_" in app.footprint.name
    assert "EP2.54x1.7mm" in app.footprint.name
    app.vars["ep_w"].set("67")
    app.vars["body_x_nom"].set("118.11")
    app.refresh()
    assert "7.874 mil" in app.notes["text"]


def test_polarity_shows_in_the_drawing(app):
    def letters():
        return {app.drawing.itemcget(i, "text") for i in app.drawing.find_all() if app.drawing.type(i) == "text"}
    app.load("molded")
    assert app.footprint.name == "D_SMA" and "K" in letters()
    app.vars["prefix"].set("Tantalum capacitor")
    app.refresh()
    assert app.footprint.name.startswith("CP_EIA-") and "+" in letters()
    app.load("chip")
    assert not {"K", "+"} & letters()
    app.vars["prefix"].set("LED")
    app.refresh()
    assert app.footprint.name == "LED_0603_1608Metric" and "K" in letters()


def test_save_all_three_levels(app, tmp_path):
    app.folder.set(str(tmp_path))
    app.all_levels.set(True)
    app.save()
    app.vars["name"].set("mine")
    app.save()
    names = {p.stem for p in tmp_path.iterdir()}
    assert len(names) == 6 and {"mine", "mine_M", "mine_L"} <= names


def test_save_and_replace(app, tmp_path, monkeypatch):
    app.folder.set(str(tmp_path / "new.pretty"))
    app.save()
    path, = (tmp_path / "new.pretty").iterdir()
    path.write_text("old")
    answers = [False, True]
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *_: answers.pop(0))
    app.save()
    assert path.read_text() == "old"
    app.save()
    assert path.read_text().startswith("(footprint")


def test_model_box(app, tmp_path, monkeypatch):
    app.load("soic")
    app.folder.set(str(tmp_path / "a.pretty"))
    app.save()
    assert [f.suffix for f in (tmp_path / "a.3dshapes").iterdir()] == [".step"]
    assert "typical height" in app.hint["text"]
    asked = []
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda _, text: asked.append(text) or True)
    app.vars["height"].set("1.75")
    app.save()
    assert ".step" in asked[0] and "typical" not in app.hint["text"]
    app.with_model.set(False)
    app.folder.set(str(tmp_path / "b.pretty"))
    app.save()
    assert (tmp_path / "b.pretty").exists() and not (tmp_path / "b.3dshapes").exists()
