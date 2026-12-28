import re
import pytest
from ipc_pretty import Density, Dim, MakerPads, Rules, Vias, chip_part, dumps, molded_part, qfn, qfp, save, soic
from ipc_pretty.__main__ import main

QFN16 = dict(body_x=Dim(2.9, 3.1), body_y=Dim(2.9, 3.1), lead_len=Dim(.3, .5),
             lead_width=Dim(.18, .30), pitch=.5, pins_x=4, pins_y=4, ep=(1.7, 1.7))
DFN8 = {**QFN16, "body_x": Dim(1.9, 2.1), "pins_x": 0, "ep": (.9, 1.6)}


def copper(fp):
    return {p.number: p for p in fp.pads if p.number}


def test_numbering_is_counter_clockwise_from_top_left():
    p = copper(qfn(**QFN16))
    assert list(p) == [str(i) for i in range(1, 18)]
    assert p["1"].x < 0 and p["1"].y == -.75 and p["4"].y == .75
    assert p["5"].y > 0 and p["5"].x == -.75 and p["8"].x == .75
    assert p["9"].x > 0 and p["9"].y == .75
    assert p["13"].y < 0 and p["13"].x == .75 and p["16"].x == -.75
    assert (p["17"].x, p["17"].y, p["17"].w) == (0, 0, 1.7)


def test_dfn_numbering_and_name():
    fp = qfn(**DFN8)
    p = copper(fp)
    assert fp.name == "DFN-8-1EP_2x3mm_P0.5mm_EP0.9x1.6mm"
    assert p["4"].x < 0 < p["5"].x and p["4"].y == p["5"].y == .75


@pytest.mark.parametrize("ep,windows", [((1.7, 1.7), 4), ((3.6, 3.6), 9), ((1, 3), 3), ((.8, .8), 1)])
@pytest.mark.parametrize("coverage", [.5, .65, .8])
def test_paste_area_and_position(ep, windows, coverage):
    fp = qfn(Dim.exact(5), Dim.exact(5), Dim(.3, .5), Dim(.17, .25), .4, 10, 10, ep=ep,
             paste_coverage=coverage)
    paste = [p for p in fp.pads if not p.number]
    assert len(paste) == windows
    assert sum(p.w * p.h for p in paste) / (ep[0] * ep[1]) == pytest.approx(coverage, abs=.02)
    assert all(-ep[0] / 2 < p.box[0] and p.box[2] < ep[0] / 2 and
               -ep[1] / 2 < p.box[1] and p.box[3] < ep[1] / 2 for p in paste)
    assert next(p for p in fp.pads if p.number == "41").layers == ("F.Cu", "F.Mask")


SOIC8 = dict(body_x=Dim(3.8, 4), body_y=Dim(4.8, 5), span=Dim(5.8, 6.2), lead_len=Dim(.4, 1.27),
             lead_width=Dim(.31, .51), pitch=1.27, pins=8)
TSSOP16 = dict(body_x=Dim(4.3, 4.5), body_y=Dim(4.9, 5.1), span=Dim(6.2, 6.6), lead_len=Dim(.45, .75),
               lead_width=Dim(.19, .30), pitch=.65, pins=16, style="TSSOP")
LQFP48 = dict(body_x=Dim(6.9, 7.1), body_y=Dim(6.9, 7.1), span_x=Dim(8.8, 9.2), span_y=Dim(8.8, 9.2),
              lead_len=Dim(.45, .75), lead_width=Dim(.17, .27), pitch=.5, pins_x=12, pins_y=12, style="LQFP")
CHIP0603 = dict(length=Dim(1.5, 1.7), width=Dim(.7, .9), terminal=Dim(.2, .4))
PARTS = [(qfn, QFN16), (qfn, DFN8), (qfn, {**QFN16, "ep": None}), (soic, SOIC8), (soic, TSSOP16),
         (soic, {**TSSOP16, "ep": (3, 3)}), (qfp, LQFP48), (qfp, {**LQFP48, "ep": (5, 5)}),
         (chip_part, CHIP0603), (chip_part, dict(length=Dim(.95, 1.05), width=Dim(.45, .55), terminal=Dim(.15, .3)))]


# Drawings: MACOM MAAM-011324, TI RGY0016A, TI RHL0024A, TI DDA0008D, SOT-23-5.
MAAM = dict(body_x=Dim(2.9, 3.1), body_y=Dim(2.9, 3.1), lead_len=Dim.exact(.275), lead_width=Dim.exact(.25), pitch=.5,
            pins_x=4, pins_y=4, ep=(1.6, 1.6), setback=Dim.exact(.125))
RGY16 = dict(body_x=Dim(3.35, 3.65), body_y=Dim(3.85, 4.15), lead_len=Dim(.3, .5), lead_width=Dim(.18, .30), pitch=.5,
             pitch_x=1.5, pins_x=2, pins_y=6, pin1_top=True, ep=(2.05, 2.55))
RHL24 = {**RGY16, "body_y": Dim(5.35, 5.65), "pins_y": 10, "ep": (2.05, 4.05)}
DDA8 = {**SOIC8, "ep": (2.95, 4.9), "ep_mask": (2.287, 2.287), "style": "HSOIC"}
SOT235 = dict(body_x=Dim(1.5, 1.7), body_y=Dim(2.8, 3.0), span=Dim(2.6, 3.0), lead_len=Dim(.3, .6),
              lead_width=Dim(.3, .5), pitch=.95, pins=6, omit=(5,), style="SOT-23")
PARTS += [(qfn, MAAM), (qfn, RGY16), (qfn, RHL24), (soic, DDA8), (soic, SOT235)]


@pytest.mark.parametrize("make,part", PARTS)
@pytest.mark.parametrize("density", list(Density))
def test_silk_keeps_clear_of_copper(make, part, density):
    fp = make(**part, density=density)
    silk = [g for g in fp.graphics if g.layer == "F.SilkS"]
    assert sum(g.filled for g in silk) == (make is not chip_part)
    openings = [p for p in fp.pads if 'F.Mask' in p.layers]
    for g in silk:
        xs, ys = zip(*g.points)
        half = g.width / 2
        for p in openings:
            a, b, c, d = p.box
            dx = max(a - max(xs) - half, min(xs) - half - c)
            dy = max(b - max(ys) - half, min(ys) - half - d)
            assert max(dx, dy) >= .2 - 1e-6, (g, p)


def test_file_text():
    text = dumps(qfn(**QFN16, height=.8))
    assert text.count("(") == text.count(")")
    assert len(re.findall(r'\(pad "\d+"', text)) == 17
    assert "QFN50P300X300X80-17N" in text
    assert '(pad "1" smd roundrect (at -1.4625 -0.75) (size 0.825 0.25)' in text


def test_ipc_name_for_dfn():
    fp = qfn(**DFN8, height=.75, density=Density.LEAST)
    assert "SON50P200X300X75-9L" in fp.description


def test_save_does_not_overwrite_or_escape(tmp_path):
    fp = qfn(**QFN16)
    save(fp, tmp_path)
    with pytest.raises(FileExistsError): save(fp, tmp_path)
    save(fp, tmp_path, overwrite=True)
    with pytest.raises(ValueError): save(qfn(**QFN16, name="../x"), tmp_path)


@pytest.mark.parametrize("change", [dict(ep=(3.5, 1)), dict(ep=(0, 1)), dict(pins_x=9),
                                    dict(pins_y=0), dict(paste_coverage=1.2),
                                    dict(paste_windows=(0, 1))])
def test_bad_inputs(change):
    with pytest.raises(ValueError): qfn(**{**QFN16, **change})


def test_command_line(tmp_path, capsys):
    args = ["qfn", "--body", "2.9:3.1", "--pins", "4", "--pitch", "0.5", "--lead-len", "0.3:0.5",
            "--lead-width", "0.24+-0.06", "--ep", "1.7", "--out", str(tmp_path)]
    assert main(args) == 0
    written = tmp_path / "QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm.kicad_mod"
    assert written.read_text() == dumps(qfn(**QFN16))
    with pytest.raises(SystemExit) as e: main(args)
    assert e.value.code == 1


def test_corner_pads_never_touch():
    # 28 pins on 4 x 4 mm without an exposed pad: full-length end pads would overlap.
    fp = qfn(Dim.exact(4), Dim.exact(4), Dim(.4, .6), Dim(.18, .30), .5, 7, 7)
    pads = list(copper(fp).values())
    for i, p in enumerate(pads):
        for q in pads[i + 1:]:
            dx = max(q.box[0] - p.box[2], p.box[0] - q.box[2], 0)
            dy = max(q.box[1] - p.box[3], p.box[1] - q.box[3], 0)
            assert (dx * dx + dy * dy) ** .5 >= .15 - 1e-6, (p, q)
    first, second = pads[0], pads[1]
    assert first.w < second.w and first.box[0] == pytest.approx(second.box[0])
    assert any(w.startswith("corner") for w in fp.warnings)


def test_soic_name_numbering_and_pads():
    fp = soic(**SOIC8, height=1.75)
    p = copper(fp)
    assert fp.name == "SOIC-8_3.9x4.9mm_P1.27mm" and "SOIC127P600X175-8N" in fp.description
    assert (p["1"].x, p["1"].y, p["1"].w, p["1"].h) == pytest.approx((-2.475, -1.905, 1.95, .6))
    assert p["4"].y == p["5"].y == 1.905 and p["8"].y == -1.905 and p["5"].x > 0


def test_tssop_and_qfp_ipc_names():
    assert "SOP65P640X120-17N" in soic(**TSSOP16, ep=(3, 3), height=1.2).description
    fp = qfp(**LQFP48, height=1.6, density=Density.MOST)
    assert fp.name == "LQFP-48_7x7mm_P0.5mm_M" and "QFP50P900X900X160-48M" in fp.description


def test_chip():
    fp = chip_part(**CHIP0603, prefix="C", height=.87)
    assert fp.name == "C_0603_1608Metric" and "CAPC1608X87N" in fp.description
    one, two = fp.pads
    assert (one.x, one.w, one.h) == pytest.approx((-.8125, .825, .95)) and two.x == -one.x
    assert not any(g.filled for g in fp.graphics)
    assert chip_part(Dim.exact(2.6), Dim.exact(1), terminal=Dim.exact(.4)).name == "R_2.6x1mm"


@pytest.mark.parametrize("make,part,change", [
    (soic, SOIC8, dict(pins=7)), (soic, SOIC8, dict(span=Dim(3, 3.4))), (soic, SOIC8, dict(pins=12)),
    (qfp, LQFP48, dict(pins_x=0)), (chip_part, CHIP0603, dict(prefix="Q"))])
def test_bad_inputs_other_families(make, part, change):
    with pytest.raises(ValueError): make(**{**part, **change})


@pytest.mark.parametrize("args,name", [
    ("soic --body 3.8:4 --body-y 4.8:5 --span 5.8:6.2 --total-pins 8 --pitch 1.27 --lead-len 0.4:1.27 "
     "--lead-width 0.31:0.51", "SOIC-8_3.9x4.9mm_P1.27mm"),
    ("qfp --style LQFP --body 6.9:7.1 --span 8.8:9.2 --pins 12 --pitch 0.5 --lead-len 0.45:0.75 "
     "--lead-width 0.17:0.27", "LQFP-48_7x7mm_P0.5mm"),
    ("chip --prefix C --length 1.5:1.7 --width 0.7:0.9 --terminal 0.2:0.4", "C_0603_1608Metric")])
def test_command_line_other_families(tmp_path, args, name):
    assert main([*args.split(), "--out", str(tmp_path)]) == 0
    assert (tmp_path / f"{name}.kicad_mod").exists()


@pytest.mark.parametrize("make,part", PARTS)
@pytest.mark.parametrize("density", list(Density))
def test_pads_keep_their_distance_or_warn(make, part, density):
    fp = make(**part, density=density)
    if any("between pads" in w for w in fp.warnings):
        assert make is qfn and density is Density.MOST and part is MAAM
        return
    pads = list(copper(fp).values())
    for i, p in enumerate(pads):
        for q in pads[i + 1:]:
            dx = max(q.box[0] - p.box[2], p.box[0] - q.box[2], 0)
            dy = max(q.box[1] - p.box[3], p.box[1] - q.box[3], 0)
            assert (dx * dx + dy * dy) ** .5 >= .15 - 1e-6, (p, q)


def test_setback_by_hand():
    # Exact dimensions leave only the board tolerances: sqrt(0.10^2 + 0.05^2) = 0.1118
    exact = {**MAAM, "body_x": Dim.exact(3), "body_y": Dim.exact(3), "ep": None}
    land = qfn(**exact).pattern.exact_x
    assert land.Z == pytest.approx(3 - .25 + .1118, abs=1e-4)
    assert land.G == pytest.approx(3 - .25 - .55 - .1118, abs=1e-4)
    assert land.X == pytest.approx(.25 + .1118, abs=1e-4)
    assert "PQFN50P300X300X89-17N" in qfn(**MAAM, height=.89).description
    assert dumps(qfn(**{**MAAM, "setback": Dim.exact(0)})) == dumps(qfn(**{**MAAM, "setback": None}))


def test_uneven_rows_match_ti_drawing_numbers():
    p = copper(qfn(**RGY16))
    assert len(p) == 17
    assert (p["1"].x, p["16"].x) == (-.75, .75) and p["1"].y < 0 and p["16"].y < 0
    assert p["2"].x < 0 and (p["2"].y, p["7"].y) == (-1.25, 1.25)
    assert (p["8"].x, p["9"].x) == (-.75, .75) and p["8"].y > 0
    assert p["10"].x > 0 and (p["10"].y, p["15"].y) == (1.25, -1.25)
    assert len(copper(qfn(**RHL24))) == 25


def test_omitted_pins():
    p = copper(soic(**SOT235))
    assert list(p) == ["1", "2", "3", "4", "5"]
    assert (p["4"].y, p["5"].y) == (.95, -.95)
    kept = copper(soic(**{**SOT235, "keep_numbers": True}))
    assert list(kept) == ["1", "2", "3", "4", "6"] and kept["6"].y == -.95


def test_mask_covered_exposed_pad():
    fp = soic(**DDA8)
    assert fp.name == "HSOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.95x4.9mm_Mask2.287x2.287mm"
    pad = copper(fp)["9"]
    assert (pad.w, pad.h, pad.layers) == (2.95, 4.9, ("F.Cu",))
    mask, = [q for q in fp.pads if q.layers == ("F.Mask",)]
    paste = [q for q in fp.pads if q.layers == ("F.Paste",)]
    assert (mask.w, mask.h, mask.number) == (2.287, 2.287, "")
    assert sum(q.w * q.h for q in paste) / 2.287 ** 2 == pytest.approx(.65, abs=.02)
    assert all(abs(q.x) + q.w / 2 < 2.287 / 2 and abs(q.y) + q.h / 2 < 2.287 / 2 for q in paste)


@pytest.mark.parametrize("make,part,change", [
    (qfn, MAAM, dict(setback=Dim(-.1, .1))), (soic, SOT235, dict(omit=(1,))), (soic, SOT235, dict(omit=(7,))),
    (qfn, DFN8, dict(pin1_top=True)), (soic, DDA8, dict(ep_mask=(3, 2))), (soic, DDA8, dict(ep=None)),
    (qfn, RGY16, dict(pitch_x=3.4)), (qfn, RGY16, dict(pitch_x=0))])
def test_bad_inputs_irregular_parts(make, part, change):
    with pytest.raises(ValueError): make(**{**part, **change})


def test_command_line_irregular(tmp_path):
    args = ("qfn --body 3.35:3.65 --body-y 3.85:4.15 --pins 2x6 --pitch 0.5 --pitch-x 1.5 --pin1-top "
            "--lead-len 0.3:0.5 --lead-width 0.18:0.30 --ep 2.05x2.55 --setback 0 --name a")
    assert main([*args.split(), "--out", str(tmp_path)]) == 0
    args = ("soic --style SOT-23 --body 1.5:1.7 --body-y 2.8:3.0 --span 2.6:3.0 --total-pins 6 --omit 5 --pitch 0.95 "
            "--lead-len 0.3:0.6 --lead-width 0.3:0.5 --name b")
    assert main([*args.split(), "--out", str(tmp_path)]) == 0
    assert (tmp_path / "a.kicad_mod").read_text() == dumps(qfn(**RGY16, name="a"))
    assert (tmp_path / "b.kicad_mod").read_text() == dumps(soic(**SOT235, name="b"))


def test_thermal_vias():
    fp = qfn(**{**QFN16, "ep": (1.68, 1.68)}, vias=Vias(3, 2, .2, .5))
    holes = [q for q in fp.pads if q.drill]
    assert {(q.x, q.y) for q in holes} == {(x, y) for x in (-.5, 0, .5) for y in (-.25, .25)}
    assert {(q.number, q.w, q.h, q.drill) for q in holes} == {("17", .5, .5, .2)}
    back, = [q for q in fp.pads if q.layers == ("B.Cu",)]
    assert (back.number, back.w, back.h) == ("17", 1.68, 1.68)
    assert fp.name.endswith("_EP1.68x1.68mm_ThermalVias")
    assert dumps(fp).count('thru_hole circle (at 0.5 0.25) (size 0.5 0.5) (drill 0.2) (layers "*.Cu")') == 1


def test_vias_spread_evenly_and_stay_inside():
    fp = qfn(**{**QFN16, "ep": (1.8, 1.2)}, vias=Vias(3, 2, .2))
    assert {(q.x, q.y) for q in fp.pads if q.drill} == {(x, y) for x in (-.6, 0, .6) for y in (-.3, .3)}


def test_vias_match_kicads_library():
    """QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm_ThermalVias has 3 x 3 holes, 0.55 mm apart."""
    fp = qfn(**QFN16, vias=Vias(3, 3))
    assert {(q.x, q.y, q.w, q.drill) for q in fp.pads if q.drill} == \
        {(x, y, .6, .3) for x in (-.55, 0, .55) for y in (-.55, 0, .55)}


def test_vias_warn_about_paste_and_close_holes():
    def notes(**k): return " ".join(qfn(**{**QFN16, "ep": (1.68, 1.68)}, **k).warnings)
    assert "4 of 4 are under solder paste" in notes(vias=Vias(2, 2))
    assert "under solder paste" not in notes(vias=Vias(1, 1), paste_coverage=.4)
    assert "only 0.20 mm between holes" in notes(vias=Vias(2, 2, pitch=.5))


@pytest.mark.parametrize("ep,vias", [
    (None, Vias(2, 2)), ((1.68, 1.68), Vias(0, 2)), ((1.68, 1.68), Vias(2, 2, drill=0)),
    ((1.68, 1.68), Vias(2, 2, pitch=1.2)), ((1.68, 1.68), Vias(2, 2, pitch=.2)), ((1.68, 1.68), Vias(2, 2, pitch=-1)),
    ((1.68, 1.68), Vias(9, 9))])
def test_bad_vias(ep, vias):
    with pytest.raises(ValueError): qfn(**{**QFN16, "ep": ep}, vias=vias)


def test_command_line_vias(tmp_path):
    args = ("qfn --body 2.9:3.1 --pins 4x4 --pitch 0.5 --lead-len 0.3:0.5 --lead-width 0.18:0.30 --ep 1.68 "
            "--vias 2x2 --via-drill 0.25 --via-pitch 0.8 --name v")
    assert main([*args.split(), "--out", str(tmp_path)]) == 0
    assert (tmp_path / "v.kicad_mod").read_text() == dumps(
        qfn(**{**QFN16, "ep": (1.68, 1.68)}, name="v", vias=Vias(2, 2, .25, .8)))


def test_recommended_pads_warn_but_are_not_trimmed():
    k = dict(body_x=Dim(2.9, 3.1), body_y=Dim(2.9, 3.1), lead_len=Dim(0.25, 0.35), lead_width=Dim(0.2, 0.3),
             pitch=0.5, pins_x=4, pins_y=4)
    fp = qfn(**k, ep=(1.6, 1.6), maker=MakerPads(2.1, 0.63, 0.28))
    assert (fp.pattern.x.G, fp.pattern.x.X) == (2.1, 0.28) and not fp.warnings
    fp = qfn(**k, ep=(1.9, 1.9), maker=MakerPads(2.1, 0.63, 0.28))
    assert fp.pattern.x.G == 2.1 and "0.100 mm to the exposed pad" in fp.warnings[0]


def test_rules_change_clearances():
    k = dict(body_x=Dim(2.9, 3.1), body_y=Dim(2.9, 3.1), lead_len=Dim(0.3, 0.5), lead_width=Dim(0.18, 0.3),
             pitch=0.5, pins_x=4, pins_y=4, ep=(1.7, 1.7))
    assert qfn(**k, rules=Rules(ep_gap=0.3)).pattern.x.G == pytest.approx(2.3)
    assert "between pads" in " ".join(qfn(**k, rules=Rules(pad_gap=0.3)).warnings)
    with pytest.raises(ValueError):
        Rules(corner=0.8)


SMA = dict(span=Dim(4.93, 5.28), body_x=Dim(3.99, 4.50), body_y=Dim(2.54, 2.79), lead_len=Dim(.76, 1.52),
           lead_width=Dim(1.25, 1.65))


def test_polarity_mark_surrounds_pad_1_only():
    for fp in (chip_part(**CHIP0603, prefix="D"), chip_part(**CHIP0603, prefix="LED"), molded_part(**SMA, style="SMA")):
        silk = [pt for g in fp.graphics if g.layer == "F.SilkS" for pt in g.points]
        one, two = (next(p.box for p in fp.pads if p.number == n) for n in "12")
        assert min(x for x, _ in silk) <= one[0] - .26 + 1e-9
        assert max(x for x, _ in silk) < two[2]
        assert max(y for _, y in silk) >= one[3] + .26 - 1e-9 and "pad 1 is the cathode" in fp.description
        fab = next(g for g in fp.graphics if g.layer == "F.Fab")
        assert len(fab.points) == 5
    assert "pad 1" not in chip_part(**CHIP0603, prefix="C").description


def test_molded_part_by_hand():
    """Z = 4.93 + 1 + rss(.35, .1, .05); X = 1.25 - .1 + rss(.4, .1, .05); rounded to .05."""
    fp = molded_part(**SMA, style="SMA", height=2.29)
    assert fp.pattern.x.Z == pytest.approx(6.3) and fp.pattern.x.X == pytest.approx(1.55)
    assert fp.name == "D_SMA" and "DIOM5127X229N" in fp.description
    cap = molded_part(Dim.pm(3.2, .2), Dim.pm(3.2, .2), Dim.pm(1.6, .2), Dim.pm(.8, .3), Dim.pm(1.2, .1), prefix="CP",
                      height=1.8)
    assert cap.name == "CP_EIA-3216-18" and "pad 1 is positive" in cap.description
    assert molded_part(**SMA, leads="gullwing").pattern.x.Z < fp.pattern.x.Z
    with pytest.raises(ValueError):
        molded_part(**SMA, prefix="R")


@pytest.mark.parametrize("size,lead_width,pads", [  # KEMET T491 datasheet, table 2: W, L, S at density A, B, C
    ((3.2, 1.6, .2), 1.2, ((1.35, 2.20, .62), (1.23, 1.80, .82), (1.13, 1.42, .98))),
    ((3.5, 2.8, .2), 2.2, ((2.35, 2.21, .92), (2.23, 1.80, 1.12), (2.13, 1.42, 1.28))),
    ((6.0, 3.2, .3), 2.2, ((2.35, 2.77, 2.37), (2.23, 2.37, 2.57), (2.13, 1.99, 2.73))),
    ((7.3, 4.3, .3), 2.4, ((2.55, 2.77, 3.67), (2.43, 2.37, 3.87), (2.33, 1.99, 4.03)))])
def test_tantalum_pads_match_kemet(size, lead_width, pads):
    length, width, tol = size
    lead = Dim.pm(.8 if length < 4 else 1.3, .3)
    for density, (w, l, s) in zip(Density, pads):
        x = molded_part(Dim.pm(length, tol), Dim.pm(length, tol), Dim.pm(width, tol), lead, Dim.pm(lead_width, .1),
                        prefix="CP", density=density).pattern.exact_x
        assert (x.X, x.length, x.G) == pytest.approx((w, l, s), abs=.015)
