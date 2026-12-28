"""The input form of each package family: its fields, their defaults, and how they make a footprint.

The KiCad wizard and the standalone window are both built from FAMILIES. Lengths are in mm.
"""
from __future__ import annotations

from .dims import Dim
from .families import MakerPads, Rules
from .footprint import Vias, chip_part, molded_part, qfn, qfp, soic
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
COMMON = [param("ENUM", "density", "Density", "RULES", 0, "IPC-7351B density level", choices=DENSITIES),
          mm("height", "Height", "PACKAGE", 0, "Maximum height, only for the IPC name; 0 leaves it out"),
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
              "Under the body on SMA, SMB, SMC and tantalum; outward on SOD-123",
              choices=[("molded", "Bent under the body"), ("gullwing", "Outward")]),
        param("STRING", "style", "Package", "METADATA", "SMA",
              "Diode package for the footprint name; tantalum is named by its EIA size"),
        *span("span_x", "span X", "Overall length, over the leads", 4.93, 5.28),
        *span("body_x", "body X", "Body length, without the leads", 3.99, 4.50),
        *span("body_y", "body Y", "Body width", 2.54, 2.79),
        *span("lead_len", "lead L", "Length of the lead under the part", 0.76, 1.52),
        *span("lead_width", "lead W", "Lead width", 1.25, 1.65), *COMMON]),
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

    common = dict(density=Density(v["density"]), height=v["height"] or None, name=v["name"].strip() or None,
                  rules=rules, maker=maker)
    if family == "chip":
        return chip_part(dim("length"), dim("width"), terminal=dim("terminal"), prefix=v["prefix"], **common)
    if family == "molded":
        return molded_part(dim("span_x"), dim("body_x"), dim("body_y"), dim("lead_len"), dim("lead_width"),
                           prefix=v["prefix"], leads=v["leads"], style=v["style"].strip() if v["prefix"] == "D" else "",
                           **common)
    try:
        omit = tuple(int(n) for n in v["omit"].replace(",", " ").split())
    except ValueError:
        raise ValueError("omit pins: use position numbers, such as 5 or 2,7") from None

    def pair(a, b, label, parts="the width and the height"):
        if bool(v[a]) != bool(v[b]):
            raise ValueError(f"give both {parts} of the {label}, or set both to 0")
        return (v[a], v[b]) if v[a] else None

    vias = pair("vias_x", "vias_y", "thermal vias", "the X and the Y count")
    common.update(omit=omit, keep_numbers=v["keep_numbers"], ep=pair("ep_w", "ep_h", "exposed pad"),
                  ep_mask=pair("mask_w", "mask_h", "mask opening"), paste_coverage=v["paste"] / 100,
                  vias=vias and Vias(*vias, v["via_drill"], v["via_pitch"] or None))
    body, lead = (dim("body_x"), dim("body_y")), (dim("lead_len"), dim("lead_width"), v["pitch"])
    if family == "qfn":
        return qfn(*body, *lead, v["pins_x"], v["pins_y"], setback=dim("setback"), pitch_x=v["pitch_x"] or None,
                   pin1_top=v["pin1_top"], **common)
    if family == "soic":
        return soic(*body, dim("span_x"), *lead, v["pins"], style=v["style"].strip() or "SOIC", **common)
    return qfp(*body, dim("span_x"), dim("span_y"), *lead, v["pins_x"], v["pins_y"],
               style=v["style"].strip() or "QFP", **common)
