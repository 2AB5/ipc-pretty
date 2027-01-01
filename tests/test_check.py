import pytest

from ipc_pretty import Density, Dim, chip_part, compare, dumps, plcc, read_pads, soic, soj, tab_part

J28 = dict(body_x=Dim(7.49, 7.75), body_y=Dim(18.29, 18.54), span=Dim(8.38, 8.64), lead_len=Dim(1.6, 1.9),
           lead_width=Dim(.38, .51), pitch=1.27, pins=28)
P44 = dict(body_x=Dim(16.51, 16.66), body_y=Dim(16.51, 16.66), span_x=Dim(17.4, 17.65), span_y=Dim(17.4, 17.65),
           lead_len=Dim(1.8, 2.2), lead_width=Dim(.33, .53), pitch=1.27, pins_x=11, pins_y=11)
SOT89 = dict(span=Dim(3.94, 4.25), body_x=Dim(2.4, 2.6), body_y=Dim(4.4, 4.6), lead_len=Dim(.8, 1.2),
             lead_width=Dim(.36, .56), tab_len=Dim(2, 3.1), tab_width=Dim(1.4, 1.8), tab_out=.6, pitch=1.5, pins=3,
             joined=2, style="SOT-89")
SO8 = dict(body_x=Dim(3.8, 4), body_y=Dim(4.8, 5), span=Dim(5.8, 6.2), lead_len=Dim(.4, 1.27),
           lead_width=Dim(.31, .51), pitch=1.27, pins=8)


def levels(make, **k):
    return {d: make(**k, density=d) for d in Density}


@pytest.mark.parametrize("make, dims", [(soic, SO8), (plcc, P44), (tab_part, SOT89), (soj, J28)])
def test_own_footprints_pass_the_check(make, dims):
    fits = levels(make, **dims)
    for fp in fits.values():
        match = compare(dumps(fp), fits)
        assert match.ok and not match.lines, match.lines


def test_check_ignores_position_and_rotation():
    fits = levels(soic, **SO8)
    text = "(footprint x " + " ".join(
        f'(pad "{p.number}" smd rect (at {5 + p.y} {7 - p.x} 90) (size {p.w} {p.h}) (layers "F.Cu"))'
        for p in fits[Density.NOMINAL].pads) + ")"
    match = compare(text, fits)
    assert match.ok
    assert (match.pads[0].x, match.pads[0].y) == pytest.approx((-2.475, -1.905))


def test_check_explains_what_is_wrong():
    fits = levels(soic, **SO8)
    text = dumps(fits[Density.NOMINAL])
    short = text.replace("(size 1.95 0.6)", "(size 1.0 0.6)")
    match = compare(short, fits)
    assert not match.ok and match.summary.startswith("0 of 8") and len(match.lines) == 1
    assert "Pads 1-8" in match.lines[0] and "outer edge" in match.lines[0] and "short of Least" in match.lines[0]
    match = compare(text.replace('(pad "8"', '(pad "9"'), fits)
    assert match.lines == ["Missing: 8", "Not in the calculated footprint: 9"] and match.summary.startswith("7 of 8")


def test_check_refuses_the_wrong_file():
    fits = levels(soic, **SO8)
    for text in ("", "hello", "(kicad_pcb (pad", "(kicad_pcb)", "(footprint x)"):
        with pytest.raises(ValueError):
            compare(text, fits)
    with pytest.raises(ValueError, match="pin count"):
        compare(dumps(soj(**J28)), fits)


def test_check_reads_custom_pads_and_skips_holes():
    text = """(footprint "x" (pad "1" smd custom (at 1 0) (size 1 1) (layers "F.Cu") (primitives
        (gr_poly (pts (xy 0.5 -1) (xy 3 -1) (xy 3 1) (xy 0.5 1)) (width 0))))
        (pad "" smd rect (at 0 0) (size 1 1) (layers "F.Paste")) (pad "1" thru_hole circle (at 0 0) (size 1 1)
        (drill 0.3) (layers "*.Cu")))"""
    pad, = read_pads(text)
    assert pad.box == (.5, -1, 4, 1)


def test_check_reads_what_kicad_11_saves():
    text = dumps(soic(**SO8))
    saved = '(kicad_footprint_lib (version 20261031) (generator "kicad_footprint_editor")\n' + text + ")"
    assert read_pads(saved) == read_pads(text)
    with pytest.raises(ValueError):
        read_pads("(kicad_footprint_lib (version 20261031))")


def test_check_from_the_command_line(tmp_path, capsys):
    from ipc_pretty.__main__ import main
    chip = dict(length=Dim(1.5, 1.7), width=Dim(.7, .9), terminal=Dim(.2, .5))
    file = tmp_path / "a.kicad_mod"
    file.write_text(dumps(chip_part(**chip)))
    args = ["chip", "--length", "1.5:1.7", "--width", "0.7:0.9", "--terminal", "0.2:0.5", "--check", str(file)]
    assert main(args) == 0 and "All 2 pads" in capsys.readouterr().out
    file.write_text(dumps(chip_part(Dim(1.9, 2.1), Dim(1.1, 1.4), terminal=Dim(.2, .5))))
    assert main(args) == 1 and "wider than Most" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main([*args[:-1], str(tmp_path / "none.kicad_mod")])
