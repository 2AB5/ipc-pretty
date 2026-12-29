from ipc_pretty.__main__ import main


def test_command_line(tmp_path):
    out = ["--out", str(tmp_path)]
    assert main(["bga", "--body", "10+-0.1", "--ball", "0.45:0.55", "--pitch", "0.8", "--grid", "12x12",
                 "--omit", "E5-H8", *out]) == 0
    assert main(["tab", "--style", "SOT-223", "--span", "6.7:7.3", "--body", "3.3:3.7", "--body-y", "6.3:6.7",
                 "--lead-len", "0.75:1.15", "--lead-width", "0.6:0.8", "--tab-len", "0.75:1.15", "--tab-width",
                 "2.9:3.1", "--tab-out", "1.75", "--pitch", "2.3", "--leads", "3", "--tab-number", "2", *out]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["BGA-128_10x10mm_Layout12x12_P0.8mm.kicad_mod",
                                                          "SOT-223-3_TabPin2.kicad_mod"]
