"""Compare with the land patterns that chip makers print on their own package drawings.

usage: python tools/compare_vendor.py [out.pretty]

Dimensions were read from the text of each drawing. TI prints row spacing centre to centre;
ADI (former Linear Technology drawings) prints the outer and inner edges. MACOM (application note
S2083, table 1) gives the pad length L inward from the package edge and lets the copper run on
outward; there Z is the solderable edge, 0.18 mm outside the package where the solder mask starts.
MACOM bodies are basic dimensions, so +/-0.10 mm is assumed. Vishay prints the gap G, the pad length Y and the
width X for reflow. Panasonic prints the gap a, the pad length b and the width c. Diodes Inc. prints all edges.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ipc_pretty import Density, Dim, can_part, melf_part, molded_part, plcc, qfn, qfp, save, soic, tab_part


def centre(c, length, x):
    return c + length, c - length, x


def edges(z, g, x):
    return z, g, x


def s2083(body, inward, x):
    return body + 2 * .18, body - 2 * inward, x


def sq(lo, hi):
    return dict(body_x=Dim(lo, hi), body_y=Dim(lo, hi))


DCY = dict(span=Dim(6.7, 7.3), body_x=Dim(3.3, 3.7), body_y=Dim(6.3, 6.7), lead_len=Dim(.75, 1.15),
           lead_width=Dim(.66, .84), tab_len=Dim(.75, 1.15), tab_width=Dim(2.9, 3.1), tab_out=1.75, pitch=2.3, pins=3)
KVU = dict(span=Dim(9.40, 10.41), body_x=Dim(5.97, 6.22), body_y=Dim(6.35, 6.70), lead_len=Dim(1.40, 1.78),
           lead_width=Dim(.635, .89), tab_len=Dim(5.21, 5.72), tab_width=Dim(4.953, 5.46), tab_out=1.08, pitch=2.29,
           pins=3, omit=(2,))
PK = dict(span=Dim(3.94, 4.25), body_x=Dim(2.4, 2.6), body_y=Dim(4.4, 4.6), lead_len=Dim(.8, 1.2),
          lead_width=Dim(.36, .56), tab_len=Dim(2.0, 3.1), tab_width=Dim(1.4, 1.8), tab_out=.6, pitch=1.5, pins=3, joined=2)

# maker, drawing, function, inputs, printed land pattern as Z, G, X
PARTS = [
    ("TI", "RGT0016C 4222419/E", qfn, dict(**sq(2.9, 3.1), lead_len=Dim(.3, .5), lead_width=Dim(.18, .30), pitch=.5,
     pins_x=4, pins_y=4, ep=(1.68, 1.68)), centre(2.8, .6, .24)),
    ("TI", "RGE0024H 4219016/A", qfn, dict(**sq(3.9, 4.1), lead_len=Dim(.28, .48), lead_width=Dim(.18, .30), pitch=.5,
     pins_x=6, pins_y=6, ep=(2.7, 2.7)), centre(3.825, .58, .24)),
    ("TI", "DSG0008A 4218900/E", qfn, dict(**sq(1.9, 2.1), lead_len=Dim(.2, .4), lead_width=Dim(.18, .32), pitch=.5,
     pins_x=0, pins_y=4, ep=(.9, 1.6)), centre(1.9, .5, .25)),
    ("TI", "D0008A 4214825/C", soic, dict(body_x=Dim(3.81, 3.98), body_y=Dim(4.81, 5.0), span=Dim(5.80, 6.19),
     lead_len=Dim(.41, 1.27), lead_width=Dim(.31, .51), pitch=1.27, pins=8), centre(5.4, 1.55, .6)),
    ("TI", "DDA0008D 4218820/A", soic, dict(body_x=Dim(3.8, 4.0), body_y=Dim(4.8, 5.0), span=Dim(5.8, 6.2),
     lead_len=Dim(.40, 1.27), lead_width=Dim(.31, .51), pitch=1.27, pins=8, ep=(2.95, 4.9),
     ep_mask=(2.287, 2.287), style="HSOIC"),
     centre(5.4, 1.55, .6)),
    ("TI", "PW0008A 4221848/A", soic, dict(body_x=Dim(4.3, 4.5), body_y=Dim(2.9, 3.1), span=Dim(6.2, 6.6),
     lead_len=Dim(.50, .75), lead_width=Dim(.19, .30), pitch=.65, pins=8, style="TSSOP"), centre(5.8, 1.5, .45)),
    ("TI", "PW0016A 4220204/A", soic, dict(body_x=Dim(4.3, 4.5), body_y=Dim(4.9, 5.1), span=Dim(6.2, 6.6),
     lead_len=Dim(.50, .75), lead_width=Dim(.19, .30), pitch=.65, pins=16, style="TSSOP"), centre(5.8, 1.5, .45)),
    ("TI", "DCT0008A 4220784/D", soic, dict(**sq(2.9, 3.1), span=Dim(3.95, 4.25), lead_len=Dim(.2, .6),
     lead_width=Dim(.15, .30), pitch=.65, pins=8, style="SSOP"), centre(3.8, 1.1, .4)),
    ("TI", "PFB0048A 4215157/A", qfp, dict(**sq(6.8, 7.2), span_x=Dim(8.8, 9.2), span_y=Dim(8.8, 9.2),
     lead_len=Dim(.45, .75), lead_width=Dim(.17, .27), pitch=.5, pins_x=12, pins_y=12, style="TQFP"),
     centre(8.5, 1.35, .25)),
    ("ADI", "UD16 05-08-1691", qfn, dict(**sq(2.9, 3.1), lead_len=Dim(.3, .5), lead_width=Dim(.2, .3), pitch=.5,
     pins_x=4, pins_y=4, ep=(1.45, 1.45)), edges(3.5, 2.1, .25)),
    ("ADI", "UD20 05-08-1720", qfn, dict(**sq(2.9, 3.1), lead_len=Dim(.3, .5), lead_width=Dim(.15, .25), pitch=.4,
     pins_x=5, pins_y=5, ep=(1.65, 1.65)), edges(3.5, 2.1, .20)),
    ("ADI", "UF16 05-08-1692", qfn, dict(**sq(3.9, 4.1), lead_len=Dim(.45, .65), lead_width=Dim(.25, .35), pitch=.65,
     pins_x=4, pins_y=4, ep=(2.15, 2.15)), edges(4.35, 2.9, .30)),
    ("ADI", "UF24 05-08-1697", qfn, dict(**sq(3.9, 4.1), lead_len=Dim(.3, .5), lead_width=Dim(.2, .3), pitch=.5,
     pins_x=6, pins_y=6, ep=(2.45, 2.45)), edges(4.5, 3.1, .25)),
    ("ADI", "UE12 05-08-1695", qfn, dict(body_x=Dim(2.9, 3.1), body_y=Dim(3.9, 4.1), lead_len=Dim(.3, .5),
     lead_width=Dim(.2, .3), pitch=.5, pins_x=0, pins_y=6, ep=(1.7, 3.3)), edges(3.6, 2.2, .25)),
    ("ADI", "MS8 05-08-1660", soic, dict(**sq(2.898, 3.102), span=Dim(4.748, 5.052), lead_len=Dim(.378, .682),
     lead_width=Dim(.22, .38), pitch=.65, pins=8, style="MSOP"), edges(5.10, 3.325, .42)),
    ("ADI", "S8 05-08-1610", soic, dict(body_x=Dim(3.810, 3.988), body_y=Dim(4.801, 5.004), span=Dim(5.791, 6.197),
     lead_len=Dim(.406, 1.27), lead_width=Dim(.355, .483), pitch=1.27, pins=8), edges(6.223, 4.064, .762)),
    ("ADI", "G16 05-08-1640", soic, dict(body_x=Dim(5.0, 5.6), body_y=Dim(5.9, 6.5), span=Dim(7.4, 8.2),
     lead_len=Dim(.55, .95), lead_width=Dim(.22, .38), pitch=.65, pins=16, style="SSOP"), edges(8.0, 5.5, .42)),
    ("MACOM", "MAAL-011216 16-lead", qfn, dict(**sq(2.9, 3.1), lead_len=Dim(.25, .35), lead_width=Dim(.20, .30),
     pitch=.5, pins_x=4, pins_y=4, ep=(1.7, 1.7)), s2083(3, .45, .28)),
    ("MACOM", "MAMX-011148 12-lead", qfn, dict(**sq(2.9, 3.1), lead_len=Dim(.35, .45), lead_width=Dim(.20, .30),
     pitch=.5, pins_x=3, pins_y=3, ep=(1.5, 1.5)), s2083(3, .65, .28)),
    ("MACOM", "MAAP-011246 32-lead", qfn, dict(**sq(4.9, 5.1), lead_len=Dim(.40, .60), lead_width=Dim(.12, .28),
     pitch=.5, pins_x=8, pins_y=8, ep=(3.0, 3.0)), s2083(5, .50, .28)),
    # Leads and tab are printed separately. TI gives only the smallest foot (DCY) or tab length (KVU), so the
    # largest is assumed to be about 0.4 to 0.5 mm more.
    ("TI", "DCY0004A 4214843/C", tab_part, DCY, centre(5.8, 2.15, .95)),
    ("TI", "DCY0004A tab", tab_part, DCY, centre(5.8, 2.15, 3.25)),
    ("TI", "KVU0003A 4218915/A", tab_part, KVU, edges(11.15, 5.65, 1.0)),
    ("TI", "KVU0003A tab", tab_part, KVU, edges(11.15, -1.15, 5.55)),
    ("TI", "PK SOT-89", tab_part, PK, edges(5.5, 2.5, 1.0)),
    # The lead length is the span minus the 14.79 to 16.20 mm between the contact points, taken as 1.8 to 2.2.
    ("TI", "FN0044A 4215154/A", plcc, dict(**sq(16.51, 16.66), span_x=Dim(17.40, 17.65), span_y=Dim(17.40, 17.65),
     lead_len=Dim(1.8, 2.2), lead_width=Dim(.33, .53), pitch=1.27, pins_x=11, pins_y=11), centre(16.2, 2.35, .75)),
    # Uneven rows. The printed spacing is for the left and right columns.
    ("TI", "RGY0016A 4225140/A", qfn, dict(body_x=Dim(3.35, 3.65), body_y=Dim(3.85, 4.15), lead_len=Dim(.3, .5),
     lead_width=Dim(.18, .30), pitch=.5, pitch_x=1.5, pins_x=2, pins_y=6, pin1_top=True, ep=(2.05, 2.55)),
     centre(3.3, .6, .24)),
    ("TI", "RHL0024A 4225250/C", qfn, dict(body_x=Dim(3.4, 3.6), body_y=Dim(5.4, 5.6), lead_len=Dim(.3, .5),
     lead_width=Dim(.18, .30), pitch=.5, pitch_x=1.5, pins_x=2, pins_y=10, pin1_top=True, ep=(2.05, 4.05)),
     centre(3.3, .6, .24)),
    # Terminals set back from the edge. The datasheet prints pad length and width but not the span;
    # 3.8 was scaled from the drawing, so take it as +/-0.05.
    ("MACOM", "MAAM-011324 16-lead", qfn, dict(**sq(2.9, 3.1), lead_len=Dim(.265, .285), lead_width=Dim(.24, .26),
     pitch=.5, pins_x=4, pins_y=4, ep=(1.6, 1.6), setback=Dim(.115, .135)), edges(3.8, 2.2, .25)),
    ("Vishay", "MMU0102 MELF", melf_part, dict(length=Dim(2.1, 2.2), diameter=Dim(1.0, 1.1), terminal=Dim(.35, .45),
     prefix="R"), edges(2.7, 1.1, 1.3)),
    ("Vishay", "MMA0204 MELF", melf_part, dict(length=Dim(3.4, 3.6), diameter=Dim(1.25, 1.4), terminal=Dim(.65, .85),
     prefix="R"), edges(4.1, 1.7, 1.6)),
    ("Vishay", "MMB0207 MELF", melf_part, dict(length=Dim(5.65, 5.8), diameter=Dim(2.0, 2.2), terminal=Dim(1.0, 1.2),
     prefix="R"), edges(6.6, 3.2, 2.4)),
    # Only the largest overall length is given, 7.8 mm; 0.6 mm less is assumed for the smallest.
    ("Panasonic", "D 6.3x6.1 mm", can_part, dict(span=Dim(7.2, 7.8), body_x=Dim(6.4, 6.8), body_y=Dim(6.4, 6.8),
     lead_len=Dim(2.2, 2.6), lead_width=Dim(.55, .75), can=6.3, height=6.1), edges(8.2, 1.8, 1.6)),
    ("Diodes", "SOT563", soic, dict(body_x=Dim(1.1, 1.3), body_y=Dim(1.5, 1.7), span=Dim(1.5, 1.7),
     lead_len=Dim(.1, .3), lead_width=Dim(.15, .30), pitch=.5, pins=6, style="SOT-563", leads="flat"),
     edges(1.94, .6, .3)),
    ("Diodes", "SOD123F", molded_part, dict(span=Dim(3.3, 3.7), body_x=Dim(2.6, 2.8), body_y=Dim(1.7, 1.9),
     lead_len=Dim(.35, .85), lead_width=Dim(.8, 1.05), leads="flat"), edges(4.2, 1.52, 1.8)),
    ("Diodes", "POWERDI5060-8 leads", tab_part, dict(span=Dim(6.05, 6.25), body_x=Dim(6.05, 6.25),
     body_y=Dim(5.05, 5.25), lead_len=Dim(.38, .71), lead_width=Dim(.33, .51), tab_len=Dim(3.99, 4.39),
     tab_width=Dim(3.9, 4.25), tab_out=0, pitch=1.27, pins=4, leads="nolead"), edges(6.61, 4.07, .61)),
]


def land(drawing, fp):
    return fp.pattern.tab if drawing.endswith(" tab") else fp.pattern.x


def rows():
    for maker, drawing, make, inputs, ref in PARTS:
        fits = {d: make(**inputs, density=d, name=drawing.split()[0]) for d in Density}
        yield maker, drawing, inputs, ref, fits


if __name__ == "__main__":
    print(f"{'part':28}{'maker  Z     G     X':>22}   {'ipc_pretty N Z  G     X':>22}   {'dZ':>6}{'dG':>6}{'dX':>6}"
          f"{'dZ M':>7}{'dZ L':>7}")
    for maker, drawing, inputs, ref, fits in rows():
        lands = {d: (q.Z, q.G, q.X) for d, q in ((d, land(drawing, f)) for d, f in fits.items())}
        n = lands[Density.NOMINAL]
        print(f"{maker + ' ' + drawing:28}" + "".join(f"{v:7.3f}" for v in ref) + "    " +
              "".join(f"{v:7.3f}" for v in n) + "    " + "".join(f"{a - b:+6.2f}" for a, b in zip(n, ref)) +
              f"{lands[Density.MOST][0] - ref[0]:+7.2f}{lands[Density.LEAST][0] - ref[0]:+7.2f}  " +
              "; ".join(fits[Density.NOMINAL].warnings))
        if len(sys.argv) > 1:
            save(fits[Density.NOMINAL], sys.argv[1], overwrite=True)
