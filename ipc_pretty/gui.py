"""Standalone window: python -m ipc_pretty gui"""
from __future__ import annotations

import math
import re
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .check import compare
from .drawing import PackageView
from .families import MakerPads, Rules
from .footprint import Arc
from .forms import FAMILIES, RF, THROUGH_HOLE, build, defaults
from .goals import Density
from .kicad_mod import files, save

EXPOSED = [("D2", "Exposed pad X", "ep_w"), ("E2", "Exposed pad Y", "ep_h")]
TABLE = {
    "qfn": [("D", "Body X", "body_x"), ("E", "Body Y", "body_y"), ("L", "Terminal length", "lead_len"),
            ("b", "Terminal width", "lead_width"), ("S", "Terminal inset", "setback"), ("e", "Pitch", "pitch"),
            *EXPOSED, ("A", "Height", "height")],
    "soic": [("E", "Lead span", "span_x"), ("E1", "Body X", "body_x"), ("D", "Body Y", "body_y"),
             ("L", "Lead foot length", "lead_len"), ("b", "Lead width", "lead_width"), ("e", "Pitch", "pitch"),
             ("E2", "Exposed pad X", "ep_w"), ("D2", "Exposed pad Y", "ep_h"), ("A", "Height", "height")],
    "qfp": [("D", "Lead span X", "span_x"), ("E", "Lead span Y", "span_y"), ("D1", "Body X", "body_x"),
            ("E1", "Body Y", "body_y"), ("L", "Lead foot length", "lead_len"), ("b", "Lead width", "lead_width"),
            ("e", "Pitch", "pitch"), *EXPOSED, ("A", "Height", "height")],
    "chip": [("L", "Body length", "length"), ("W", "Body width", "width"), ("T", "Terminal length", "terminal"),
             ("A", "Height", "height")],
    "molded": [("E", "Overall length", "span_x"), ("D", "Body length", "body_x"), ("W", "Body width", "body_y"),
               ("L", "Lead length", "lead_len"), ("b", "Lead width", "lead_width"), ("A", "Height", "height")],
    "soj": [("E", "Lead span", "span_x"), ("E1", "Body X", "body_x"), ("D", "Body Y", "body_y"),
            ("L", "Lead length", "lead_len"), ("b", "Lead width", "lead_width"), ("e", "Pitch", "pitch"),
            ("A", "Height", "height")],
    "plcc": [("D", "Lead span X", "span_x"), ("E", "Lead span Y", "span_y"), ("D1", "Body X", "body_x"),
             ("E1", "Body Y", "body_y"), ("L", "Lead length", "lead_len"), ("b", "Lead width", "lead_width"),
             ("e", "Pitch", "pitch"), ("A", "Height", "height")],
    "tab": [("H", "Overall length", "span_x"), ("D", "Body X", "body_x"), ("E", "Body Y", "body_y"),
            ("L", "Lead foot length", "lead_len"), ("b", "Lead width", "lead_width"), ("e", "Lead pitch", "pitch"),
            ("L1", "Tab length", "tab_len"), ("b1", "Tab width", "tab_width"), ("F", "Tab outside body", "tab_out"),
            ("A", "Height", "height")],
    "bga": [("D", "Body X", "body_x"), ("E", "Body Y", "body_y"), ("b", "Ball diameter", "ball"),
            ("e", "Pitch", "pitch"), ("A", "Height", "height")],
    "melf": [("L", "Length", "length"), ("D", "Diameter", "width"), ("T", "Cap length", "terminal")],
    "can": [("H", "Overall length", "span_x"), ("B", "Base X", "body_x"), ("C", "Base Y", "body_y"),
            ("L", "Lead length", "lead_len"), ("W", "Lead width", "lead_width"), ("D", "Can diameter", "can"),
            ("A", "Height", "height")],
    "crystal": [("L", "Body X", "body_x"), ("W", "Body Y", "body_y"), ("a", "Terminal X", "lead_len"),
                ("b", "Terminal Y", "lead_width"), ("S", "Terminal inset", "setback"), ("A", "Height", "height")],
    "dip": [("E1", "Body X", "body_x"), ("D", "Body Y", "body_y"), ("b", "Lead width", "lead_width"),
            ("c", "Lead thickness", "lead_thick"), ("e", "Pitch", "pitch"), ("eA", "Row spacing", "row"),
            ("A", "Height", "height")],
    "header": [("b", "Pin width", "lead_width"), ("e", "Pitch", "pitch"), ("e1", "Row spacing", "row"),
               ("E", "Plastic X", "plastic_x"), ("D", "Plastic Y", "plastic_y"), ("F", "Holes to plastic", "body_out"),
               ("L", "Pins past the plastic", "pin_out"), ("A", "Height", "height")],
    "axial": [("L", "Body length", "length"), ("D", "Body diameter", "width"), ("b", "Lead diameter", "lead_width"),
              ("e", "Hole spacing", "pitch")],
    "radial": [("D", "Diameter, or body X", "body_x"), ("E", "Body Y", "body_y"), ("b", "Lead diameter", "lead_width"),
               ("c", "Lead thickness", "lead_t"), ("e", "Lead spacing", "pitch"), ("F", "Lead offset", "offset"),
               ("A", "Height", "height")],
    "to": [("E", "Body width", "body_x"), ("A", "Body thickness", "body_y"), ("b", "Lead width", "lead_width"),
           ("c", "Lead thickness", "lead_thick"), ("e", "Pitch", "pitch"), ("A2", "Leads to the back", "back"),
           ("F", "Holes to body, lying", "body_out"), ("D", "Length, lying", "body_len"), ("H", "Height", "height")],
    "tocan": [("D", "Flange diameter", "body_x"), ("b", "Lead diameter", "lead_width"), ("e", "Lead circle", "circle"),
              ("D1", "Can diameter", "can"), ("j", "Tab width", "tab_width"), ("k", "Tab length", "tab_len"),
              ("A", "Height", "height")],
    "pga": [("D", "Body X", "body_x"), ("E", "Body Y", "body_y"), ("b", "Pin diameter", "lead_width"), ("e", "Pitch", "pitch"),
            ("A", "Height", "height")],
    "sma": [("W", "Signal pad width", "signal"), ("G", "Ground pads, inside", "inner"), ("D", "Ground pads, outside", "outer"),
            ("L", "Pad length", "length"), ("F", "Flange width", "body_width"), ("K", "Out of the board", "body_out")],
    "jack": [("d", "Pin diameter", "lead_width"), ("b", "Leg width, square", "leg"), ("e", "Leg spacing", "spacing"),
             ("F", "Body width", "body_width"), ("K", "Pin to end, right angle", "body_out"), ("d1", "Pin hole", "pin_hole"),
             ("b1", "Leg holes", "leg_hole"), ("A", "Height", "height")],
    "shield": [("X", "Can X, outside", "can_x"), ("Y", "Can Y, outside", "can_y"), ("t", "Wall thickness", "wall"),
               ("P", "Pad width", "pad"), ("A", "Height", "height")],
    "fence": [("X", "Area X, or diameter", "area_x"), ("Y", "Area Y", "area_y"), ("L", "Opening left", "left"),
              ("R", "Opening right", "right")],
    "hole": [("d", "Hole", "hole"), ("P", "Pad", "pad"), ("K", "Screw head", "head")],
}
TAB_FIELDS = ("ep_w", "ep_h", "mask_w", "mask_h", "paste", "vias_x", "vias_y", "via_drill", "via_pitch")
OPTIONAL = {"left", "right", "body_width", "pin_hole", "leg_hole", "row", "plastic_x", "plastic_y", "body_out", "pin_out", "lead_t", "offset", "back", "body_len", "tab_width",
            "tab_len", "pad", "head", "can", "setback", "ep_w", "ep_h", "height"}


def optional(family, key) -> bool:
    return (key in OPTIONAL and (family, key) not in (("dip", "row"), ("shield", "pad"))) or (family, key) == ("axial", "pitch")


ROWS = {
    "pins_x": ("Pins: top row, side", "pins_x", "pins_y"), "pins": ("Pins, total", "pins"),
    "prefix": ("Part type", "prefix"), "leads": ("Leads", "leads"), "style": ("Package name", "style"),
    "name": ("Footprint name", "name"),
    "mask_w": ("Mask opening X, Y", "mask_w", "mask_h"), "vias_x": ("Thermal vias X, Y", "vias_x", "vias_y"),
    "via_drill": ("Via drill, pitch", "via_drill", "via_pitch"), "paste": ("Exposed pad paste, %", "paste"),
    "keep_numbers": ("Keep pin numbers", "keep_numbers"), "pin1_top": ("Pin 1 in top row", "pin1_top"),
    "pitch_x": ("Pitch of top rows", "pitch_x"), "tab_number": ("Pad number of the tab", "tab_number"),
    "joined": ("Lead joined to the tab", "joined"), "pitch_y": ("Pitch of the rows", "pitch_y"),
    "stagger": ("Balls", "stagger"), "rows": ("Rows", "rows"), "kind": ("Type", "kind"), "angle": ("Mounting", "angle"),
    "mount": ("Mounting", "mount"), "shape": ("Body", "shape"), "pin_shape": ("Pin shape", "pin_shape"),
    "numbers": ("Numbering", "numbers"), "step": ("Degrees between leads", "step"),
    "tab_angle": ("Degrees from tab to lead 1", "tab_angle"), "tab_hole": ("Tab hole, distance to end", "tab_hole", "tab_hole_at"),
    "vias": ("Vias around the hole", "vias"), "edge": ("Gap to the board edge", "edge"),
    "board": ("Board thickness", "board"), "segment": ("Longest pad, gap", "segment", "gap"),
    "frequency": ("Highest frequency, GHz", "frequency"), "dielectric": ("Permittivity of the board", "dielectric"),
    "pitch": ("Largest via pitch", "pitch"),
}
OWN_ROWS = {("tab", "pins"): ("Lead positions", "pins"), ("tab", "paste"): ("Tab paste, %", "paste"),
            ("crystal", "pins"): ("Pads", "pins"), ("bga", "pins_x"): ("Columns, rows", "pins_x", "pins_y"),
            ("pga", "pins_x"): ("Columns, rows", "pins_x", "pins_y"), ("header", "rows"): ("Rows, pins per row", "rows", "pins"),
            ("to", "stagger"): ("Stagger of every second lead", "stagger"), ("to", "pins"): ("Leads", "pins"),
            ("tocan", "pins"): ("Leads", "pins"), ("hole", "via_drill"): ("Via drill", "via_drill"),
            ("hole", "style"): ("Screw size", "style"), ("sma", "vias"): ("Ground vias per side", "vias"),
            ("sma", "style"): ("Connector name", "style"), ("jack", "style"): ("Connector name", "style"), ("fence", "rows"): ("Rows of vias", "rows"),
            ("fence", "shape"): ("Area", "shape"), ("fence", "via_drill"): ("Via drill", "via_drill"),
            ("shield", "style"): ("Part name", "style")}
WITH_TABLE = ("pins_x", "joined", "stagger", "pins", "prefix", "leads", "style", "density", "rows",
              "kind", "angle", "mount", "shape", "vias", "segment", "frequency", "dielectric")
RULES = (("pad_gap", "Pad to pad", "Closer pads give a warning"),
         ("ep_gap", "Pad to exposed pad", "Calculated pads are shortened to keep this gap"),
         ("silk_gap", "Silkscreen to pad", "Copper edge to silkscreen edge"),
         ("courtyard", "Courtyard excess", "Around the largest of body and pads; empty follows the density level"),
         ("corner", "Corner radius, % of pad width", "0 gives square corners, 50 gives round ends"),
         ("corner_max", "Largest corner radius", "Limits the radius on wide pads"))
# Millimetres in one unit, decimals shown, and preview grid steps. Every 0.0001 mm survives a change of unit.
UNITS = {"mm": (1, 4, (0.1, 0.5, 1, 5, 10, 50)), "mil": (0.0254, 3, (5, 10, 50, 100, 500, 1000)),
         "inch": (25.4, 6, (0.005, 0.01, 0.05, 0.1, 0.5, 1))}
MAKER = (("hole", "Hole diameter"), ("length", "Pad length"), ("width", "Pad width, or diameter"), ("gap", "Gap, left to right pads"),
         ("gap_y", "Gap, top to bottom pads"), ("ep_w", "Exposed pad X"), ("ep_h", "Exposed pad Y"),
         ("tab_length", "Tab pad length"), ("tab_width", "Tab pad width"))

BACK, GRID = "#001023", "#12304a"
COLOURS = {"F.Cu": "#c83434", "F.Paste": "#d9a3a3", "F.Mask": "#b46ad0", "F.SilkS": "#f2eda1", "F.Fab": "#8f8f8f",
           "F.CrtYd": "#ff26e2", "Dwgs.User": "#c2c2c2"}
GOOD, WARN, BAD = "#1c7c3c", "#b35c00", "#b00020"


def rounded(x0, y0, x1, y1, r):
    points = []
    for cx, cy, start in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for step in range(5):
            a = math.radians(start + step * 22.5)
            points += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return points


class Preview(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, background=BACK, highlightthickness=0)
        self.footprint, self.unit, self.other = None, "mm", []
        self.bind("<Configure>", lambda _: self.draw())

    def show(self, footprint, other=()):
        """`other` are the pads of the footprint being checked, drawn as white outlines."""
        self.footprint, self.other = footprint, other
        self.draw()

    def draw(self):
        self.delete("all")
        w, h, fp = self.winfo_width(), self.winfo_height(), self.footprint
        if w < 20 or h < 20:
            return
        if not fp:
            self.create_text(w / 2, h / 2, text="No footprint yet", fill="#7f95aa", font=("TkDefaultFont", 12))
            return
        points = [p for g in fp.graphics for p in g.points] + [q for p in [*fp.pads, *self.other]
                                                                 for q in (p.box[:2], p.box[2:])]
        cx, cy = fp.center
        half_x, half_y = (max(abs(p[i] - fp.center[i]) for p in points) for i in (0, 1))
        scale = min(w / (2 * half_x), h / (2 * half_y)) * 0.88
        ox, oy = w / 2 - cx * scale, h / 2 - cy * scale
        at = lambda x, y: (ox + x * scale, oy + y * scale)
        size, _, steps = UNITS[self.unit]
        shown = next((s for s in steps if s * size * scale >= 18), steps[-1])
        step = shown * size
        for i in range(int((cx - half_x * 2) / step), int((cx + half_x * 2) / step) + 1):
            self.create_line(*at(i * step, -1e3), *at(i * step, 1e3), fill=GRID)
        for i in range(int((cy - half_y * 3) / step), int((cy + half_y * 3) / step) + 1):
            self.create_line(*at(-1e3, i * step), *at(1e3, i * step), fill=GRID)
        for p in fp.pads:
            if not p.plated:
                self._pad(p, at, scale, fill="", outline="#c9d3dc", width=2)
            elif "F.Cu" in p.layers or "*.Mask" in p.layers:
                self._pad(p, at, scale, fill=COLOURS["F.Cu"], outline="")
        for p in fp.pads:
            if p.layers == ("F.Paste",):
                self._pad(p, at, scale, fill="", outline=COLOURS["F.Paste"])
            elif p.layers == ("F.Mask",):
                self._pad(p, at, scale, fill="", outline=COLOURS["F.Mask"], dash=(4, 3))
            elif p.drill and p.plated:
                for size, colour in ((0 if "*.Mask" in p.layers else p.w, "#c9a227"), (p.drill, BACK)):
                    self.create_oval(*at(p.x - size / 2, p.y - size / 2), *at(p.x + size / 2, p.y + size / 2),
                                     fill=colour, outline="")
        for g in fp.graphics:
            points = [v for x, y in g.points for v in at(x, y)]
            colour, width = COLOURS[g.layer], max(1, g.width * scale)
            if isinstance(g, Arc):
                style = dict(outline=colour, width=width)
                frame = *at(g.x - g.r, g.y - g.r), *at(g.x + g.r, g.y + g.r)
                if g.full:
                    self.create_oval(*frame, fill=colour if g.filled else "", **style)
                else:
                    self.create_arc(*frame, start=-g.start, extent=g.start - g.end, style="arc", **style)
                continue
            if len(g.points) == 2:
                self.create_line(*points, fill=colour, width=width, capstyle="round")
            else:
                self.create_polygon(*points, fill=colour if g.filled else "", outline=colour, width=width)
        for p in fp.pads:
            if p.number and ("F.Cu" in p.layers or "*.Mask" in p.layers):
                wide, high = (p.drill, p.drill) if p.drill else (p.w, p.h)
                size = int(min(high * scale * 0.7, wide * scale * 0.9 / len(p.number), 22))
                if size >= 7:
                    self.create_text(*at(p.x, p.y), text=p.number, fill="white", font=("TkDefaultFont", -size))
        for p in self.other:
            self.create_rectangle(*at(*p.box[:2]), *at(*p.box[2:]), outline="white", width=2)
        self.create_text(10, h - 10, anchor="sw", fill="#7f95aa", text=f"grid {shown:g} {self.unit}")

    def _pad(self, p, at, scale, **style):
        x0, y0, x1, y1 = p.box
        r = p.corner_ratio * min(p.w, p.h) * scale
        self.create_polygon(*rounded(*at(x0, y0), *at(x1, y1), r), **style)


def number(text, label="", whole=False) -> float:
    try:
        return (int if whole else float)(str(text).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{label}: enter a {'whole ' if whole else ''}number") from None


def show(value, digits=4) -> str:
    return f"{round(value, digits) + 0.0:.{digits}f}".rstrip("0").rstrip(".")


class Range:
    """Min, nominal, max and tolerance of one dimension; typing one fills in the others."""

    def __init__(self, low, high, digits, changed):
        self.vars = {part: tk.StringVar() for part in ("min", "nom", "max", "tol")}
        self.changed, self.digits, self.busy = changed, digits, False
        self.own_nominal = self.by_tolerance = False
        for part, value in (("min", low), ("max", high)):
            self.vars[part].set("" if value is None else show(value, digits))
        self.fill()
        for part, var in self.vars.items():
            var.trace_add("write", lambda *_, part=part: self.typed(part))

    def typed(self, part):
        if self.busy:
            return
        text = self.vars[part].get().strip()
        if part == "nom":
            self.own_nominal = bool(text)
        else:
            self.by_tolerance = part == "tol" and bool(text)
        self.fill(part)
        self.changed()

    def fill(self, typing=None):
        def get(part):
            try:
                return number(self.vars[part].get())
            except ValueError:
                return None

        def put(part, text):
            if part != typing:
                self.vars[part].set(text)
        self.busy = True
        if self.by_tolerance:
            nominal, tolerance = get("nom"), get("tol")
            if None not in (nominal, tolerance):
                put("min", show(nominal - tolerance, self.digits))
                put("max", show(nominal + tolerance, self.digits))
        else:
            low, high = get("min"), get("max")
            known = None not in (low, high)
            if not self.own_nominal:
                put("nom", show((low + high) / 2, self.digits) if known else "")
            nominal = get("nom")
            even = known and nominal is not None and abs(low + high - 2 * nominal) < 2.5 * 10 ** -self.digits
            put("tol", show(high - nominal, self.digits) if even else "")
        self.busy = False

    @property
    def nominal(self):
        return self.vars["nom"].get() if self.own_nominal or self.by_tolerance else None


class App(ttk.Frame):
    def __init__(self, root: tk.Tk):
        super().__init__(root, padding=10)
        self.root, self.footprint, self.pending = root, None, None
        root.title("ipc-pretty")
        ttk.Style(root).configure("Optional.TLabel", foreground="#777777")
        self.pack(fill="both", expand=True)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        side = ttk.Frame(self)
        side.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        self.titles = {re.sub(r"^IPC-\d+ ", "", title): family for family, (title, _) in FAMILIES.items()}
        self.choice = tk.StringVar(value=next(iter(self.titles)))
        top = ttk.Frame(side)
        top.pack(fill="x")
        self.unit, self.shown_unit = tk.StringVar(value="mm"), "mm"
        units = ttk.Combobox(top, textvariable=self.unit, values=list(UNITS), state="readonly", width=5)
        units.pack(side="right", padx=(6, 0))
        units.bind("<<ComboboxSelected>>", lambda _: self.switch_unit())
        box = ttk.Combobox(top, textvariable=self.choice, values=list(self.titles), state="readonly")
        box.pack(side="left", fill="x", expand=True)
        box.bind("<<ComboboxSelected>>", lambda _: self.load(self.titles[self.choice.get()]))
        self.hint = ttk.Label(side, wraplength=400, foreground="#333333")
        self.hint.pack(fill="x", side="bottom", pady=(4, 0))
        tabs = self.tabs = ttk.Notebook(side)
        tabs.pack(fill="both", expand=True, pady=(8, 0))
        size, pads, options, rules = (ttk.Frame(tabs, padding=8) for _ in range(4))
        for frame, text in ((size, "Dimensions"), (pads, "Pads"), (options, "Options"), (rules, "Rules")):
            tabs.add(frame, text=text)

        tabs.bind("<<NotebookTabChanged>>", lambda _: self.hint.configure(text=""))

        buttons = ttk.Frame(size)
        buttons.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Button(buttons, text="Example", command=lambda: self.load(self.family)).pack(side="left")
        ttk.Button(buttons, text="Clear", command=self.clear).pack(side="left", padx=6)
        ttk.Label(buttons, text="Grey rows are optional", style="Optional.TLabel").pack(side="right")
        self.table = ttk.Frame(size)
        self.table.pack(side="bottom", fill="x", pady=(6, 0))
        self.drawing = PackageView(size, self.pick)
        self.drawing.pack(fill="both", expand=True)
        self.options = ttk.Frame(options)
        self.options.pack(fill="x")
        self._pads_tab(pads)
        self._rules_tab(rules)

        main = ttk.Frame(self)
        main.grid(row=0, column=1, sticky="nsew")
        main.rowconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)
        self.preview = Preview(main)
        self.preview.grid(row=0, column=0, columnspan=4, sticky="nsew")
        self.title = ttk.Label(main, font=("TkDefaultFont", 11, "bold"))
        self.title.grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.notes = ttk.Label(main, justify="left", wraplength=640)
        self.notes.grid(row=2, column=0, columnspan=4, sticky="w", pady=(2, 8))
        main.bind("<Configure>", lambda e: [label.configure(wraplength=max(200, e.width - 10))
                                             for label in (self.notes, self.checking)])
        self.checked = None
        check = ttk.Frame(main)
        check.grid(row=6, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Button(check, text="Check a footprint...", command=self.choose_check).pack(side="left")
        self.stop = ttk.Button(check, text="Stop checking", command=lambda: self.check(None))
        self.checking = ttk.Label(main, justify="left")
        ttk.Label(main, text="Library folder").grid(row=3, column=0)
        self.folder = tk.StringVar(value=str(Path.home() / "ipc.pretty"))
        ttk.Entry(main, textvariable=self.folder).grid(row=3, column=1, sticky="ew", padx=6)
        ttk.Button(main, text="Browse...", command=self.browse).grid(row=3, column=2)
        self.button = ttk.Button(main, text="Save footprint", command=self.save)
        self.button.grid(row=3, column=3, padx=(6, 0))
        self.all_levels = tk.BooleanVar(value=False)
        ttk.Checkbutton(main, text="Save all three density levels (nominal, most, least)",
                        variable=self.all_levels).grid(row=4, column=1, columnspan=3, sticky="w", padx=6, pady=(6, 0))
        self.with_model = tk.BooleanVar(value=True)
        ttk.Checkbutton(main, text="Save a 3D model too", variable=self.with_model).grid(
            row=5, column=1, columnspan=3, sticky="w", padx=6, pady=(4, 0))
        self.load("qfn")

    def _pads_tab(self, tab):
        tab.columnconfigure(0, weight=1)
        self.use_maker = tk.BooleanVar(value=False)
        for row, (value, text) in enumerate(((False, "Calculate the pads with the IPC rules"),
                                             (True, "Use the pads recommended in the datasheet"))):
            ttk.Radiobutton(tab, text=text, variable=self.use_maker, value=value, command=self.switch_pads).grid(
                row=row, column=0, columnspan=3, sticky="w", pady=2)
        self.maker, self.maker_entries = {}, {}
        for row, (key, label) in enumerate(MAKER, 2):
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", padx=(20, 0))
            self.maker[key] = var = tk.StringVar()
            self.maker_entries[key] = entry = ttk.Entry(tab, textvariable=var, width=9, justify="right")
            entry.grid(row=row, column=1, pady=1)
            var.trace_add("write", lambda *_: self.later())
        ttk.Label(tab, text="Pads in this footprint", font=("TkDefaultFont", 10, "bold")).grid(
            row=11, column=0, columnspan=3, sticky="w", pady=(18, 4))
        self.sizes = ttk.Frame(tab)
        self.sizes.grid(row=12, column=0, columnspan=3, sticky="ew")
        self.sizes.columnconfigure(0, weight=1)

    def _rules_tab(self, tab):
        tab.columnconfigure(0, weight=1)
        self.rules = {}
        for row, (key, label, tip) in enumerate(RULES):
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w")
            self.rules[key] = var = tk.StringVar()
            entry = ttk.Entry(tab, textvariable=var, width=9, justify="right")
            entry.grid(row=row, column=1, pady=1)
            entry.bind("<FocusIn>", lambda _, tip=tip: self.hint.configure(text=tip))
            var.trace_add("write", lambda *_: self.later())
        ttk.Button(tab, text="Reset", command=self.reset_rules).grid(row=len(RULES), column=1, pady=8)
        ttk.Label(tab, style="Optional.TLabel", text="These stay when you change the package.").grid(
            row=len(RULES) + 1, column=0, columnspan=2, sticky="w")
        self.reset_rules()

    def reset_rules(self):
        for key, var in self.rules.items():
            value = getattr(Rules, key)
            var.set("" if value is None else show(value * 100) if key == "corner" else self.text(value))

    def switch_pads(self):
        if self.use_maker.get() and not self.maker["width"].get() and self.footprint:
            p = self.footprint.pattern
            land = p.x or p.y
            start = {"length": land.length, "width": land.X, "gap": land.G} if land else {"width": p.ball, "hole": p.hole}
            if p.tab:
                start.update(gap=(p.x.G + p.tab.G) / 2, tab_length=p.tab.length, tab_width=p.tab.X)
            if p.x and p.y:
                start["gap_y"] = p.y.G
            for key, value in start.items():
                if value:
                    self.maker[key].set(self.text(value))
        self.show_maker()
        self.refresh()

    def show_maker(self):
        for key, entry in self.maker_entries.items():
            entry.state(["!disabled" if self.use_maker.get() and key in self.maker_rows() else "disabled"])

    def maker_rows(self) -> set:
        if self.family in ("bga", "hole", *RF):
            return {"width"} if self.family == "bga" else set()
        if self.family in THROUGH_HOLE:
            return {"hole", "width"}
        rows = {"length", "width", "gap"}
        if self.family == "tab":
            return rows | {"tab_length", "tab_width"}
        if self.family in ("qfn", "qfp", "plcc") or (self.footprint and self.footprint.pattern.corners):
            rows.add("gap_y")
        return rows | {"ep_w", "ep_h"} if "ep_w" in self.kinds and self.has_tab.get() else rows

    def show_sizes(self):
        for child in self.sizes.winfo_children():
            child.destroy()
        if not self.footprint:
            return
        p = self.footprint.pattern
        if self.family == "jack":
            pin, leg = self.footprint.pads[:2]
            lines = [(self.shown_unit, "Pin", "Legs"), ("Hole diameter", self.text(pin.drill), self.text(leg.drill)),
                     ("Pad", self.text(pin.w), self.text(leg.w))]
            for row, line in enumerate(lines):
                for column, text in enumerate(line):
                    ttk.Label(self.sizes, text=text, style="TLabel" if row else "Optional.TLabel").grid(
                        row=row, column=column, sticky="w", padx=(16 * column, 0))
            return
        if self.family in RF:
            ttk.Label(self.sizes, text="These pads come from the sizes you typed.").grid(row=0, column=0, sticky="w")
            return
        if p.hole:
            q = self.footprint.pads[0]
            pad = self.text(q.w) + ("" if q.w == q.h else f" x {self.text(q.h)}")
            lines = [(f"Hole diameter, {self.shown_unit}", self.text(p.hole))]
            lines += [(f"Pad, {self.shown_unit}", pad)] if q.plated else []
            for row, line in enumerate(lines):
                for column, text in enumerate(line):
                    ttk.Label(self.sizes, text=text).grid(row=row, column=column, sticky="w", padx=(16 * column, 0))
            return
        if p.ball:
            for column, text in enumerate((f"Pad diameter, {self.shown_unit}", self.text(p.ball))):
                ttk.Label(self.sizes, text=text).grid(row=0, column=column, sticky="w", padx=(16 * column, 0))
            return
        sides = [(name, land) for name, land in (("Leads" if p.tab else "Left, right", p.x), ("Top, bottom", p.y),
                                                 ("Tab", p.tab)) if land]
        lines = [(self.shown_unit, *(name for name, _ in sides))]
        for label, get in (("Pad length", lambda q: q.length), ("Pad width", lambda q: q.X), ("Gap", lambda q: q.G),
                           ("Centre to centre", lambda q: 2 * q.center), ("Outside to outside", lambda q: q.Z)):
            if p.tab and label in ("Gap", "Centre to centre"):  # different on each side of the origin
                continue
            lines.append((label, *(self.text(get(land)) for _, land in sides)))
        for row, line in enumerate(lines):
            for column, text in enumerate(line):
                ttk.Label(self.sizes, text=text, style="TLabel" if row else "Optional.TLabel").grid(
                    row=row, column=column, sticky="e" if column else "w", padx=(0 if not column else 16, 0), pady=1)

    def text(self, mm) -> str:
        size, digits, _ = UNITS[self.shown_unit]
        return show(mm / size, digits)

    def mm(self, text, label="") -> float:
        value = number(text, label)
        return value if self.shown_unit == "mm" else round(value * UNITS[self.shown_unit][0], 4)

    def in_unit(self, message) -> str:
        """Change the sizes in a message, also pairs such as 1.2 x 0.8 mm and 0.9 to 1.1 mm."""
        if self.shown_unit == "mm":
            return message
        size = r"\d+(?:\.\d+)?"
        return re.sub(rf"({size}(?:(?: x |x| to ){size})*) mm\b", lambda m: re.sub(
            size, lambda n: self.text(float(n[0])), m[1]) + f" {self.shown_unit}", message)

    def switch_unit(self):
        lengths = [var for dim in self.ranges.values() for var in dim.vars.values()]
        ends = {f"{key}_{end}" for key in self.ranges for end in ("min", "max")}
        lengths += [self.vars[k] for k, p in self.kinds.items() if p["kind"] == "DISTANCE" and k not in ends]
        lengths += [*self.maker.values(), *(var for key, var in self.rules.items() if key != "corner")]
        old = []
        for var in lengths:
            try:
                old.append(self.mm(var.get()))
            except ValueError:
                old.append(None)
        self.shown_unit = self.preview.unit = self.unit.get()
        for dim in self.ranges.values():
            dim.busy, dim.digits = True, UNITS[self.shown_unit][1]
        for var, value in zip(lengths, old):
            if value is not None:
                var.set(self.text(value))
        for dim in self.ranges.values():
            dim.busy = False
        self.refresh()

    def load(self, family: str, values: dict | None = None):
        self.family, self.vars, self.entries = family, {}, {}
        self.kinds = {p["key"]: p for p in FAMILIES[family][1]}
        self.choice.set(next(t for t, f in self.titles.items() if f == family))
        for frame in (self.table, self.options):
            for child in frame.winfo_children():
                child.destroy()
        self.hint.configure(text="")
        self.use_maker.set(False)
        for var in self.maker.values():
            var.set("")
        start = {**defaults(family), **(values or {})}
        self.table.columnconfigure(1, weight=1)
        for column, text in enumerate(("Min", "Nominal", "Max", "\u00b1"), 2):
            ttk.Label(self.table, text=text, style="Optional.TLabel").grid(row=0, column=column)
        self.ranges, symbols, row = {}, {}, 0
        for row, (symbol, label, key) in enumerate(TABLE[family], 1):
            symbols[key] = symbol
            style = "Optional.TLabel" if optional(family, key) else "TLabel"
            ttk.Label(self.table, text=symbol, style=style, font=("TkDefaultFont", 10, "bold"), width=3).grid(
                row=row, column=0, sticky="w")
            ttk.Label(self.table, text=label, style=style).grid(row=row, column=1, sticky="w")
            if key in self.kinds:
                self._field(self.table, key, start[key], row, 4 if key == "height" else 3, 1)
            else:
                self._range(key, start, row)
        done = {key for _, _, key in TABLE[family]} | {f"{k}_{end}" for k in self.ranges for end in ("min", "max")}
        below, other = row, 0
        for p in sorted(FAMILIES[family][1], key=lambda p: p["key"] == "density"):
            if p["key"] in done:
                continue
            label, *keys = OWN_ROWS.get((family, p["key"])) or ROWS.get(p["key"], (p["name"], p["key"]))
            done.update(keys)
            if p["key"] in WITH_TABLE:
                below += 1
                parent, row, first = self.table, below, 3
                ttk.Label(parent, text=label).grid(row=row, column=0, columnspan=3, sticky="w")
            else:
                other += 1
                parent, row, first = self.options, other, 1
                ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
            for column, key in enumerate(keys, first):
                self._field(parent, key, start[key], row, column, 2 if len(keys) == 1 else 1)
        self.has_tab = tk.BooleanVar(value=bool(start.get("ep_w", True)))
        if "ep_w" in self.kinds:
            ttk.Checkbutton(self.table, text="With exposed pad (thermal tab)", variable=self.has_tab,
                            command=self.switch_tab).grid(row=below + 1, column=0, columnspan=6, sticky="w",
                                                          pady=(4, 0))
        self.drawing.symbols = symbols
        self.show_tab()
        self.refresh()

    def switch_tab(self):
        self.show_tab()
        if self.has_tab.get():
            for key in ("ep_w", "ep_h"):
                if self.vars[key].get().strip() in ("", "0"):
                    self.vars[key].set("")
            self.pick("ep_w")
        self.refresh()

    def show_tab(self):
        for key in TAB_FIELDS:
            if key in self.entries:
                self.entries[key].state(["!disabled" if self.has_tab.get() else "disabled"])
        self.show_maker()

    def clear(self):
        wanted = [k for _, _, k in TABLE[self.family] if not optional(self.family, k)] + ["pins", "pins_x", "pins_y"]
        blank = {k: None for key in wanted for k in (key, key + "_min", key + "_max") if k in self.kinds}
        self.load(self.family, {**blank, **{k: 0 for k in ("ep_w", "ep_h") if k in self.kinds}})
        self.hint.configure(text="Type the dimensions from the datasheet. The drawing shows what each letter means.")

    def _range(self, key, start, row):
        size, digits, _ = UNITS[self.shown_unit]
        ends = [None if v is None else v / size for v in (start[key + "_min"], start[key + "_max"])]
        dim = self.ranges[key] = Range(*ends, digits, self.later)
        tip = self.kinds[key + "_min"]["tip"].rsplit(",", 1)[0]
        for column, (part, var) in enumerate(dim.vars.items(), 2):
            entry = ttk.Entry(self.table, textvariable=var, width=8, justify="right")
            entry.grid(row=row, column=column, padx=1, pady=1)
            entry.bind("<FocusIn>", lambda _: self.focus(key, tip))
            entry.bind("<FocusOut>", lambda _: dim.fill())
            self.vars[f"{key}_{part}"], self.entries[f"{key}_{part}"] = var, entry

    def _field(self, parent, key, value, row, column, columns, width=8):
        p = self.kinds[key]
        if p["kind"] == "BOOL":
            var = tk.BooleanVar(value=value)
            widget = ttk.Checkbutton(parent, variable=var)
        elif p["kind"] == "ENUM":
            labels = dict(p["limits"]["choices"])
            var = tk.StringVar(value=labels[value])
            widget = ttk.Combobox(parent, textvariable=var, values=list(labels.values()), state="readonly", width=20)
        else:
            if isinstance(value, (int, float)):
                value = self.text(value) if p["kind"] == "DISTANCE" else show(value)
            var = tk.StringVar(value="" if value is None else value)
            widget = ttk.Entry(parent, textvariable=var, width=width,
                               justify="left" if p["kind"] == "STRING" else "right")
        widget.grid(row=row, column=column, columnspan=columns, padx=1, pady=1,
                    sticky="w" if p["kind"] == "BOOL" else "ew")
        tip = p["tip"].split(";")[0] if key in ("ep_w", "ep_h") else p["tip"]
        widget.bind("<FocusIn>", lambda _: self.focus(key, tip))
        self.vars[key], self.entries[key] = var, widget
        var.trace_add("write", lambda *_: self.later())

    def focus(self, key, tip):
        self.hint.configure(text=tip)
        self.drawing.highlight(key)

    def pick(self, key):
        entry = self.entries.get(key) or self.entries[key + "_nom"]
        entry.focus_set()
        entry.selection_range(0, "end")

    def values(self) -> dict:
        out = {}
        for key, p in self.kinds.items():
            if key in TAB_FIELDS and not self.has_tab.get():
                out[key] = p["default"] if key in ("paste", "via_drill") else 0
                continue
            value = self.vars[key].get()
            if key in ("ep_w", "ep_h") and value.strip() in ("", "0"):
                raise ValueError("type the size of the exposed pad, or untick it")
            if p["kind"] == "ENUM":
                value = next(i for i, label in p["limits"]["choices"] if label == value)
            elif p["kind"] in ("DISTANCE", "REAL", "INTEGER"):
                length = p["kind"] == "DISTANCE"
                value = self.mm(value, p["name"]) if length else number(value, p["name"], p["kind"] == "INTEGER")
                low, high = p["limits"].get("min", 0), p["limits"].get("max", math.inf)
                if not low <= value <= high:
                    low, high = (self.text(v) if length else f"{v:g}" for v in (low, high))
                    raise ValueError(f"{p['name']} must be between {low} and {high}")
            out[key] = value
        for key, dim in self.ranges.items():
            if dim.nominal is not None:
                label = self.kinds[key + "_min"]["name"].replace("Min ", "")
                out[key + "_nom"] = self.mm(dim.nominal, f"{label} nominal")
        return out

    def settings(self) -> dict:
        rules = {}
        for key, label, _ in RULES:
            text = self.rules[key].get()
            rules[key] = None if key == "courtyard" and not text.strip() else (
                number if key == "corner" else self.mm)(text, label)
        rules["corner"] /= 100
        maker = None
        if self.use_maker.get():
            get = lambda key: self.mm(self.maker[key].get(), dict(MAKER)[key])
            rows = self.maker_rows() - {"ep_w", "ep_h"}
            if not self.maker["gap_y"].get().strip():
                rows.discard("gap_y")
            maker = MakerPads(**{key: get(key) for key in rows})
        return dict(rules=Rules(**rules), maker=maker)

    def make(self, **changes):
        values = {**self.values(), **changes}
        if self.use_maker.get() and self.has_tab.get():
            for key in ("ep_w", "ep_h"):
                if key in values and self.maker[key].get().strip():
                    values[key] = self.mm(self.maker[key].get(), dict(MAKER)[key])
        return build(self.family, values, **self.settings())

    def later(self):
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(150, self.refresh)

    def refresh(self):
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = None
        try:
            self.footprint = fp = self.make()
        except ValueError as e:
            self.footprint = None
            self.title.configure(text="Check the input")
            self.notes.configure(text=self.in_unit(str(e)[:1].upper() + str(e)[1:]), foreground=BAD)
        else:
            self.title.configure(text=fp.name)
            self.notes.configure(text=self.in_unit("\n".join(fp.warnings)) or "No warnings",
                                 foreground=WARN if fp.warnings else GOOD)
        self.preview.show(self.footprint, self.show_check())
        self.show_sizes()
        self.show_drawing()
        self.button.state(["!disabled" if self.footprint else "disabled"])

    def choose_check(self):
        path = filedialog.askopenfilename(title="Choose the footprint to check",
                                          filetypes=[("KiCad footprint", "*.kicad_mod")])
        if path:
            self.check(path)

    def check(self, path):
        """Compare a .kicad_mod file with the current form until told to stop."""
        self.checked = None
        if path:
            try:
                self.checked = Path(path).stem, Path(path).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as e:
                messagebox.showerror("Check a footprint", str(e))
        if self.checked:
            self.stop.pack(side="left", padx=(8, 0))
            self.checking.grid(row=7, column=0, columnspan=4, sticky="w", pady=(6, 0))
        else:
            self.stop.pack_forget()
            self.checking.grid_forget()
        self.refresh()

    def show_check(self) -> list:
        """Write the result of the check, and return the pads to draw."""
        if not self.checked or not self.footprint:
            self.checking.configure(text="")
            return []
        name, text = self.checked
        try:
            match = compare(text, {d: self.make(density=d.value) for d in Density})
        except ValueError as e:
            self.checking.configure(text=f"{name}: {self.in_unit(str(e))}", foreground=BAD)
            return []
        lines = match.lines[:5] + ([f"and {len(match.lines) - 5} more lines"] if len(match.lines) > 5 else [])
        self.checking.configure(text=self.in_unit("\n".join([f"{name}: {match.summary}", *lines])),
                                foreground=GOOD if match.ok else WARN)
        return match.pads

    def show_drawing(self):
        """Draw the typed sizes, or the example's where a field is empty."""
        sizes, example = {}, defaults(self.family)
        numbers = [k for k, p in self.kinds.items() if p["kind"] in ("DISTANCE", "REAL", "INTEGER")]
        for key in dict.fromkeys([k for _, _, k in TABLE[self.family]] + numbers):
            low, high = example.get(key + "_min"), example.get(key + "_max")
            if key in self.kinds or low is not None:
                sizes[key] = example[key] if key in self.kinds else (low + high) / 2
                try:
                    read = self.mm if key not in self.kinds or self.kinds[key]["kind"] == "DISTANCE" else number
                    sizes[key] = read(self.vars[key if key in self.kinds else key + "_nom"].get())
                except ValueError:
                    pass
        for key, body in (("ep_w", "body_x"), ("ep_h", "body_y")):
            if key in sizes:
                sizes[key] = (sizes[key] or sizes[body] / 2) if self.has_tab.get() else 0
        for key, p in self.kinds.items():
            if p["kind"] == "ENUM":
                sizes[key] = next(i for i, label in p["limits"]["choices"] if label == self.vars[key].get())
        kind = self.vars["prefix"].get() if "prefix" in self.vars else ""
        self.drawing.show(self.family, sizes, {"Diode": "K", "LED": "K", "Tantalum capacitor": "+",
                                              "Electrolytic capacitor": "+"}.get(kind, ""))

    def browse(self):
        folder = filedialog.askdirectory(title="Choose a KiCad library folder (.pretty)")
        if folder:
            self.folder.set(folder)

    def save(self):
        self.refresh()
        if not self.footprint:
            return
        try:
            footprints = [self.footprint]
            if self.all_levels.get() and "density" in self.kinds:
                name = self.values()["name"].strip()
                footprints = [self.make(density=level, name=name and name + end)
                              for level, end in (("N", ""), ("M", "_M"), ("L", "_L"))]
            folder = Path(self.folder.get())
            model = self.with_model.get()
            old = [path.name for fp in footprints for path in files(fp, folder, model) if path.exists()]
            question = "\n".join(["These files are already there:", *old, "Replace?"])
            if old and not messagebox.askyesno("Save footprint", question):
                return
            paths = [save(fp, folder, overwrite=bool(old), model=model) for fp in footprints]
        except (OSError, ValueError) as e:
            messagebox.showerror("Save footprint", str(e))
            return
        what = paths[0] if len(paths) == 1 else f"{len(paths)} footprints in {folder}"
        self.hint.configure(text=f"Saved {what}" + (
            ". Type the height for an exact 3D model; this one has a typical height"
            if model and footprints[0].solids and not self.values().get("height", 1) else ""))


def main() -> int:
    if sys.platform == "win32":  # sharp text on scaled displays
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk()
    if sys.platform.startswith("linux"):
        ttk.Style(root).theme_use("clam")
    App(root)
    root.geometry("1180x800")
    root.minsize(960, 700)
    root.mainloop()
    return 0
