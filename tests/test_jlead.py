from ipc_pretty import Dim, plcc, soj

J28 = dict(body_x=Dim(7.49, 7.75), body_y=Dim(18.29, 18.54), span=Dim(8.38, 8.64), lead_len=Dim(1.6, 1.9),
           lead_width=Dim(.38, .51), pitch=1.27, pins=28)
P44 = dict(body_x=Dim(16.51, 16.66), body_y=Dim(16.51, 16.66), span_x=Dim(17.4, 17.65), span_y=Dim(17.4, 17.65),
           lead_len=Dim(1.8, 2.2), lead_width=Dim(.33, .53), pitch=1.27, pins_x=11, pins_y=11)


def test_soj_by_hand():
    fp = soj(**J28, height=3.76)
    # Z = 8.38 + 2*0.35 + sqrt(0.26^2 + 0.0125) = 9.363; X = 0.38 + 0.06 + sqrt(0.13^2 + 0.0125) = 0.611
    # S = 4.58 to 5.44, narrowed to 5.01 +- 0.2486; G = 5.2586 - 0 - sqrt(0.4972^2 + 0.0125) = 4.749
    assert (fp.pattern.x.Z, fp.pattern.x.G, fp.pattern.x.X) == (9.35, 4.75, .6)
    assert fp.name.startswith("SOJ-28_") and "IPC name SOJ127P" in fp.description


def test_plcc_numbering():
    pads = {p.number: p for p in plcc(**P44).pads}
    # as on TI's FN0044A drawing
    assert pads["1"].x == 0 and pads["1"].y < 0 and pads["2"].x < 0
    assert pads["6"].x == -6.35 and pads["6"].y < 0 and pads["7"].x < -7 and pads["7"].y == -6.35
    assert pads["18"].y > 7 and pads["18"].x == -6.35 and pads["29"].x > 7 and pads["29"].y == 6.35
    assert pads["40"].x == 6.35 and pads["40"].y < 0 and pads["44"].x == 1.27
