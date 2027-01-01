"""Compare through-hole footprints with TI's board layouts and KiCad's library.

usage: python tools/compare_holes.py <kicad-footprints>
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ipc_pretty import Dim, Density
from ipc_pretty.check import _copper, read_pads
from ipc_pretty.rf import board_connector
from ipc_pretty.through_hole import axial, dual, header, metal_can, radial, transistor

DIP = dict(lead_width=Dim(.36, .56), lead_thick=Dim(.20, .36), pitch=2.54)
PIN = dict(lead=Dim(.61, .67), pitch=2.54)
TO92 = dict(body_x=Dim(4.44, 5.21), body_y=Dim(3.17, 4.19), lead_width=Dim(.38, .55), lead_thick=Dim(.35, .43), mount="round",
            style="TO-92")
TO220 = dict(body_x=Dim(9.96, 10.36), body_y=Dim(4.4, 4.7), lead_width=Dim(.77, .90), lead_thick=Dim(.34, .47), pitch=2.54)
TO46 = dict(body_x=Dim(5.32, 5.56), lead=Dim(.407, .483), circle=2.54, pins=3, style="TO-46")

SMA = dict(pin=Dim(1.22, 1.32), leg=Dim(.97, 1.07), spacing=5.08)

# Drawing, function, package dimensions, then the printed pads: positions, hole, width and height.
TI = [
    ("KCS0003B TO-220", transistor, TO220, [(0, 0), (2.54, 0), (5.08, 0)], 1.2, 1.7, 1.7),
    ("LP0003A TO-92", transistor, dict(TO92, pitch=1.27), [(0, 0), (1.27, 0), (2.54, 0)], .85, 1.07, 1.5),
    ("LP0003A formed leads", transistor, dict(TO92, pitch=2.6), [(0, 0), (2.6, 0), (5.2, 0)], .9, 1.4, 1.4),
    ("NDV0003H TO-46", metal_can, TO46, [(0, 0), (1.27, 1.27), (2.54, 0)], .7, 1.2, 1.2),
]
KICAD = [
    ("Package_DIP/DIP-8_W7.62mm", dual, dict(DIP, body_x=Dim(6.1, 6.6), body_y=Dim(9.02, 9.9), pins=8)),
    ("Package_DIP/DIP-40_W15.24mm", dual, dict(DIP, body_x=Dim(13.5, 14), body_y=Dim(51.5, 52.5), pins=40, row=15.24)),
    ("Package_SIP/SIP-8_19x3mm_P2.54mm", dual, dict(DIP, body_x=Dim(2.8, 3.2), body_y=Dim(19, 21), pins=8, rows=1)),
    ("Oscillator/Oscillator_DIP-14", dual, dict(body_x=Dim(12.6, 13), body_y=Dim(20.4, 20.8), lead_width=Dim(.4, .5),
     lead_thick=Dim(.4, .5), pitch=2.54, pins=14, omit=(2, 3, 4, 5, 6, 9, 10, 11, 12, 13))),
    ("Connector_PinHeader_2.54mm/PinHeader_1x04_P2.54mm_Vertical", header, dict(PIN, pins=4)),
    ("Connector_PinHeader_2.54mm/PinHeader_2x05_P2.54mm_Vertical", header, dict(PIN, pins=5, rows=2)),
    ("Connector_PinHeader_2.54mm/PinHeader_2x05_P2.54mm_Horizontal", header, dict(PIN, pins=5, rows=2, angled=True)),
    ("Connector_PinSocket_2.54mm/PinSocket_2x05_P2.54mm_Vertical", header, dict(PIN, pins=5, rows=2, kind="PinSocket")),
    ("Connector_PinSocket_2.54mm/PinSocket_2x05_P2.54mm_Horizontal", header,
     dict(PIN, pins=5, rows=2, kind="PinSocket", angled=True, body_x=8.51)),
    ("Connector_IDC/IDC-Header_2x05_P2.54mm_Vertical", header,
     dict(PIN, pins=5, rows=2, kind="BoxHeader", body_x=8.9, body_y=20.36)),
    ("Resistor_THT/R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", axial,
     dict(length=Dim(6, 6.6), diameter=Dim(2.3, 2.5), lead=Dim(.55, .65))),
    ("Diode_THT/D_DO-41_SOD81_P12.70mm_Horizontal", axial,
     dict(length=Dim(4.1, 5.2), diameter=Dim(2, 2.7), lead=Dim(.7, .86), prefix="D")),
    ("Capacitor_THT/CP_Radial_D5.0mm_P2.00mm", radial, dict(body_x=Dim(4.8, 5.3), lead_width=Dim(.45, .55), pitch=2)),
    ("Capacitor_THT/CP_Radial_D10.0mm_P5.00mm", radial, dict(body_x=Dim(9.8, 10.5), lead_width=Dim(.55, .65), pitch=5)),
    ("LED_THT/LED_D5.0mm", radial, dict(body_x=Dim(4.8, 5.2), lead_width=Dim(.45, .55), lead_thick=Dim(.45, .55), pitch=2.54,
     prefix="LED")),
    ("Crystal/Crystal_HC49-4H_Vertical", radial, dict(body_x=Dim(11, 11.1), body_y=Dim(4.5, 4.7), shape="oval",
     lead_width=Dim(.40, .46), pitch=4.88, prefix="Y")),
    ("Package_TO_SOT_THT/TO-220-3_Vertical", transistor, TO220),
    ("Package_TO_SOT_THT/TO-247-3_Vertical", transistor, dict(body_x=Dim(15.5, 16.1), body_y=Dim(4.8, 5.2),
     lead_width=Dim(1.0, 1.4), lead_thick=Dim(.55, .68), pitch=5.45, style="TO-247")),
    ("Package_TO_SOT_THT/TO-92_Inline", transistor, dict(TO92, pitch=1.27)),
    ("Package_TO_SOT_THT/TO-92", transistor, dict(TO92, pitch=1.27, stagger=1.27)),
    ("Package_TO_SOT_THT/TO-39-3", metal_can, dict(body_x=Dim(8.5, 9.4), lead=Dim(.41, .53), circle=5.08, pins=3)),
    ("Package_TO_SOT_THT/TO-99-8", metal_can, dict(body_x=Dim(8.5, 9.4), lead=Dim(.41, .53), circle=5.84, pins=8)),
    ("Connector_Coaxial/SMA_Wurth_60312002114503_Vertical", board_connector, SMA),
    ("Connector_Coaxial/SMA_Amphenol_901-144_Vertical", board_connector, SMA),
    ("Connector_Coaxial/SMA_Molex_73251-2200_Horizontal", board_connector, dict(SMA, angled=True)),
]


def levels(make, sizes):
    return [make(**sizes, density=d) for d in Density]


def line(name, fits, off, hole, w, h):
    pads = [_copper(fp)[-1] for fp in fits]
    own = "  ".join(f"{q.drill:.2f} {min(q.w, q.h):.2f}x{max(q.w, q.h):.2f}" for q in pads)
    fits_hole = pads[2].drill - .05 - 1e-9 <= hole <= pads[0].drill + .05 + 1e-9
    return f"{name[:46]:47}{off:6.3f}   {hole:.2f} {min(w, h):.2f}x{max(w, h):.2f}   {own}   {'' if fits_hole else 'hole '}"


def rows(library=None):
    for name, make, sizes, places, hole, w, h in TI:
        fits = levels(make, sizes)
        off = max(abs(a - b) for q, place in zip(fits[1].pads, places) for a, b in zip((q.x, q.y), place))
        yield line("TI " + name, fits, off, hole, w, h)
    for path, make, sizes in KICAD if library else ():
        fits = levels(make, sizes)
        folder, name = path.split("/")
        theirs = read_pads((Path(library) / f"{folder}.pretty" / f"{name}.kicad_mod").read_text(encoding="utf-8"), holes=True)
        ours = _copper(fits[1])
        assert sorted(q.number for q in theirs) == sorted(q.number for q in ours), name
        # Pin 1 is at the origin in both, but KiCad draws some parts lying down.
        off = min(max(min(math.hypot(a * q.x - b * q.y - o.x, b * q.x + a * q.y - o.y) for o in ours if o.number == q.number)
                      for q in theirs)
                  for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1)))
        yield line("KiCad " + name, fits, off, theirs[-1].drill, theirs[-1].w, theirs[-1].h)


if __name__ == "__main__":
    print(f"{'hole and pad, mm':47}{'off':>6}   {'theirs':14}   {'ours: M':16}{'N':16}{'L':14}   outside M to L")
    print(*rows(sys.argv[1] if len(sys.argv) > 1 else None), sep="\n")
