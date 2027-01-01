"""Package drawings of the through-hole parts, for the window."""
from __future__ import annotations

import math

INK, BODY, LEAD, PAPER = "#33475b", "#e9edf1", "#b9c3cc", "white"
MOST = 6


def few(pins):
    return max(1, min(int(pins), MOST))


class Frame:
    """Fits a box in millimetres into the canvas."""

    def __init__(self, view, x0, y0, x1, y1):
        self.view = view
        w, h = view.winfo_width(), view.winfo_height()
        left, right, top, bottom = 62, 70, 42, 64
        self.k = min((w - left - right) / max(x1 - x0, 1e-6), (h - top - bottom) / max(y1 - y0, 1e-6))
        self.ox = (left + w - right) / 2 - (x0 + x1) / 2 * self.k
        self.oy = (top + h - bottom) / 2 - (y0 + y1) / 2 * self.k
        self.top, self.below = self.Y(y0) - 18, self.Y(y1) + 22
        self.before, self.after = self.X(x0) - 22, self.X(x1) + 24

    def X(self, x):
        return self.ox + x * self.k

    def Y(self, y):
        return self.oy + y * self.k

    def box(self, x0, y0, x1, y1, fill=LEAD, width=1, **style):
        self.view.create_rectangle(self.X(x0), self.Y(y0), self.X(x1), self.Y(y1), fill=fill, outline=INK, width=width,
                                   **style)

    def disc(self, x, y, d, fill=LEAD, width=1, **style):
        self.view.create_oval(self.X(x - d / 2), self.Y(y - d / 2), self.X(x + d / 2), self.Y(y + d / 2), fill=fill,
                              outline=INK, width=width, **style)

    def dot(self, x, y):
        self.view.create_oval(self.X(x) - 4, self.Y(y) - 4, self.X(x) + 4, self.Y(y) + 4, fill=INK, outline="")

    def note(self, x, y, text):
        self.view.create_text(self.X(x), self.Y(y), text=text, fill=INK, font=("TkDefaultFont", 11, "bold"))

    def across(self, key, x0, x1, at, start=None):
        self.view.across(key, self.X(x0), self.X(x1), at, None if start is None else self.Y(start))

    def down(self, key, y0, y1, at, start=None):
        self.view.down(key, self.Y(y0), self.Y(y1), at, None if start is None else self.X(start))


def dip(view, v):
    two = v["rows"] == "2"
    n = few(v["pins"] / 2 if two else v["pins"])
    bx, by, row, c = v["body_x"] / 2, v["body_y"] / 2, v["row"] / 2 if two else 0, v["lead_thick"]
    step = min(v["pitch"], 2 * by / n)
    b = min(v["lead_width"] * (v["pins"] / (2 if two else 1)) / n, 0.5 * step)
    ys = [(i - (n - 1) / 2) * step for i in range(n)]
    f = Frame(view, -max(bx, row + c / 2), -by, max(bx, row + c / 2), by)
    f.box(-bx, -by, bx, by, BODY, 2)
    for s in (-1, 1) if two else (1,):
        for y in ys:
            if two and row > bx:
                f.box(s * bx, y - b / 2, s * (row - c / 2), y + b / 2, PAPER)
            f.box(s * row - c / 2, y - b / 2, s * row + c / 2, y + b / 2)
    f.dot(-bx + 12 / f.k, -by + 12 / f.k)
    f.across("body_x", -bx, bx, f.below, by)
    f.down("body_y", -by, by, f.after, bx)
    if two:
        f.across("row", -row, row, f.below + 24, ys[-1] + b / 2)
    f.across("lead_thick", -row - c / 2, -row + c / 2, f.top, ys[0] - b / 2)
    f.down("lead_width", ys[-1] - b / 2, ys[-1] + b / 2, f.before, -row)
    if n > 1:
        f.down("pitch", ys[0], ys[1], f.before, -row)


def header(view, v):
    rows, n, pitch, a = int(max(1, min(v["rows"], 4))), few(v["pins"]), v["pitch"], v["lead_width"]
    row = v["row"] or pitch
    high = (v["plastic_y"] or v["pins"] * pitch) - (v["pins"] - n) * pitch
    last, half = (rows - 1) * row, max(high, n * pitch * 0.9) / 2
    way = -1 if v["kind"] == "PinSocket" else 1
    ys = [(i - (n - 1) / 2) * pitch for i in range(n)]
    xs = [way * i * row for i in range(rows)]
    end = last
    if v["angle"] == "angled":
        x0, x1 = last + v["body_out"], last + v["body_out"] + (v["plastic_x"] or pitch)
        end = x1 + (v["pin_out"] if v["kind"] == "PinHeader" else 0)
        edges = sorted((way * -a, way * end))
    else:
        wide = v["plastic_x"] or last + pitch
        x0, x1 = (last - wide) / 2, (last + wide) / 2
        edges = sorted((way * x0, way * x1))
    f = Frame(view, edges[0], -half, edges[1], half)
    left, right = sorted((way * x0, way * x1))
    if v["angle"] == "angled":
        for y in ys:
            a0, a1 = sorted((0, way * end))
            f.box(a0, y - a / 2, a1, y + a / 2, PAPER)
    f.box(left, -half, right, half, BODY, 2)
    for i, y in enumerate(ys):
        for x in xs:
            if v["pin_shape"] == "round":
                f.disc(x, y, a)
            else:
                f.box(x - a / 2, y - a / 2, x + a / 2, y + a / 2, INK if not i and x == 0 else LEAD)
    angled = v["angle"] == "angled"
    f.across("plastic_x", left, right, f.top if angled else f.below, -half if angled else half)
    f.down("plastic_y", -half, half, f.after, edges[1])
    f.across("lead_width", -a / 2, a / 2, f.top, ys[0] - a / 2)
    if n > 1:
        f.down("pitch", ys[0], ys[1], f.before, edges[0])
    if rows > 1:
        f.across("row", *sorted(xs[:2]), f.below + 24, ys[-1])
    if v["angle"] == "angled":
        f.across("body_out", *sorted((way * last, way * x0)), f.below + 24 * (rows == 1), ys[-1])
        if end > x1:
            f.across("pin_out", *sorted((way * x1, way * end)), f.below, ys[-1])


def axial(view, v):
    length, d, b = v["length"], v["width"], v["lead_width"]
    pitch = v["pitch"] or length * 1.6
    f = Frame(view, -max(pitch, length) / 2 - b, -d / 2, max(pitch, length) / 2 + b, d / 2)
    f.box(-pitch / 2, -b / 2, pitch / 2, b / 2)
    f.box(-length / 2, -d / 2, length / 2, d / 2, BODY, 2)
    if view.mark == "+":
        f.note(-0.42 * length, 0, "+")
    else:
        view._band(f.X(-length * 0.38), f.Y(-d / 2), f.Y(d / 2), f.k * length)
    for s in (-1, 1):
        f.disc(s * pitch / 2, 0, 2 * b, PAPER)
        f.disc(s * pitch / 2, 0, b, INK)
    f.across("length", -length / 2, length / 2, f.below, d / 2)
    f.across("pitch", -pitch / 2, pitch / 2, f.below + 24, b)
    f.down("width", -d / 2, d / 2, f.after, length / 2)
    f.down("lead_width", -b / 2, b / 2, f.before, -pitch / 2)


def radial(view, v):
    w, h = v["body_x"], v["body_x"] if v["shape"] == "round" else v["body_y"]
    p, e, b = v["pitch"] / 2, v["offset"] / 2, v["lead_width"]
    x, y = max(w / 2, p + b), max(h / 2, e + b)
    f = Frame(view, -x, -y, x, y)
    if v["shape"] == "round":
        f.disc(0, 0, w, BODY, 2)
    elif v["shape"] == "rect":
        f.box(-w / 2, -h / 2, w / 2, h / 2, BODY, 2)
    else:
        r = min(w, h) / 2
        points = []
        for k in range(49):
            a = 2 * math.pi * k / 48
            c, s = math.cos(a), math.sin(a)
            points += [f.X(math.copysign(w / 2 - r, c) + r * c), f.Y(math.copysign(h / 2 - r, s) + r * s)]
        view.create_polygon(*points, fill=BODY, outline=INK, width=2)
    t = v["lead_t"] or b
    for s in (-1, 1):
        if v["lead_t"]:
            f.box(s * p - b / 2, s * e - t / 2, s * p + b / 2, s * e + t / 2)
        else:
            f.disc(s * p, s * e, b)
    if view.mark:
        f.note(-p - b / 2 - 10 / f.k, -e - 10 / f.k, view.mark)
    f.across("body_x", -w / 2, w / 2, f.below, 0)
    if v["shape"] != "round":
        f.down("body_y", -h / 2, h / 2, f.after, 0)
    f.across("pitch", -p, p, f.top, -e)
    f.across("lead_width", p - b / 2, p + b / 2, f.Y(e) + 30, e)
    if e:
        f.down("offset", -e, e, f.before, -p)


def transistor(view, v):
    n, pitch, b, c = few(v["pins"]), v["pitch"], v["lead_width"], v["lead_thick"]
    w, t, lying = v["body_x"], v["body_y"], v["mount"] == "horizontal"
    back = v["back"] or (w / 2 if v["mount"] == "round" else t / 2)
    xs = [(i - (n - 1) / 2) * pitch for i in range(n)]
    lead = [-v["stagger"] if i % 2 else 0 for i in range(n)]
    if lying:
        out, length = v["body_out"], v["body_len"]
        f = Frame(view, -w / 2, -out - length, w / 2, c)
        for x in xs:
            f.box(x - b / 2, -out, x + b / 2, c / 2, PAPER)
        f.box(-w / 2, -out - length, w / 2, -out, BODY, 2)
        if v["tab_hole"]:
            f.disc(0, -out - length + v["tab_hole_at"], v["tab_hole"], PAPER)
        f.down("body_out", -out, 0, f.after, w / 2)
        f.down("body_len", -out - length, -out, f.after + 20, w / 2)
        f.across("body_x", -w / 2, w / 2, f.top, -out - length)
    else:
        f = Frame(view, -w / 2, -back, w / 2, t - back)
        if v["mount"] == "round":
            r = w / 2
            flat = max(-r, min(r, t - back - (r - back)))
            a = math.asin(flat / r)
            points = []
            for k in range(41):
                u = math.pi - a + (math.pi + 2 * a) * k / 40
                points += [f.X(r * math.cos(u)), f.Y(r - back + r * math.sin(u))]
            view.create_polygon(*points, fill=BODY, outline=INK, width=2)
        else:
            f.box(-w / 2, -back, w / 2, t - back, BODY, 2)
            f.box(-w / 2, -back, w / 2, -back + 0.3 * t, LEAD)
        f.down("body_y", -back, t - back, f.after, w / 2)
        f.down("back", -back, 0, f.before, xs[0])
        f.across("body_x", -w / 2, w / 2, f.top, -back)
    for i, (x, y) in enumerate(zip(xs, lead)):
        f.box(x - b / 2, y - c / 2, x + b / 2, y + c / 2, INK if not i else LEAD)
    f.across("pitch", xs[0], xs[1], f.below, 0)
    f.across("lead_width", xs[-1] - b / 2, xs[-1] + b / 2, f.below + (24 if n < 3 or lying else 0), 0)
    if not lying:
        f.down("lead_thick", lead[-1] - c / 2, lead[-1] + c / 2, f.X(xs[-1] + b / 2) + 30, xs[-1])


def round_can(view, v):
    d, circle, b, n = v["body_x"], v["circle"], v["lead_width"], int(max(2, min(v["pins"], 24)))
    step = v["step"] or {2: 180, 3: 90}.get(n, 360 / n)
    reach = d / 2 + 0.72 * v["tab_len"]
    f = Frame(view, -reach, -reach, d / 2, d / 2)
    a = math.radians(180 + v["tab_angle"])
    c, s, half = math.cos(a), math.sin(a), v["tab_width"] / 2
    if v["tab_len"]:
        points = [q for u, w in ((0, -half), (d / 2 + v["tab_len"], -half), (d / 2 + v["tab_len"], half), (0, half))
                  for q in (f.X(u * c - w * s), f.Y(u * s + w * c))]
        view.create_polygon(*points, fill=BODY, outline=INK, width=2)
        for text, u in (("j", 9), ("k", 21)):
            f.note((d / 2 + v["tab_len"]) * c - u / f.k, (d / 2 + v["tab_len"]) * s, text)
    f.disc(0, 0, d, BODY, 2)
    if v["can"]:
        f.disc(0, 0, v["can"], "")
        f.across("can", -v["can"] / 2, v["can"] / 2, f.top, 0)
    f.disc(0, 0, circle, "", dash=(4, 3))
    for i in range(n):
        t = math.radians(i * step)
        f.disc(-circle / 2 * math.cos(t), circle / 2 * math.sin(t), b, INK if not i else LEAD)
    f.note(-circle / 2 + b / 2 + 10 / f.k, 0, "1")
    f.across("body_x", -d / 2, d / 2, f.below, 0)
    f.across("circle", -circle / 2, circle / 2, f.below + 24, 0)
    f.down("lead_width", -b / 2, b / 2, f.before, -circle / 2)


def pga(view, v):
    nx, ny, p = few(v["pins_x"]), few(v["pins_y"]), v["pitch"]
    bx, by = v["body_x"] / 2, v["body_y"] / 2
    step_x, step_y = (p * (q - 1) / max(n - 1, 1) if q > n else p for q, n in ((v["pins_x"], nx), (v["pins_y"], ny)))
    b = min(v["lead_width"] * step_x / p, 0.5 * min(step_x, step_y))
    f = Frame(view, -bx, -by, bx, by)
    f.box(-bx, -by, bx, by, BODY, 2)
    xs, ys = ([(i - (n - 1) / 2) * s for i in range(n)] for n, s in ((nx, step_x), (ny, step_y)))
    for x in xs:
        for y in ys:
            f.disc(x, y, b, INK if (x, y) == (xs[0], ys[0]) else LEAD)
    f.across("body_x", -bx, bx, f.below, by)
    f.down("body_y", -by, by, f.after, bx)
    f.across("lead_width", xs[-1] - b / 2, xs[-1] + b / 2, f.top, ys[0])
    if ny > 1:
        f.down("pitch", ys[0], ys[1], f.before, xs[0])


def screw(view, v):
    d, pad, head = v["hole"], v["pad"], v["head"]
    size = max(d, pad, head)
    f = Frame(view, -size / 2, -size / 2, size / 2, size / 2)
    if pad:
        f.disc(0, 0, pad, "#e3b7a0", 2)
    f.disc(0, 0, d, PAPER, 2)
    if head:
        f.disc(0, 0, head, "", dash=(4, 3))
        f.across("head", -head / 2, head / 2, f.top, 0)
    n = int(min(v["vias"], 60)) if pad else 0
    for k in range(n):
        a, r = 2 * math.pi * k / n, (d + pad) / 4
        f.disc(r * math.cos(a), r * math.sin(a), v["via_drill"], PAPER)
    f.across("hole", -d / 2, d / 2, f.below, 0)
    if pad:
        f.across("pad", -pad / 2, pad / 2, f.below + 24, 0)


def sma(view, v):
    a, b, length, out = v["inner"] / 2, v["outer"] / 2, v["length"], v["body_out"]
    half, s = max(b, v["body_width"] / 2), v["signal"] / 2
    f = Frame(view, -1.5 * length, -half, out, half)
    f.box(-1.5 * length, -half, 0, half, "#dfe9dd")
    for sign in (-1, 1):
        y0, y1 = sorted((sign * a, sign * b))
        f.box(-length, y0, -v["edge"], y1, "#e3b7a0")
    f.box(-length, -s, -v["edge"], s, "#e3b7a0")
    f.box(0, -v["body_width"] / 2, out * 0.2, v["body_width"] / 2, BODY, 2)
    f.box(out * 0.2, -v["body_width"] * 0.32, out, v["body_width"] * 0.32, BODY, 2)
    f.note(-length / 2, 0, "1")
    f.note(-length / 2, (a + b) / 2, "2")
    f.across("length", -length, 0, f.top, -half)
    f.across("body_out", 0, out, f.below, half)
    f.down("signal", -s, s, f.X(-length) - 16, -length)
    f.down("inner", -a, a, f.before + 14, -length)
    f.down("outer", -b, b, f.before - 8, -length)
    f.down("body_width", -v["body_width"] / 2, v["body_width"] / 2, f.after, out * 0.2)


def jack(view, v):
    w, half, leg, d = v["body_width"] / 2, v["spacing"] / 2, v["leg"], v["lead_width"]
    out = v["body_out"] if v["angle"] == "angled" else w
    f = Frame(view, -w, -w, out, w)
    f.box(-w, -w, w, w, BODY, 2)
    if out > w:
        f.box(w, -0.45 * 2 * w, out, 0.45 * 2 * w, BODY, 2)
        f.across("body_out", 0, out, f.below + 24, 0)
    else:
        f.disc(0, 0, 1.8 * w, "")
    for x in (-half, half):
        for y in (-half, half):
            f.box(x - leg / 2, y - leg / 2, x + leg / 2, y + leg / 2)
    f.disc(0, 0, d, INK)
    if v["pin_hole"]:
        f.disc(0, 0, v["pin_hole"], "", dash=(3, 2))
        f.note(0, 0.9 * half, "d1")
    if v["leg_hole"]:
        f.disc(-half, half, v["leg_hole"], "", dash=(3, 2))
        f.note(-half, half - v["leg_hole"] / 2 - 12 / f.k, "b1")
    f.across("spacing", -half, half, f.top, -half)
    f.across("body_width", -w, w, f.below, w)
    f.down("lead_width", -d / 2, d / 2, f.before, 0)
    f.down("leg", half - leg / 2, half + leg / 2, f.after, half)


def can_frame(view, v):
    x, y, p, w = v["can_x"] / 2, v["can_y"] / 2, v["pad"] / 2, v["wall"]
    f = Frame(view, -x - p, -y - p, x + p, y + p)
    f.box(-x + w / 2 - p, -y + w / 2 - p, x - w / 2 + p, y - w / 2 + p, "#e3b7a0")
    f.box(-x + w / 2 + p, -y + w / 2 + p, x - w / 2 - p, y - w / 2 - p, PAPER)
    f.box(-x, -y, x, y, "", 2)
    f.box(-x + w, -y + w, x - w, y - w, "")
    f.across("can_x", -x, x, f.below, y)
    f.down("can_y", -y, y, f.after, x)
    f.across("pad", x - w / 2 - p, x - w / 2 + p, f.top, -y)
    f.down("wall", y - w, y, f.before, -x)


def fence(view, v):
    x, y = v["area_x"] / 2, (v["area_x"] if v["shape"] == "round" else v["area_y"]) / 2
    d = v["via_drill"] + 0.3
    f = Frame(view, -x - d, -y - d, x + d, y + d)
    (f.disc(0, 0, 2 * x, BODY) if v["shape"] == "round" else f.box(-x, -y, x, y, BODY))
    n = 10
    for i in range(4 * n):
        t = i / n % 1 * 2 - 1
        u, w = [(t, -1), (1, t), (-t, 1), (-1, -t)][i // n]
        if v["shape"] == "round":
            u, w = math.cos(math.pi * i / 2 / n), math.sin(math.pi * i / 2 / n)
        a, b = u * (x + d / 2), w * (y + d / 2)
        if not (abs(u) > 0.7 and abs(b) < (v["left"] if u < 0 else v["right"]) / 2 + d / 2 and v["left" if u < 0 else "right"]):
            f.disc(a, b, d, "#e3b7a0")
            f.disc(a, b, v["via_drill"], PAPER)
    f.across("area_x", -x, x, f.below, 0)
    if v["shape"] != "round":
        f.down("area_y", -y, y, f.after, 0)
    if v["left"]:
        f.down("left", -v["left"] / 2, v["left"] / 2, f.before, -x - d)
    if v["right"]:
        f.down("right", -v["right"] / 2, v["right"] / 2, f.after + 22, x + d)


DRAW = {"sma": sma, "jack": jack, "shield": can_frame, "fence": fence, "dip": dip, "header": header, "axial": axial, "radial": radial, "to": transistor, "tocan": round_can, "pga": pga,
        "hole": screw}
# A length of 0 here means that the part does not have it, or that it is worked out.
MAY_BE_ZERO = {"row", "plastic_x", "plastic_y", "pitch", "lead_t", "offset", "back", "tab_hole", "tab_hole_at", "stagger", "can",
               "left", "right", "edge", "pin_hole", "leg_hole", "segment", "gap", "tab_len", "tab_width", "pad", "head", "vias", "via_drill", "via_pitch", "height", "step", "tab_angle", "body_out", "pin_out"}


def draw(view, family, v):
    if any(not x > 0 for key, x in v.items() if isinstance(x, (int, float)) and key not in MAY_BE_ZERO):
        return
    if family not in ("axial", "hole", "sma", "jack", "shield", "fence") and not v["pitch" if "pitch" in v else "circle"] > 0:
        return
    DRAW[family](view, v)
    if max(v.get("pins", 0) / (2 if v.get("rows") == "2" else 1), v.get("pins_x", 0), v.get("pins_y", 0)) > MOST \
            and family in ("dip", "header", "to", "pga"):
        view.create_text(8, 6, anchor="nw", text="Fewer pins drawn", fill="#777777")
