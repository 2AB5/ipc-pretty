"""Command line: python -m ipc_pretty --help"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .check import compare
from .dims import Dim
from .footprint import (CHIP_KINDS, MOLDED_KINDS, PASTE_COVERAGE, VIA_DRILL, Vias, bga, can_part, chip_part, crystal,
                        melf_part, molded_part, qfn, qfp,
                        plcc, soic, soj, tab_part)
from .forms import FAMILIES, FROM_FORM, build
from .goals import Density
from .kicad_mod import save


def dim(text: str) -> Dim:
    """2.9:3.1 (min:max), 2.9:3:3.1 (min:nominal:max), 3+-0.1, or 3 (exact)."""
    try:
        if "+-" in text:
            nom, tol = map(float, text.split("+-"))
            return Dim.pm(nom, tol)
        v = [float(x) for x in text.split(":")]
        if len(v) == 1:
            return Dim.exact(v[0])
        if len(v) == 2:
            return Dim(*v)
        lo, nom, hi = v
        return Dim(lo, hi, nom)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"{text!r}: {e}") from None


def pair(kind):
    def parse(text: str):
        try:
            v = [kind(x) for x in text.lower().split("x")]
            a, b = v * 2 if len(v) == 1 else v
            return a, b
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r}: expected one value or AxB") from None
    return parse


def numbers(text: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r}: expected numbers such as 5 or 2,7") from None


DIMS = "Dimensions in mm: 2.9:3.1 (min:max), 2.9:3:3.1 (min:nominal:max), 3+-0.1, or 3."
PER_SIDE = "pins per top/bottom row x pins per left/right column, such as 4x4"


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--height", type=float, help="largest height, for the 3D model and the IPC name")
    common.add_argument("--density", choices="MNL", default="N", help="M largest pads, N nominal, L smallest")
    common.add_argument("--name", help="footprint name, instead of the KiCad-style one")
    common.add_argument("--out", default="ipc.pretty", help="library folder (default: %(default)s)")
    common.add_argument("--model", action="store_true", help="also save a 3D model, next to the library folder")
    common.add_argument("--check", metavar="FILE",
                        help="compare this .kicad_mod file with the calculated pads instead of saving")
    common.add_argument("--force", action="store_true", help="replace an existing file")

    leads = argparse.ArgumentParser(add_help=False)
    leads.add_argument("--body", type=dim, required=True, help="body size, or its width when --body-y is given")
    leads.add_argument("--body-y", type=dim, help="body height when it differs from the width")
    leads.add_argument("--pitch", type=float, required=True)
    leads.add_argument("--lead-len", type=dim, required=True, help="part of the lead that is soldered")
    leads.add_argument("--lead-width", type=dim, required=True)
    leads.add_argument("--ep", type=pair(float), metavar="WxH", help="exposed pad size")
    leads.add_argument("--ep-mask", type=pair(float), metavar="WxH",
                       help="solder mask opening, when smaller than the exposed pad copper")
    leads.add_argument("--vias", type=pair(int), metavar="XxY", help="thermal vias in the exposed pad, such as 3x3")
    leads.add_argument("--via-drill", type=float, default=VIA_DRILL, help="hole diameter (default: %(default)s)")
    leads.add_argument("--via-pitch", type=float, help="default: spread evenly over the pad")
    leads.add_argument("--omit", type=numbers, default=(), metavar="N,N", help="positions that have no pin")
    leads.add_argument("--keep-numbers", action="store_true",
                       help="with --omit: leave gaps in the numbering instead of closing them up")
    leads.add_argument("--paste-windows", type=pair(int), metavar="XxY", help="default: chosen from the pad size")
    leads.add_argument("--paste-coverage", type=float, default=PASTE_COVERAGE, help="default: %(default)s")

    parser = argparse.ArgumentParser(prog="ipc-pretty", description="IPC-7351B footprints for KiCad")
    sub = parser.add_subparsers(dest="family", required=True)
    sub.add_parser("gui", help="open the window")
    q = sub.add_parser("qfn", parents=[leads, common], description=DIMS, help="QFN, or DFN with --pins 0xN")
    q.add_argument("--pins", type=pair(int), required=True, metavar="XxY", help=PER_SIDE)
    q.add_argument("--setback", type=dim, help="body edge to terminal, for pull-back parts")
    q.add_argument("--pitch-x", type=float, help="pitch of the top and bottom rows when it differs")
    q.add_argument("--pin1-top", action="store_true", help="pin 1 is the left pin of the top row")
    q = sub.add_parser("soic", parents=[leads, common], description=DIMS, help="SOIC, SSOP, TSSOP, MSOP")
    q.add_argument("--total-pins", type=int, required=True, help="all positions, including any in --omit")
    q.add_argument("--span", type=dim, required=True, help="lead tip to lead tip")
    q.add_argument("--flat-leads", action="store_true", help="for SOT-563, SOT-23F and similar parts")
    q.add_argument("--style", default="SOIC", help="name prefix, such as TSSOP (default: %(default)s)")
    q = sub.add_parser("qfp", parents=[leads, common], description=DIMS, help="QFP, LQFP, TQFP")
    q.add_argument("--pins", type=pair(int), required=True, metavar="XxY", help=PER_SIDE)
    q.add_argument("--span", type=dim, required=True, help="lead tip to lead tip, or its width with --span-y")
    q.add_argument("--span-y", type=dim, help="lead span in height when it differs from the width")
    q.add_argument("--style", default="QFP", help="name prefix, such as LQFP (default: %(default)s)")
    for family, text in (("soj", "SOJ"), ("plcc", "PLCC, with pin 1 in the middle of the top row")):
        q = sub.add_parser(family, parents=[leads, common], help=text, description=DIMS +
                           " --lead-len runs from the outside of the bend to the lead tip.")
        q.add_argument("--span", type=dim, required=True, help="over the outside of the leads")
        if family == "soj":
            q.add_argument("--total-pins", type=int, required=True, help="all positions, including any in --omit")
        else:
            q.add_argument("--pins", type=pair(int), required=True, metavar="XxY", help=PER_SIDE)
            q.add_argument("--span-y", type=dim, help="lead span in height when it differs from the width")
    q = sub.add_parser("chip", parents=[common], description=DIMS,
                       help="chip resistor, capacitor, inductor, diode or LED")
    q.add_argument("--prefix", choices=CHIP_KINDS, default="R", help="default: %(default)s")
    q.add_argument("--length", type=dim, required=True)
    q.add_argument("--width", type=dim, required=True)
    q.add_argument("--terminal", type=dim, required=True, help="terminal length")
    q = sub.add_parser("molded", parents=[common], description=DIMS, help="SMA or SOD-123 diode, tantalum capacitor")
    q.add_argument("--prefix", choices=MOLDED_KINDS, default="D", help="D diode, CP capacitor (default: %(default)s)")
    q.add_argument("--span", type=dim, required=True, help="length over the leads")
    q.add_argument("--body", type=dim, required=True, help="body length without the leads")
    q.add_argument("--body-y", type=dim, required=True, help="body width")
    q.add_argument("--lead-len", type=dim, required=True)
    q.add_argument("--lead-width", type=dim, required=True)
    q.add_argument("--leads", choices=("molded", "gullwing", "flat"), default="molded",
                   help="bent in under the body, outward as on SOD-123, or flat as on SOD-123F (default: %(default)s)")
    q.add_argument("--style", default="", help="package for the name, such as SMA")
    q = sub.add_parser("tab", parents=[common], description=DIMS, help="SOT-223, SOT-89, DPAK, D2PAK, PowerPAK")
    q.add_argument("--no-lead", action="store_true", help="flat terminals under the body, as on PowerPAK and TOLL")
    q.add_argument("--span", type=dim, required=True, help="lead tips to the end of the tab")
    q.add_argument("--body", type=dim, required=True, help="body size along the leads, without the tab")
    q.add_argument("--body-y", type=dim, required=True, help="body size across the leads")
    q.add_argument("--lead-len", type=dim, required=True, help="part of the lead that is soldered")
    q.add_argument("--lead-width", type=dim, required=True)
    q.add_argument("--tab-len", type=dim, required=True, help="soldered length of the tab, from its end")
    q.add_argument("--tab-width", type=dim, required=True)
    q.add_argument("--tab-out", type=float, required=True, help="how far the tab sticks out of the body")
    q.add_argument("--pitch", type=float, required=True)
    q.add_argument("--leads", type=int, required=True, help="lead positions, including any in --omit")
    q.add_argument("--omit", type=numbers, default=(), metavar="N,N", help="positions that have no lead")
    q.add_argument("--tab-number", type=int, default=0, help="default: the omitted lead's number, or the next one")
    q.add_argument("--joined", type=int, default=0, help="the lead that runs on into the tab, 2 on SOT-89")
    q.add_argument("--vias", type=pair(int), metavar="XxY", help="thermal vias in the tab, such as 3x3")
    q.add_argument("--via-drill", type=float, default=VIA_DRILL, help="hole diameter (default: %(default)s)")
    q.add_argument("--via-pitch", type=float, help="default: spread evenly over the tab")
    q.add_argument("--paste-coverage", type=float, default=PASTE_COVERAGE, help="default: %(default)s")
    q.add_argument("--style", default="TO-252", help="name prefix, such as SOT-223 (default: %(default)s)")
    q = sub.add_parser("bga", parents=[common], description=DIMS, help="BGA")
    q.add_argument("--body", type=dim, required=True, help="body size, or its width when --body-y is given")
    q.add_argument("--body-y", type=dim, help="body height when it differs from the width")
    q.add_argument("--ball", type=dim, required=True, help="ball diameter before soldering")
    q.add_argument("--pitch", type=float, required=True)
    q.add_argument("--grid", type=pair(int), required=True, metavar="CxR", help="columns x rows, such as 12x12")
    q.add_argument("--pitch-y", type=float, help="distance between the rows when it differs")
    q.add_argument("--stagger", choices=("A1", "A2"), default="",
                   help="only every second position has a ball, starting with this one")
    q.add_argument("--omit", default="", metavar="A1,D4-G7", help="balls, or blocks of balls, that are not there")
    q = sub.add_parser("melf", parents=[common], description=DIMS, help="MELF, MiniMELF or MicroMELF diode or resistor")
    q.add_argument("--prefix", choices=("D", "R"), default="D", help="default: %(default)s")
    q.add_argument("--length", type=dim, required=True)
    q.add_argument("--diameter", type=dim, required=True)
    q.add_argument("--terminal", type=dim, required=True, help="length of a metal cap")
    q.add_argument("--style", default="", help="package for the name, such as MiniMELF")
    q = sub.add_parser("can", parents=[common], description=DIMS, help="aluminum electrolytic capacitor, HC-49 crystal")
    q.add_argument("--prefix", choices=("CP", "Y"), default="CP", help="CP capacitor, Y crystal (default: %(default)s)")
    q.add_argument("--span", type=dim, required=True, help="over the ends of both leads")
    q.add_argument("--body", type=dim, required=True, help="plastic base, along the leads")
    q.add_argument("--body-y", type=dim, help="plastic base across the leads when it differs")
    q.add_argument("--lead-len", type=dim, required=True)
    q.add_argument("--lead-width", type=dim, required=True)
    q.add_argument("--can", type=float, default=0, help="diameter, for the name and the 3D model")
    q = sub.add_parser("crystal", parents=[common], description=DIMS, help="ceramic crystal or oscillator, 4 or 2 pads")
    q.add_argument("--prefix", choices=("Y", "X"), default="Y", help="Y crystal, X oscillator (default: %(default)s)")
    q.add_argument("--body", type=dim, required=True, help="body size, left to right")
    q.add_argument("--body-y", type=dim, required=True, help="body size, top to bottom")
    q.add_argument("--terminal", type=dim, required=True, help="terminal size, left to right")
    q.add_argument("--terminal-y", type=dim, required=True, help="terminal size, top to bottom")
    q.add_argument("--setback", type=dim, help="body edges to the terminals")
    q.add_argument("--total-pins", type=int, choices=(2, 4), default=4, help="default: %(default)s")
    for family in FROM_FORM:
        title, fields = FAMILIES[family]
        q = sub.add_parser(family, parents=[common], description=DIMS, help=re.sub(r"^IPC-\d+ ", "", title))
        for p in fields:
            key, limits = p["key"], p["limits"]
            if key in ("name", "density", "height") or key.endswith("_max"):
                continue
            flag, tip = "--" + key.replace("_min", "").replace("_", "-"), p["tip"].replace("%", "%%")
            if key.endswith("_min"):
                q.add_argument(flag, type=dim, required=True, help=tip.rsplit(",", 1)[0])
            elif p["kind"] == "BOOL":
                q.add_argument(flag, action=argparse.BooleanOptionalAction, default=p["default"], help=tip)
            elif p["kind"] == "ENUM":
                names = [name for name, _ in limits["choices"]]
                q.add_argument(flag, choices=names, default=names[p["default"]], help=f"{tip or p['name']} (default: %(default)s)")
            else:
                kind = {"INTEGER": int, "STRING": str}.get(p["kind"], float)
                q.add_argument(flag, type=kind, default=p["default"], help=f"{tip or p['name']} (default: %(default)r)")
    return parser


def _from_form(a):
    v = dict(density=a.density, height=a.height or 0, name=a.name or "")
    for p in FAMILIES[a.family][1]:
        key, limits = p["key"], p["limits"]
        if key.endswith("_min"):
            size = getattr(a, key[:-4])
            v.update({key: size.min, key[:-4] + "_max": size.max, key[:-4] + "_nom": size.nom})
        elif key not in v and not key.endswith("_max"):
            v[key] = getattr(a, key)
            if p["kind"] in ("DISTANCE", "REAL", "INTEGER") and not limits.get("min", 0) <= v[key] <= limits.get("max", 1e9):
                raise ValueError(f"{p['name']} must be between {limits.get('min', 0):g} and {limits['max']:g}")
    return build(a.family, v)


def _make(a):
    if a.family in FROM_FORM:
        return _from_form(a)
    out = dict(height=a.height, density=Density(a.density), name=a.name)
    if a.family == "chip":
        return chip_part(a.length, a.width, terminal=a.terminal, prefix=a.prefix, **out)
    if a.family == "molded":
        return molded_part(a.span, a.body, a.body_y, a.lead_len, a.lead_width, prefix=a.prefix, leads=a.leads,
                           style=a.style, **out)
    if a.family == "melf":
        del out["height"]
        return melf_part(a.length, a.diameter, a.terminal, prefix=a.prefix, style=a.style, **out)
    if a.family == "can":
        return can_part(a.span, a.body, a.body_y or a.body, a.lead_len, a.lead_width, prefix=a.prefix, can=a.can, **out)
    if a.family == "crystal":
        return crystal(a.body, a.body_y, a.terminal, a.terminal_y, pins=a.total_pins, setback=a.setback,
                       prefix=a.prefix, **out)
    if a.family == "bga":
        return bga(a.body, a.body_y or a.body, a.ball, a.pitch, *a.grid, pitch_y=a.pitch_y,
                   stagger=a.stagger, omit=tuple(a.omit.replace(",", " ").split()),
                   **out)
    if a.family == "tab":
        return tab_part(a.span, a.body, a.body_y, a.lead_len, a.lead_width, a.tab_len, a.tab_width, a.tab_out, a.pitch,
                        a.leads, omit=a.omit, tab_number=a.tab_number, joined=a.joined, style=a.style,
                        leads="nolead" if a.no_lead else "gullwing",
                        paste_coverage=a.paste_coverage, vias=a.vias and Vias(*a.vias, a.via_drill, a.via_pitch), **out)
    out.update(ep=a.ep, ep_mask=a.ep_mask, vias=a.vias and Vias(*a.vias, a.via_drill, a.via_pitch),
               omit=a.omit, keep_numbers=a.keep_numbers, paste_windows=a.paste_windows,
               paste_coverage=a.paste_coverage)
    body = a.body, a.body_y or a.body
    lead = a.lead_len, a.lead_width, a.pitch
    if a.family == "qfn":
        return qfn(*body, *lead, *a.pins, setback=a.setback, pitch_x=a.pitch_x, pin1_top=a.pin1_top, **out)
    if a.family == "soj":
        return soj(*body, a.span, *lead, a.total_pins, **out)
    if a.family == "plcc":
        return plcc(*body, a.span, a.span_y or a.span, *lead, *a.pins, **out)
    if a.family == "soic":
        return soic(*body, a.span, *lead, a.total_pins, style=a.style,
                    leads="flat" if a.flat_leads else "gullwing", **out)
    return qfp(*body, a.span, a.span_y or a.span, *lead, *a.pins, style=a.style, **out)


def _check(a) -> int:
    text = Path(a.check).read_text(encoding="utf-8")
    match = compare(text, {d: _make(argparse.Namespace(**{**vars(a), "density": d.value})) for d in Density})
    print(match.summary, *match.lines, sep="\n")
    return 0 if match.ok else 1


def main(argv=None) -> int:
    parser = _parser()
    a = parser.parse_args(argv)
    if a.family == "gui":
        try:
            from .gui import main as window
        except ImportError:
            parser.exit(1, "error: this Python has no Tk; on Linux install python3-tk\n")
        return window()
    try:
        if a.check:
            return _check(a)
        fp = _make(a)
        path = save(fp, a.out, overwrite=a.force, model=a.model)
    except FileExistsError as e:
        parser.exit(1, f"error: {e}; use --force to replace it\n")
    except (OSError, ValueError) as e:
        parser.exit(1, f"error: {e}\n")
    print(path)
    for w in fp.warnings:
        print("warning:", w, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
