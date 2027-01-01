"""Labelled package drawing for the window."""
from __future__ import annotations

import tkinter as tk

from . import hole_drawing

INK, BODY, LEAD, ACCENT = "#33475b", "#e9edf1", "#b9c3cc", "#d35400"
MOST_PINS = 6


def fewer(pins, pitch, width):
    """Pin positions and width. Long rows are drawn with fewer, larger pins."""
    n = min(int(pins), MOST_PINS)
    if n < pins:
        larger = (pins - 1) / (n - 1)
        pitch, width = pitch * larger, min(width * larger, pitch * larger * 0.6)
    return [(i - (n - 1) / 2) * pitch for i in range(n)], width


class PackageView(tk.Canvas):
    def __init__(self, parent, pick):
        super().__init__(parent, width=410, height=270, background="white", highlightthickness=1,
                         highlightbackground="#c5ccd3")
        self.pick, self.symbols, self.family, self.sizes, self.key = pick, {}, None, {}, None
        self.mark = ""
        self.bind("<Configure>", lambda _: self.draw())

    def show(self, family, sizes, mark=""):
        if family != self.family:
            self.key = None
        self.family, self.sizes, self.mark = family, sizes, mark
        self.draw()

    def highlight(self, key):
        self.key = key
        self.draw()

    def draw(self):
        self.delete("all")
        w, h, v = self.winfo_width(), self.winfo_height(), self.sizes
        if not self.family or w < 150 or h < 150:
            return
        if self.family in hole_drawing.DRAW:
            hole_drawing.draw(self, self.family, v)
            return
        body_x, body_y = (v["length"], v["width"]) if self.family in ("chip", "melf") else (v["body_x"], v["body_y"])
        span_x, span_y = max(v.get("span_x", 0), body_x), max(v.get("span_y", 0), body_y)
        if min(body_x, body_y) <= 0:
            return
        left, right, top, bottom = 58, 66, 40, 62
        k = min((w - left - right) / span_x, (h - top - bottom) / span_y)
        cx, cy = (left + w - right) / 2, (top + h - bottom) / 2
        box = lambda x0, y0, x1, y1, **style: self.create_rectangle(
            cx + x0 * k, cy + y0 * k, cx + x1 * k, cy + y1 * k, **style)
        bx, by = body_x / 2, body_y / 2
        if self.family != "tab":
            box(-bx, -by, bx, by, fill=BODY, outline=INK, width=2)
        near_x, near_y = cy + span_y / 2 * k + 24, cx + span_x / 2 * k + 24
        X, Y = lambda x: cx + x * k, lambda y: cy + y * k

        if self.family in ("chip", "melf"):
            t = v["terminal"]
            self._band(X(-bx + t), Y(-by), Y(by), k * body_x)
            for x0 in (-bx, bx - t):
                box(x0, -by, x0 + t, by, fill=LEAD, outline=INK)
            self.across("length", X(-bx), X(bx), near_x, Y(by))
            self.down("width", Y(-by), Y(by), near_y, X(bx))
            self.across("terminal", X(-bx), X(-bx + t), Y(-by) - 18, Y(-by))
            return

        if self.family == "tab":
            tip, out = span_x / 2, v["tab_out"]
            edge, half = tip - out, v["tab_width"] / 2
            ys, b = fewer(v["pins"], v["pitch"], v["lead_width"])
            for y in ys:
                box(-tip, y - b / 2, edge - body_x, y + b / 2, fill=LEAD, outline=INK)
            box(edge, -half, tip, half, fill=LEAD, outline=INK)
            box(edge - body_x, -by, edge, by, fill=BODY, outline=INK, width=2)
            box(tip - v["tab_len"], -half, tip, half, outline=INK, dash=(4, 3))
            if 1 <= v.get("joined", 0) <= len(ys) == v["pins"]:
                y = ys[int(v["joined"]) - 1]
                box(edge - body_x, y - b / 2, max(tip - v["tab_len"], edge - body_x), y + b / 2, outline=INK,
                    dash=(4, 3))
            for y in ys:
                box(-tip, y - b / 2, -tip + v["lead_len"], y + b / 2, outline=INK, dash=(4, 3))
            above, beside = Y(-by) - 18, X(-tip) - 20
            self.across("body_x", X(edge - body_x), X(edge), near_x, Y(by))
            self.across("span_x", X(-tip), X(tip), near_x + 24, Y(half))
            self.down("body_y", Y(-by), Y(by), near_y, X(edge))
            self.down("tab_width", Y(-half), Y(half), X(edge - body_x * 0.3))
            self.across("tab_len", X(tip - v["tab_len"]), X(tip), Y(by * 0.45))
            self.across("tab_out", X(edge), X(tip), above, Y(-half))
            if ys:
                self.across("lead_len", X(-tip), X(-tip + v["lead_len"]), above, Y(ys[0] - b / 2))
                self.down("lead_width", Y(ys[-1] - b / 2), Y(ys[-1] + b / 2), beside, X(-tip))
                if len(ys) > 1:
                    self.down("pitch", Y(ys[0]), Y(ys[1]), beside, X(-tip))
            if v["pins"] > MOST_PINS:
                self.create_text(8, h - 6, anchor="sw", text="Fewer leads drawn", fill="#777777")
            return

        if self.family == "crystal":
            a, b, s = v["lead_len"], v["lead_width"], v["setback"]
            four = v["pins"] != 2
            for x in (s - bx, bx - s - a):
                for y in (s - by, by - s - b) if four else (-b / 2,):
                    box(x, y, x + a, y + b, fill=LEAD, outline=INK)
            low = by - s if four else b / 2
            self.create_text(X(s - bx + a / 2), Y(low - b / 2), text="1", fill=INK, font=("TkDefaultFont", 11, "bold"))
            self.across("body_x", X(-bx), X(bx), near_x, Y(by))
            self.down("body_y", Y(-by), Y(by), near_y, X(bx))
            self.across("lead_len", X(s - bx), X(s - bx + a), Y(-by) - 18, Y(low - b if not four else s - by))
            self.down("lead_width", Y(low - b), Y(low), X(-bx) - 20, X(s - bx))
            if s > 0:
                self.across("setback", X(bx - s), X(bx), Y(-by) - 18, Y(-by))
            return

        if self.family in ("molded", "can"):
            b, tip = v["lead_width"] / 2, span_x / 2
            for s in (-1, 1):
                box(s * bx, -b, s * tip, b, fill=LEAD, outline=INK)
                box(s * (tip - v["lead_len"]), -b, s * tip, b, outline=INK, dash=(4, 3))
            if self.family == "can" and v["can"] > 0:
                r = v["can"] / 2
                self.create_oval(X(-r), Y(-r), X(r), Y(r), outline=INK)
                self.across("can", X(-r), X(r), Y(0))
            self._band(X(-bx), Y(-by), Y(by), k * body_x)
            self.across("body_x", X(-bx), X(bx), near_x, Y(by))
            self.across("span_x", X(-tip), X(tip), near_x + 24, Y(b))
            self.down("body_y", Y(-by), Y(by), near_y, X(bx))
            self.across("lead_len", X(-tip), X(-tip + v["lead_len"]), Y(-by) - 18, Y(-b))
            self.down("lead_width", Y(-b), Y(b), X(-tip) - 20, X(-tip))
            return

        if self.family == "bga":
            xs, d = fewer(v["pins_x"], v["pitch"], v["ball"])
            ys, d_rows = fewer(v["pins_y"], v["pitch"], v["ball"])
            r = min(d, d_rows) / 2
            for i, x in enumerate(xs):
                for j, y in enumerate(ys):
                    if v.get("stagger") and (i + j) % 2 != (v["stagger"] == "A2"):
                        continue
                    self.create_oval(X(x - r), Y(y - r), X(x + r), Y(y + r), fill=LEAD, outline=INK)
            self.create_oval(X(-bx) + 5, Y(-by) + 5, X(-bx) + 13, Y(-by) + 13, fill=INK, outline="")
            self.across("body_x", X(-bx), X(bx), near_x, Y(by))
            self.down("body_y", Y(-by), Y(by), near_y, X(bx))
            if xs and ys:
                last = len(xs) - 1
                if v.get("stagger") and last and last % 2 != (v["stagger"] == "A2"):
                    last -= 1
                self.across("ball", X(xs[last] - r), X(xs[last] + r), Y(-by) - 18, Y(ys[0]))
                if len(ys) > 1:
                    self.down("pitch", Y(ys[0]), Y(ys[1]), X(-bx) - 20, X(xs[0]))
            if max(v["pins_x"], v["pins_y"]) > MOST_PINS:
                self.create_text(8, 6, anchor="nw", text="Fewer balls drawn", fill="#777777")
            return

        gull = self.family != "qfn"
        inset, length = v.get("setback", 0), v["lead_len"]
        sides = v["pins"] / 2 if "pins" in v else v["pins_y"]
        rows = v.get("pins_x", 0)
        tip_x, tip_y = (span_x / 2, span_y / 2) if gull else (bx - inset, by - inset)
        ys, b = fewer(sides, v["pitch"], v["lead_width"])
        xs, b_rows = fewer(rows, v["pitch"], v["lead_width"])
        for s in (-1, 1):
            for y in ys:
                if gull:
                    box(s * bx, y - b / 2, s * tip_x, y + b / 2, fill="white", outline=INK)
                box(s * (tip_x - length), y - b / 2, s * tip_x, y + b / 2, fill=LEAD, outline=INK)
            for x in xs:
                if gull:
                    box(x - b_rows / 2, s * by, x + b_rows / 2, s * tip_y, fill="white", outline=INK)
                box(x - b_rows / 2, s * (tip_y - length), x + b_rows / 2, s * tip_y, fill=LEAD, outline=INK)
        r = 4
        dot = (X(-bx) + 12, Y(-by) + 12) if gull else (X(-tip_x + length) + 9, Y(-tip_y + (length if xs else 0)) + 9)
        if self.family == "plcc":
            dot = X(0), Y(-tip_y + length) + 9
        self.create_oval(dot[0] - r, dot[1] - r, dot[0] + r, dot[1] + r, fill=INK, outline="")

        ep_x, ep_y = v.get("ep_w", 0) / 2, v.get("ep_h", 0) / 2
        if ep_x > 0 and ep_y > 0:
            box(-ep_x, -ep_y, ep_x, ep_y, outline=INK, dash=(4, 3))
            self.across("ep_w", X(-ep_x), X(ep_x), Y(ep_y * 0.55))
            self.down("ep_h", Y(-ep_y), Y(ep_y), X(ep_x * 0.55))
        if gull:
            self.across("body_x", X(-bx), X(bx), near_x, Y(by))
            self.across("span_x", X(-tip_x), X(tip_x), near_x + 24, Y(ys[-1]) if ys else None)
            self.down("body_y", Y(-by), Y(by), near_y, X(bx))
            if "span_y" in v:
                self.down("span_y", Y(-tip_y), Y(tip_y), near_y + 26, X(xs[-1]) if xs else None)
        else:
            self.across("body_x", X(-bx), X(bx), near_x, Y(by))
            self.down("body_y", Y(-by), Y(by), near_y, X(bx))
        if ys:
            above = Y(-span_y / 2) - 16
            self.across("lead_len", X(-tip_x), X(-tip_x + length), above, Y(ys[0] - b / 2))
            if inset > 0:
                self.across("setback", X(tip_x), X(bx), above, Y(ys[0] - b / 2))
            beside = X(-span_x / 2) - 20
            self.down("lead_width", Y(ys[-1] - b / 2), Y(ys[-1] + b / 2), beside, X(-tip_x))
            if len(ys) > 1:
                self.down("pitch", Y(ys[0]), Y(ys[1]), beside, X(-tip_x))
        if max(sides, rows) > MOST_PINS:
            self.create_text(w - 8, 6, anchor="ne", text="Fewer pins drawn", fill="#777777")

    def _band(self, x, y0, y1, length):
        if self.mark:
            self.create_rectangle(x, y0, x + length * 0.07, y1, fill=INK, outline=INK)
            self.create_text(x + length * 0.07 + 12, (y0 + y1) / 2, text=self.mark, fill=INK,
                             font=("TkDefaultFont", 13, "bold"))

    def across(self, key, x0, x1, y, start=None):
        self._line(key, (x0, y), (x1, y), [] if start is None else [(x, start, x, y) for x in (x0, x1)])

    def down(self, key, y0, y1, x, start=None):
        self._line(key, (x, y0), (x, y1), [] if start is None else [(start, y, x, y) for y in (y0, y1)])

    def _line(self, key, a, b, extensions):
        colour, width = (ACCENT, 2) if key == self.key else (INK, 1)
        size, flat = abs(b[0] - a[0]) + abs(b[1] - a[1]), a[1] == b[1]
        for line in extensions:
            self.create_line(*line, fill=colour if key == self.key else "#9aa7b3")
        style = dict(fill=colour, width=width, arrow="last", arrowshape=(7, 8, 3))
        middle = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if size >= 30:
            self.create_line(*middle, *a, **style)
            self.create_line(*middle, *b, **style)
            at = middle
        else:
            step = (14, 0) if flat else (0, 14)
            self.create_line(a[0] - step[0], a[1] - step[1], *a, **style)
            self.create_line(b[0] + step[0], b[1] + step[1], *b, **style)
            at = (b[0] + 24, b[1]) if flat else (a[0] - 14, middle[1])
        text = self.create_text(*at, text=self.symbols.get(key, ""), fill=colour, font=("TkDefaultFont", 11, "bold"))
        x0, y0, x1, y1 = self.bbox(text)
        back = self.create_rectangle(x0 - 2, y0, x1 + 2, y1, fill="white", outline="")
        self.tag_raise(text)
        for item in (text, back):
            self.tag_bind(item, "<Button-1>", lambda _: self.pick(key))
            self.tag_bind(item, "<Enter>", lambda _: self.configure(cursor="hand2"))
            self.tag_bind(item, "<Leave>", lambda _: self.configure(cursor=""))
