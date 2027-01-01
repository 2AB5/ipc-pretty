"""Build the most common packages and compare their pads with KiCad's current library.

usage: python tools/common_packages.py <kicad footprints folder> [out folder]
Dimensions are the JEDEC outline limits in mm. KiCad often starts from one maker's drawing instead,
so small differences are expected.
"""
import re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ipc_pretty import (Density, Dim, can_part, chip_part, crystal, melf_part, molded_part, qfn, qfp, save,  # noqa: E402
                        soic)  # noqa: E402

D = Dim
SMALL = dict(body_x=D(1.5, 1.7), body_y=D(2.8, 3.0), span=D(2.6, 3.0), lead_len=D(.3, .6), lead_width=D(.3, .5), pitch=.95)
SC70 = dict(body_x=D(1.15, 1.35), body_y=D(1.8, 2.2), span=D(1.8, 2.4), lead_len=D(.26, .46), lead_width=D(.15, .30), pitch=.65)
MS012 = dict(body_x=D(3.8, 4.0), span=D(5.8, 6.2), lead_len=D(.4, 1.27), lead_width=D(.31, .51), pitch=1.27)
MS013 = dict(body_x=D(7.4, 7.6), span=D(9.97, 10.63), lead_len=D(.4, 1.27), lead_width=D(.31, .51), pitch=1.27)
MO153 = dict(style="TSSOP", body_x=D(4.3, 4.5), span=D(6.2, 6.6), lead_len=D(.45, .75), lead_width=D(.19, .30), pitch=.65)
MO150 = dict(style="SSOP", body_x=D(5.0, 5.6), span=D(7.4, 8.2), lead_len=D(.55, .95), lead_width=D(.22, .38), pitch=.65)
MO187 = dict(style="MSOP", body_x=D(2.9, 3.1), body_y=D(2.9, 3.1), span=D(4.75, 5.05), lead_len=D(.4, .8))


def sot(library, **k):
    return "Package_TO_SOT_SMD", library, lambda d: soic(**k, density=d, name=library)


def so(library, length, pins, base, **k):
    k = {**base, "pins": pins, **k}
    if length:
        k["body_y"] = D(length - .1, length + .1)
    return "Package_SO", library, lambda d: soic(**k, density=d)


def quad(pins, body, pitch, lo, hi):
    name = f"LQFP-{pins}_{body}x{body}mm_P{pitch}mm"
    b, s = D(body - .1, body + .1), D(body + 1.8, body + 2.2)
    return "Package_QFP", name, lambda d: qfp(b, b, s, s, D(.45, .75), D(lo, hi), pitch, pins // 4, pins // 4,
                                              style="LQFP", density=d)


def flat(kind, pins, x, y, pitch, ep, lo, hi, length=(.3, .5)):
    name = f"{kind}-{pins}-1EP_{x}x{y}mm_P{pitch}mm_EP{ep[0]:g}x{ep[1]:g}mm"
    per = (0, pins // 2) if kind == "DFN" else (pins // 4, pins // 4)
    return "Package_DFN_QFN", name, lambda d: qfn(D(x - .1, x + .1), D(y - .1, y + .1), D(*length), D(lo, hi), pitch, *per,
                                                  ep=ep, density=d)


def chip(prefix, code, length, width, terminal, tol=.1):
    name = f"{prefix}_{code}Metric"
    folder = {"R": "Resistor_SMD", "C": "Capacitor_SMD", "L": "Inductor_SMD", "D": "Diode_SMD", "LED": "LED_SMD"}[prefix]
    return folder, name, lambda d: chip_part(D(length - tol, length + tol), D(width - tol, width + tol),
                                             terminal=D(*terminal), prefix=prefix, density=d)


def diode(name, *dims, **k):
    return "Diode_SMD", f"D_{name}", lambda d: molded_part(*(D(*v) for v in dims), style=name, density=d, **k)


def tantalum(name, length, width, tol, lead, lead_width):
    body = D(length - tol, length + tol)
    return "Capacitor_Tantalum_SMD", f"CP_EIA-{name}", lambda d: molded_part(
        body, body, D(width - tol, width + tol), D(*lead), D(lead_width - .1, lead_width + .1), prefix="CP", density=d)


def melf(folder, name, *dims):
    return folder, name, lambda d: melf_part(*(D(*v) for v in dims), prefix=name[0], density=d)


def electrolytic(name, base, span, lead, width, diameter, height):
    b = D(base - .2, base + .2)
    return "Capacitor_SMD", f"CP_Elec_{name}", lambda d: can_part(
        D(span - .3, span + .3), b, b, D(lead - .2, lead + .2), D(*width), can=diameter, height=height, density=d)


def ceramic(x, y, tx, ty):
    code = f"{int(x * 10 + .01)}{int(y * 10 + .01)}"
    return "Crystal", f"Crystal_SMD_{code}-4Pin_{x:.1f}x{y:.1f}mm", lambda d: crystal(
        D(x - .1, x + .1), D(y - .1, y + .1), D(tx - .1, tx + .1), D(ty - .1, ty + .1), density=d)


PACKAGES = [
    sot("SOT-23", body_x=D(1.2, 1.4), body_y=D(2.8, 3.04), span=D(2.1, 2.64), lead_len=D(.4, .6), lead_width=D(.3, .5),
        pitch=.95, pins=6, omit=(2, 4, 6)),
    sot("SOT-23-5", **SMALL, pins=6, omit=(5,)), sot("SOT-23-6", **SMALL, pins=6),
    sot("SOT-23-8", **{**SMALL, "pitch": .65, "lead_width": D(.22, .38)}, pins=8),
    sot("SOT-323_SC-70", **{**SC70, "lead_width": D(.2, .4)}, pins=6, omit=(2, 4, 6)),
    sot("SOT-353_SC-70-5", **SC70, pins=6, omit=(5,)), sot("SOT-363_SC-70-6", **SC70, pins=6),
    so("SOIC-8_3.9x4.9mm_P1.27mm", 4.9, 8, MS012), so("SOIC-14_3.9x8.7mm_P1.27mm", 8.65, 14, MS012),
    so("SOIC-16_3.9x9.9mm_P1.27mm", 9.9, 16, MS012), so("SOIC-16W_7.5x10.3mm_P1.27mm", 10.3, 16, MS013),
    so("SOIC-18W_7.5x11.6mm_P1.27mm", 11.55, 18, MS013), so("SOIC-20W_7.5x12.8mm_P1.27mm", 12.8, 20, MS013),
    so("SOIC-24W_7.5x15.4mm_P1.27mm", 15.4, 24, MS013), so("SOIC-28W_7.5x17.9mm_P1.27mm", 17.9, 28, MS013),
    so("TSSOP-8_4.4x3mm_P0.65mm", 3, 8, MO153), so("TSSOP-14_4.4x5mm_P0.65mm", 5, 14, MO153),
    so("TSSOP-16_4.4x5mm_P0.65mm", 5, 16, MO153), so("TSSOP-20_4.4x6.5mm_P0.65mm", 6.5, 20, MO153),
    so("TSSOP-24_4.4x7.8mm_P0.65mm", 7.8, 24, MO153), so("TSSOP-28_4.4x9.7mm_P0.65mm", 9.7, 28, MO153),
    so("MSOP-8_3x3mm_P0.65mm", 0, 8, MO187, pitch=.65, lead_width=D(.22, .38)),
    so("MSOP-10_3x3mm_P0.5mm", 0, 10, MO187, pitch=.5, lead_width=D(.17, .27)),
    so("SSOP-20_5.3x7.2mm_P0.65mm", 7.2, 20, MO150), so("SSOP-28_5.3x10.2mm_P0.65mm", 10.2, 28, MO150),
    quad(32, 7, .8, .30, .45), quad(44, 10, .8, .30, .45), quad(48, 7, .5, .17, .27), quad(64, 10, .5, .17, .27),
    quad(80, 12, .5, .17, .27), quad(100, 14, .5, .17, .27), quad(144, 20, .5, .17, .27), quad(176, 24, .5, .17, .27),
    flat("QFN", 16, 3, 3, .5, (1.7, 1.7), .18, .30), flat("QFN", 16, 4, 4, .65, (2.1, 2.1), .25, .35, (.45, .65)),
    flat("QFN", 20, 4, 4, .5, (2.5, 2.5), .18, .30), flat("QFN", 24, 4, 4, .5, (2.6, 2.6), .18, .30),
    flat("QFN", 28, 5, 5, .5, (3.35, 3.35), .18, .30), flat("QFN", 32, 5, 5, .5, (3.1, 3.1), .18, .30),
    flat("QFN", 40, 6, 6, .5, (4.6, 4.6), .18, .30), flat("QFN", 48, 7, 7, .5, (5.6, 5.6), .18, .30),
    flat("QFN", 56, 7, 7, .4, (5.6, 5.6), .15, .25), flat("QFN", 64, 9, 9, .5, (7.15, 7.15), .18, .30),
    flat("DFN", 6, 2, 2, .65, (1, 1.6), .25, .35, (.2, .4)), flat("DFN", 8, 3, 3, .5, (1.66, 2.38), .18, .30),
    flat("DFN", 10, 3, 3, .5, (1.65, 2.38), .18, .30),
    *(chip(p, *size) for p in ("R", "C", "L", "D", "LED") for size in (
        ("0201_0603", .6, .3, (.1, .2), .03), ("0402_1005", 1.0, .5, (.15, .35), .05),
        ("0603_1608", 1.6, .8, (.2, .5)), ("0805_2012", 2.0, 1.25, (.25, .65)), ("1206_3216", 3.2, 1.6, (.3, .7), .15),
        ("1210_3225", 3.2, 2.5, (.3, .7), .15), ("2512_6332", 6.3, 3.2, (.4, .8), .15))),
    # Vishay SMA and SMB, MCC SOD-123, KEMET T491
    diode("SMA", (4.93, 5.28), (3.99, 4.50), (2.54, 2.79), (.76, 1.52), (1.25, 1.65)),
    diode("SMB", (5.21, 5.59), (4.06, 4.57), (3.30, 3.94), (.76, 1.52), (1.95, 2.20)),
    diode("SOD-123", (3.55, 3.85), (2.55, 2.85), (1.50, 1.75), (.15, .45), (.45, .65), leads="gullwing"),
    tantalum("3216-18_Kemet-A", 3.2, 1.6, .2, (.5, 1.0), 1.2), tantalum("3528-21_Kemet-B", 3.5, 2.8, .2, (.5, .9), 2.2),
    tantalum("6032-28_Kemet-C", 6.0, 3.2, .3, (1.0, 1.6), 2.2), tantalum("7343-31_Kemet-D", 7.3, 4.3, .3, (1.0, 1.6), 2.4),
    # Vishay LL4148 and MELF resistors, Diodes Inc. flat leads, Panasonic capacitors, typical crystals
    melf("Diode_SMD", "D_MiniMELF", (3.3, 3.7), (1.35, 1.6), (.25, .4)),
    melf("Resistor_SMD", "R_MicroMELF_MMU-0102", (2.1, 2.2), (1.0, 1.1), (.35, .45)),
    melf("Resistor_SMD", "R_MiniMELF_MMA-0204", (3.4, 3.6), (1.25, 1.4), (.65, .85)),
    melf("Resistor_SMD", "R_MELF_MMB-0207", (5.65, 5.8), (2.0, 2.2), (1.0, 1.2)),
    diode("SOD-123F", (3.3, 3.7), (2.6, 2.8), (1.7, 1.9), (.35, .85), (.8, 1.05), leads="flat"),
    sot("SOT-563", body_x=D(1.1, 1.3), body_y=D(1.5, 1.7), span=D(1.5, 1.7), lead_len=D(.1, .3), lead_width=D(.15, .3),
        pitch=.5, pins=6, leads="flat"),
    electrolytic("6.3x5.4", 6.6, 7.5, 2.4, (.55, .75), 6.3, 5.4),
    electrolytic("8x10.5", 8.3, 9.7, 3.4, (.7, 1.1), 8, 10.5), electrolytic("10x10.5", 10.3, 11.7, 3.5, (.7, 1.1), 10, 10.5),
    ceramic(2, 1.6, .6, .5), ceramic(2.5, 2, .75, .65), ceramic(3.2, 2.5, .9, .8), ceramic(5, 3.2, 1.2, 1.0),
]
NUM = r"-?[\d.]+"
PAD = re.compile(rf'\(pad "([^"]+)" smd \w+\s+\(at ({NUM}) ({NUM})(?: ({NUM}))?\)\s+\(size ({NUM}) ({NUM})\)')


def library_pads(path):
    pads = {}
    for n, x, y, turn, w, h in PAD.findall(path.read_text(encoding="utf-8")):
        w, h = (h, w) if round(float(turn or 0)) % 180 else (w, h)
        pads.setdefault(n, tuple(map(float, (x, y, w, h))))
    return pads


def main(library, out=None):
    print("Largest difference of any pad edge from KiCad's library, in mm (pins only, density N)\n")
    counts = {}
    for folder, name, make in PACKAGES:
        fps = {d: make(d) for d in Density}
        if out:
            for d, fp in fps.items():
                fp.name = f"{name}_{d.value}"
                save(fp, out, overwrite=True)
        path = Path(library) / f"{folder}.pretty" / f"{name}.kicad_mod"
        if not path.exists():
            verdict, worst = "not in the library", None
        else:
            theirs = library_pads(path)
            ours = {p.number: (p.x, p.y, p.w, p.h) for p in fps[Density.NOMINAL].pads if "F.Paste" in p.layers and p.number}
            names = [n for n in ours if n in theirs]
            worst = max(abs((ours[n][i] + s * ours[n][i + 2] / 2) - (theirs[n][i] + s * theirs[n][i + 2] / 2))
                        for n in names for i in (0, 1) for s in (-1, 1))
            same_pins = set(ours) == set(theirs) - {str(len(ours) + 1)}
            verdict = "OTHER PIN NUMBERS" if not same_pins else \
                "same" if worst < .006 else "close" if worst <= .1 + 1e-9 else "different"
        counts[verdict] = counts.get(verdict, 0) + 1
        print(f"{name:48} {verdict:19} {'' if worst is None else f'{worst:.3f}'}")
    print("\n" + ", ".join(f"{k}: {v}" for k, v in counts.items()), f"of {len(PACKAGES)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
