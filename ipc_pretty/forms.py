"""The input form of each package family: its fields, their defaults, and how they make a footprint.

The KiCad wizard and the standalone window are both built from FAMILIES. Lengths are in mm.
"""
from __future__ import annotations

from .dims import Dim
from .families import MakerPads, Rules
from .footprint import (Vias, bga, can_part, chip_part, crystal, melf_part, molded_part, plcc, qfn, qfp, soic, soj,
                        tab_part)
from .goals import Density

DENSITIES = [("N", "N: nominal"), ("M", "M: most, largest pads"), ("L", "L: least, smallest pads")]


def param(kind, key, name, category, default, tip="", **limits):
    slot = {"DISTANCE": "int", "INTEGER": "int", "REAL": "real", "BOOL": "bool", "STRING": "string",
            "ENUM": "enum"}[kind]
    return dict(kind=kind, slot=slot, key=key, name=name, category=category, default=default, tip=tip,
                limits=limits)


def mm(key, name, category, default, tip=""):
    return param("DISTANCE", key, name, category, default, tip, min=0, max=100)


def span(key, name, tip, lo, hi):
    """A min and a max. KiCad's panel is narrow and cuts long names, so min and max come first."""
    return [mm(f"{key}_{end}", f"{end.title()} {name}", "PACKAGE", value, f"{tip}, {end}imum")
            for end, value in (("min", lo), ("max", hi))]


def count(key, name, default, lowest, tip=""):
    return param("INTEGER", key, name, "PADS", default, tip, min=lowest, max=400)


def exposed_pad(w, h):
    return [mm("ep_w", "EP X", "PADS", w, "Exposed pad width; 0 means none"),
            mm("ep_h", "EP Y", "PADS", h, "Exposed pad height; 0 means none"),
            mm("mask_w", "EP mask X", "PADS", 0,
               "Mask opening width, only when solder mask covers the edge of the exposed pad"),
            mm("mask_h", "EP mask Y", "PADS", 0,
               "Mask opening height, only when solder mask covers the edge of the exposed pad"),
            param("REAL", "paste", "EP paste %", "PADS", 65.0, "Share of the exposed pad that gets paste",
                  min=10.0, max=100.0),
            count("vias_x", "Vias X", 0, 0, "Thermal vias across the exposed pad; 0 means none"),
            count("vias_y", "Vias Y", 0, 0, "Thermal vias down the exposed pad; 0 means none"),
            mm("via_drill", "Via drill", "PADS", 0.3, "Hole diameter; the copper is 0.3 mm larger"),
            mm("via_pitch", "Via pitch", "PADS", 0, "0 spreads the vias evenly over the exposed pad")]


OMIT = [param("STRING", "omit", "Omit pins", "PADS", "", "Positions without a pin, for example 5 for SOT-23-5, or 2,7"),
        param("BOOL", "keep_numbers", "Keep nos.", "PADS", False,
              "On: pins after an empty position keep their numbers")]
J_LENGTH = ("From the outside of the bend to the tip under the body. Without it in the datasheet, use the lead span "
            "minus the spacing between the contact points")
COMMON = [param("ENUM", "density", "Density", "RULES", 0, "IPC-7351B density level", choices=DENSITIES),
          mm("height", "Height", "PACKAGE", 0, "Maximum height, for the 3D model and the IPC name; 0 when unknown"),
          param("STRING", "name", "Name", "METADATA", "", "Empty: named from the dimensions")]

FAMILIES = {
    "qfn": ("IPC-7351 QFN / DFN", [
        *span("body_x", "body X", "Body size, left to right", 2.9, 3.1),
        *span("body_y", "body Y", "Body size, top to bottom", 2.9, 3.1),
        *span("lead_len", "lead L", "Terminal length", 0.3, 0.5),
        *span("lead_width", "lead W", "Terminal width", 0.18, 0.30),
        *span("setback", "inset", "Body edge to terminal, for pull-back parts; 0 for most parts", 0, 0),
        count("pins_x", "Pins X", 4, 0, "Pins in the top row and in the bottom row; 0 makes a DFN"),
        count("pins_y", "Pins Y", 4, 1, "Pins in each side column"), mm("pitch", "Pitch", "PADS", 0.5),
        mm("pitch_x", "Pitch X", "PADS", 0, "Pitch of the top and bottom rows; 0 means the same pitch"),
        param("BOOL", "pin1_top", "Pin 1 top", "PADS", False, "Pin 1 is in the top row, as on TI RGY packages"),
        *exposed_pad(1.7, 1.7), *OMIT, *COMMON]),
    "soic": ("IPC-7351 SOIC / SSOP / TSSOP", [
        param("STRING", "style", "Package", "METADATA", "SOIC", "Start of the footprint name, such as TSSOP"),
        param("ENUM", "leads", "Leads", "PACKAGE", 0, "Flat on SOT-563, SOT-23F and similar parts",
              choices=[("gullwing", "Gullwing"), ("flat", "Flat")]),
        *span("body_x", "body X", "Body size, left to right", 3.8, 4.0),
        *span("body_y", "body Y", "Body size, top to bottom", 4.8, 5.0),
        *span("span_x", "span X", "Lead tip to lead tip", 5.8, 6.2),
        *span("lead_len", "lead L", "Length of the lead foot", 0.4, 1.27),
        *span("lead_width", "lead W", "Lead width", 0.31, 0.51),
        param("INTEGER", "pins", "Pins", "PADS", 8, "Total, empty positions included", min=2, max=400,
              multiple=2),
        mm("pitch", "Pitch", "PADS", 1.27), *exposed_pad(0, 0), *OMIT, *COMMON]),
    "qfp": ("IPC-7351 QFP", [
        param("STRING", "style", "Package", "METADATA", "LQFP", "Start of the footprint name, such as TQFP"),
        *span("body_x", "body X", "Body size, left to right", 6.9, 7.1),
        *span("body_y", "body Y", "Body size, top to bottom", 6.9, 7.1),
        *span("span_x", "span X", "Lead tip to lead tip, left to right", 8.8, 9.2),
        *span("span_y", "span Y", "Lead tip to lead tip, top to bottom", 8.8, 9.2),
        *span("lead_len", "lead L", "Length of the lead foot", 0.45, 0.75),
        *span("lead_width", "lead W", "Lead width", 0.17, 0.27),
        count("pins_x", "Pins X", 12, 1, "Pins in the top row and in the bottom row"),
        count("pins_y", "Pins Y", 12, 1, "Pins in each side column"),
        mm("pitch", "Pitch", "PADS", 0.5), *exposed_pad(0, 0), *OMIT, *COMMON]),
    "chip": ("IPC-7351 Chip R / C / L / LED", [
        param("ENUM", "prefix", "Part type", "PACKAGE", 0,
              choices=[("R", "Resistor"), ("C", "Capacitor"), ("L", "Inductor"), ("D", "Diode"), ("LED", "LED")],
              tip="Diodes and LEDs get a mark at pad 1, the cathode"),
        *span("length", "length", "Body length, terminals included", 1.5, 1.7),
        *span("width", "width", "Body width", 0.7, 0.9),
        *span("terminal", "term. L", "Terminal length", 0.2, 0.4), *COMMON]),
    "molded": ("IPC-7351 Diode / tantalum", [
        param("ENUM", "prefix", "Part type", "PACKAGE", 0, "Pad 1 is a diode's cathode or a capacitor's plus",
              choices=[("D", "Diode"), ("CP", "Tantalum capacitor")]),
        param("ENUM", "leads", "Leads", "PACKAGE", 0,
              "Under the body on SMA, SMB, SMC and tantalum; outward on SOD-123; flat on SOD-123F",
              choices=[("molded", "Bent under the body"), ("gullwing", "Outward"), ("flat", "Outward, flat")]),
        param("STRING", "style", "Package", "METADATA", "SMA",
              "Diode package for the footprint name; tantalum is named by its EIA size"),
        *span("span_x", "span X", "Overall length, over the leads", 4.93, 5.28),
        *span("body_x", "body X", "Body length, without the leads", 3.99, 4.50),
        *span("body_y", "body Y", "Body width", 2.54, 2.79),
        *span("lead_len", "lead L", "Length of the lead under the part", 0.76, 1.52),
        *span("lead_width", "lead W", "Lead width", 1.25, 1.65), *COMMON]),
    "soj": ("IPC-7351 SOJ", [
        *span("body_x", "body X", "Body size, left to right", 7.49, 7.75),
        *span("body_y", "body Y", "Body size, top to bottom", 18.29, 18.54),
        *span("span_x", "span X", "Over the outside of the leads", 8.38, 8.64),
        *span("lead_len", "lead L", J_LENGTH, 1.6, 1.9),
        *span("lead_width", "lead W", "Lead width", 0.38, 0.51),
        param("INTEGER", "pins", "Pins", "PADS", 28, "Total, empty positions included", min=2, max=400,
              multiple=2),
        mm("pitch", "Pitch", "PADS", 1.27), *OMIT, *COMMON]),
    "plcc": ("IPC-7351 PLCC", [
        *span("body_x", "body X", "Body size, left to right", 16.5, 16.7),
        *span("body_y", "body Y", "Body size, top to bottom", 16.5, 16.7),
        *span("span_x", "span X", "Over the outside of the leads, left to right", 17.40, 17.65),
        *span("span_y", "span Y", "Over the outside of the leads, top to bottom", 17.40, 17.65),
        *span("lead_len", "lead L", J_LENGTH, 1.8, 2.2),
        *span("lead_width", "lead W", "Lead width", 0.33, 0.53),
        count("pins_x", "Pins X", 11, 1, "Pins in the top row and in the bottom row; pin 1 is in the middle"),
        count("pins_y", "Pins Y", 11, 1, "Pins in each side column"),
        mm("pitch", "Pitch", "PADS", 1.27), *OMIT, *COMMON]),
    "tab": ("IPC-7351 SOT-223 / DPAK / PowerPAK", [
        param("STRING", "style", "Package", "METADATA", "TO-252", "Start of the footprint name, such as SOT-223"),
        param("ENUM", "leads", "Leads", "PACKAGE", 0, "Under the body on PowerPAK, 5x6 mm power DFN and TOLL",
              choices=[("gullwing", "Gullwing"), ("nolead", "Under the body")]),
        *span("span_x", "span X", "Lead tips to the end of the tab", 9.4, 10.41),
        *span("body_x", "body X", "Body size along the leads, without the tab", 5.97, 6.22),
        *span("body_y", "body Y", "Body size across the leads", 6.35, 6.73),
        *span("lead_len", "lead L", "Length of the lead foot", 1.4, 1.78),
        *span("lead_width", "lead W", "Lead width", 0.64, 0.89),
        *span("tab_len", "tab L", "Soldered length of the tab, from its end", 5.21, 5.72),
        *span("tab_width", "tab W", "Tab width", 4.95, 5.46),
        mm("tab_out", "Tab out", "PACKAGE", 1.08, "How far the tab sticks out of the body"),
        param("INTEGER", "pins", "Leads", "PADS", 3, "Lead positions, empty ones included", min=1, max=100),
        mm("pitch", "Pitch", "PADS", 2.29),
        param("STRING", "omit", "Omit leads", "PADS", "2", "Positions without a lead, such as 2 for a DPAK"),
        param("INTEGER", "tab_number", "Tab no.", "PADS", 0,
              "Pad number of the tab; 0 takes the omitted lead's number, or the next one", min=0, max=999),
        param("INTEGER", "joined", "Joined lead", "PADS", 0,
              "The lead that runs on into the tab, 2 on SOT-89; 0 for none", min=0, max=100),
        param("REAL", "paste", "Tab paste %", "PADS", 65.0, "Share of a large tab pad that gets paste",
              min=10.0, max=100.0),
        count("vias_x", "Vias X", 0, 0, "Thermal vias along the tab; 0 means none"),
        count("vias_y", "Vias Y", 0, 0, "Thermal vias across the tab; 0 means none"),
        mm("via_drill", "Via drill", "PADS", 0.3, "Hole diameter; the copper is 0.3 mm larger"),
        mm("via_pitch", "Via pitch", "PADS", 0, "0 spreads the vias evenly over the tab"), *COMMON]),
    "bga": ("IPC-7351 BGA", [
        *span("body_x", "body X", "Body size, left to right", 9.9, 10.1),
        *span("body_y", "body Y", "Body size, top to bottom", 9.9, 10.1),
        *span("ball", "ball", "Ball diameter before soldering", 0.45, 0.55),
        param("INTEGER", "pins_x", "Columns", "PADS", 12, "Balls in a row, numbered 1, 2, 3", min=1, max=60),
        param("INTEGER", "pins_y", "Rows", "PADS", 12, "Rows of balls, lettered A, B, C", min=1, max=60),
        mm("pitch", "Pitch", "PADS", 0.8),
        mm("pitch_y", "Pitch Y", "PADS", 0, "Distance between the rows; 0 means the same pitch"),
        param("ENUM", "stagger", "Balls", "PADS", 0, "Staggered: every second position is empty",
              choices=[("", "Every position"), ("A1", "Staggered, from A1"), ("A2", "Staggered, from A2")]),
        param("STRING", "omit", "Omit balls", "PADS", "", "Balls that are not there: A1, or a block such as D4-G7"),
        *COMMON]),
    "melf": ("IPC-7351 MELF", [
        param("ENUM", "prefix", "Part type", "PACKAGE", 0, "Pad 1 is a diode's cathode",
              choices=[("D", "Diode"), ("R", "Resistor")]),
        param("STRING", "style", "Package", "METADATA", "MiniMELF", "For the footprint name, such as MicroMELF"),
        *span("length", "length", "Length, caps included", 3.3, 3.7),
        *span("width", "diam.", "Diameter of the caps", 1.35, 1.6),
        *span("terminal", "cap L", "Length of a cap", 0.25, 0.4),
        *(p for p in COMMON if p["key"] != "height")]),
    "can": ("IPC-7351 Electrolytic / HC-49", [
        param("ENUM", "prefix", "Part type", "PACKAGE", 0, "Pad 1 is a capacitor's plus",
              choices=[("CP", "Electrolytic capacitor"), ("Y", "Crystal, two leads")]),
        *span("span_x", "span X", "Over the ends of both leads", 7.0, 7.8),
        *span("body_x", "base X", "Plastic base, along the leads", 6.4, 6.8),
        *span("body_y", "base Y", "Plastic base, across the leads", 6.4, 6.8),
        *span("lead_len", "lead L", "Length of a lead, from its end to where it goes into the base", 2.5, 2.9),
        *span("lead_width", "lead W", "Lead width", 0.55, 0.75),
        mm("can", "Can diam.", "PACKAGE", 6.3, "For the name and the 3D model; 0 when unknown"),
        *({**p, "default": 5.4, "tip": "Parts above 10 mm get larger pads"} if p["key"] == "height" else p
          for p in COMMON)]),
    "crystal": ("IPC-7351 Crystal / oscillator", [
        param("ENUM", "prefix", "Part type", "PACKAGE", 0, "Only changes the name",
              choices=[("Y", "Crystal"), ("X", "Oscillator")]),
        *span("body_x", "body X", "Body size, left to right", 3.1, 3.3),
        *span("body_y", "body Y", "Body size, top to bottom", 2.4, 2.6),
        *span("lead_len", "term. X", "Terminal size, left to right", 0.8, 1.0),
        *span("lead_width", "term. Y", "Terminal size, top to bottom", 0.7, 0.9),
        *span("setback", "inset", "Body edges to the terminals; 0 for most parts", 0, 0),
        param("INTEGER", "pins", "Pads", "PADS", 4, "4, with pad 1 at the bottom left, or 2", min=2, max=4, multiple=2),
        *COMMON]),
}


def defaults(family: str) -> dict:
    return {p["key"]: p["limits"]["choices"][p["default"]][0] if p["kind"] == "ENUM" else p["default"]
            for p in FAMILIES[family][1]}


def build(family: str, v: dict, rules: Rules = Rules(), maker: MakerPads | None = None):
    """A footprint from form values. A "<field>_nom" value is optional; the middle is used without it."""
    def dim(key):
        lo, hi = v[key + "_min"], v[key + "_max"]
        label = next(p["name"] for p in FAMILIES[family][1] if p["key"] == key + "_min")
        if lo > hi:
            raise ValueError(f"{label} is larger than the max")
        if lo <= 0 and key != "setback":
            raise ValueError(f"{label} must be larger than 0")
        nom = v.get(key + "_nom")
        if nom is not None and not lo <= nom <= hi:
            raise ValueError(f"{label.replace('Min ', '')}: the nominal is outside the min and max")
        return Dim(lo, hi, nom)

    common = dict(density=Density(v["density"]), height=v.get("height") or None, name=v["name"].strip() or None,
                  rules=rules, maker=maker)
    if family == "chip":
        return chip_part(dim("length"), dim("width"), terminal=dim("terminal"), prefix=v["prefix"], **common)
    if family == "molded":
        return molded_part(dim("span_x"), dim("body_x"), dim("body_y"), dim("lead_len"), dim("lead_width"),
                           prefix=v["prefix"], leads=v["leads"], style=v["style"].strip() if v["prefix"] == "D" else "",
                           **common)
    if family == "melf":
        del common["height"]
        return melf_part(dim("length"), dim("width"), dim("terminal"), prefix=v["prefix"], style=v["style"].strip(),
                         **common)
    if family == "can":
        return can_part(dim("span_x"), dim("body_x"), dim("body_y"), dim("lead_len"), dim("lead_width"),
                        prefix=v["prefix"], can=v["can"], **common)
    if family == "crystal":
        return crystal(dim("body_x"), dim("body_y"), dim("lead_len"), dim("lead_width"), setback=dim("setback"),
                       pins=v["pins"], prefix=v["prefix"], **common)
    if family == "bga":
        return bga(dim("body_x"), dim("body_y"), dim("ball"), v["pitch"], v["pins_x"], v["pins_y"],
                   pitch_y=v["pitch_y"] or None, stagger=v["stagger"],
                   omit=tuple(v["omit"].replace(",", " ").split()), **common)
    try:
        omit = tuple(int(n) for n in v["omit"].replace(",", " ").split())
    except ValueError:
        raise ValueError("omit pins: use position numbers, such as 5 or 2,7") from None

    def pair(a, b, label, parts="the width and the height"):
        if bool(v[a]) != bool(v[b]):
            raise ValueError(f"give both {parts} of the {label}, or set both to 0")
        return (v[a], v[b]) if v[a] else None

    if family in ("soj", "plcc"):
        lead = dim("lead_len"), dim("lead_width"), v["pitch"]
        common.update(omit=omit, keep_numbers=v["keep_numbers"])
        if family == "soj":
            return soj(dim("body_x"), dim("body_y"), dim("span_x"), *lead, v["pins"], **common)
        return plcc(dim("body_x"), dim("body_y"), dim("span_x"), dim("span_y"), *lead, v["pins_x"], v["pins_y"],
                    **common)
    vias = pair("vias_x", "vias_y", "thermal vias", "the X and the Y count")
    common.update(omit=omit, paste_coverage=v["paste"] / 100,
                  vias=vias and Vias(*vias, v["via_drill"], v["via_pitch"] or None))
    if family == "tab":
        return tab_part(dim("span_x"), dim("body_x"), dim("body_y"), dim("lead_len"), dim("lead_width"), dim("tab_len"),
                        dim("tab_width"), v["tab_out"], v["pitch"], v["pins"], tab_number=v["tab_number"],
                        joined=v["joined"], leads=v["leads"],
                        style=v["style"].strip() or "TO-252", **common)
    common.update(keep_numbers=v["keep_numbers"], ep=pair("ep_w", "ep_h", "exposed pad"),
                  ep_mask=pair("mask_w", "mask_h", "mask opening"))
    body, lead = (dim("body_x"), dim("body_y")), (dim("lead_len"), dim("lead_width"), v["pitch"])
    if family == "qfn":
        return qfn(*body, *lead, v["pins_x"], v["pins_y"], setback=dim("setback"), pitch_x=v["pitch_x"] or None,
                   pin1_top=v["pin1_top"], **common)
    if family == "soic":
        return soic(*body, dim("span_x"), *lead, v["pins"], style=v["style"].strip() or "SOIC",
                    leads=v["leads"], **common)
    return qfp(*body, dim("span_x"), dim("span_y"), *lead, v["pins_x"], v["pins_y"],
               style=v["style"].strip() or "QFP", **common)
