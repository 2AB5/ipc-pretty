"""Writes the solids of a 3D model as a STEP file (AP214), the format of KiCad's own models."""
from __future__ import annotations

import math

from .model import COLOURS, Round, Solid

NONE, YES, NO = "''", ".T.", ".F."
UP, DOWN, ALONG = (0.0, 0.0, 1.0), (0.0, 0.0, -1.0), (1.0, 0.0, 0.0)


def quote(s: str) -> str:
    out = s.replace("\\", "\\\\").replace("'", "''")
    return "'" + "".join(c if " " <= c <= "~" else f"\\X4\\{ord(c):08X}\\X0\\" for c in out) + "'"


def field(v) -> str:
    if isinstance(v, (tuple, list)):
        return f"({','.join(map(field, v))})"
    if isinstance(v, float):
        text = f"{v:.6f}".rstrip("0")
        return "0." if text == "-0." else text
    return str(v)


class Writer:
    def __init__(self):
        self.lines, self.known = [], {}

    def add(self, kind: str, *fields) -> str:
        """Write one entity and return its number. Without fields, `kind` is the whole text."""
        self.lines.append(f"#{len(self.lines) + 1}={kind}{field(fields) if fields else ''};")
        return f"#{len(self.lines)}"

    def once(self, kind: str, *fields) -> str:
        """As add, but the same entity is written only one time."""
        key = kind + field(fields)
        if key not in self.known:
            self.known[key] = self.add(kind, *fields)
        return self.known[key]

    def point(self, p) -> str:
        return self.once("CARTESIAN_POINT", NONE, [float(q) for q in p])

    def way(self, v) -> str:
        size = math.hypot(*v)
        return self.once("DIRECTION", NONE, [q / size for q in v])

    def axes(self, p, normal, ref=ALONG) -> str:
        return self.once("AXIS2_PLACEMENT_3D", NONE, self.point(p), self.way(normal), self.way(ref))

    def vertex(self, p) -> str:
        return self.add("VERTEX_POINT", NONE, self.point(p))

    def edge(self, a, b, curve) -> str:
        return self.add("EDGE_CURVE", NONE, a, b, curve, YES)

    def line(self, p, q) -> str:
        vector = self.once("VECTOR", NONE, self.way([b - a for a, b in zip(p, q)]), 1.0)
        return self.add("LINE", NONE, self.point(p), vector)

    def face(self, edges, surface) -> str:
        """`edges` holds (edge, whether it is followed forwards)."""
        loop = self.add("EDGE_LOOP", NONE, [self.add("ORIENTED_EDGE", NONE, "*", "*", e, YES if ahead else NO)
                                            for e, ahead in edges])
        return self.add("ADVANCED_FACE", NONE, [self.add("FACE_OUTER_BOUND", NONE, loop, YES)], surface, YES)

    def solid(self, faces) -> str:
        return self.add("MANIFOLD_SOLID_BREP", NONE, self.add("CLOSED_SHELL", NONE, faces))

    def flat(self, s: Solid) -> str:
        vertices, edges, faces = [self.vertex(p) for p in s.points], {}, []
        for face in s.faces:
            loop = []
            for a, b in zip(face, face[1:] + face[:1]):
                ahead = (b, a) not in edges
                if ahead:
                    edges[a, b] = self.edge(vertices[a], vertices[b], self.line(s.points[a], s.points[b]))
                loop.append((edges[a, b] if ahead else edges[b, a], ahead))
            points = [s.points[i] for i in face]
            normal = [sum(p[i] * q[j] - p[j] * q[i] for p, q in zip(points, points[1:] + points[:1]))
                      for i, j in ((1, 2), (2, 0), (0, 1))]
            ref = [b - a for a, b in zip(*points[:2])]
            faces.append(self.face(loop, self.once("PLANE", NONE, self.axes(points[0], normal, ref))))
        return self.solid(faces)

    def round(self, s: Round) -> str:
        low, high = (s.x + s.r0, s.y, s.z0), (s.x + s.r1, s.y, s.z1)
        a, b = self.vertex(low), self.vertex(high)
        bottom = self.edge(a, a, self.add("CIRCLE", NONE, self.axes((s.x, s.y, s.z0), UP), float(s.r0)))
        top = self.edge(b, b, self.add("CIRCLE", NONE, self.axes((s.x, s.y, s.z1), UP), float(s.r1)))
        if s.ball:
            middle = s.x, s.y, s.middle
            seam = self.add("CIRCLE", NONE, self.axes(middle, (0.0, -1.0, 0.0)), float(s.ball))
            side = self.add("SPHERICAL_SURFACE", NONE, self.axes(middle, UP), float(s.ball))
        else:
            seam = self.line(low, high)
            side = self.add("CYLINDRICAL_SURFACE", NONE, self.axes((s.x, s.y, s.z0), UP), float(s.r0))
        seam = self.edge(a, b, seam)
        return self.solid([
            self.face([(bottom, True), (seam, True), (top, False), (seam, False)], side),
            self.face([(bottom, False)], self.add("PLANE", NONE, self.axes((s.x, s.y, s.z0), DOWN))),
            self.face([(top, True)], self.add("PLANE", NONE, self.axes((s.x, s.y, s.z1), UP)))])

    def styled(self, item: str, colour: str) -> str:
        fill = self.once("FILL_AREA_STYLE_COLOUR", NONE, self.once("COLOUR_RGB", NONE, *COLOURS[colour]))
        area = self.once("SURFACE_STYLE_FILL_AREA", self.once("FILL_AREA_STYLE", NONE, [fill]))
        usage = self.once("SURFACE_STYLE_USAGE", ".BOTH.", self.once("SURFACE_SIDE_STYLE", NONE, [area]))
        return self.add("STYLED_ITEM", NONE, [self.once("PRESENTATION_STYLE_ASSIGNMENT", [usage])], item)


def dumps(name: str, solids) -> str:
    w, title = Writer(), quote(name)
    app = w.add("APPLICATION_CONTEXT", "'automotive design'")
    w.add("APPLICATION_PROTOCOL_DEFINITION", "'international standard'", "'automotive_design'", 2000, app)
    product = w.add("PRODUCT", title, title, NONE, [w.add("PRODUCT_CONTEXT", NONE, app, "'mechanical'")])
    w.add("PRODUCT_RELATED_PRODUCT_CATEGORY", "'part'", NONE, [product])
    definition = w.add("PRODUCT_DEFINITION", title, NONE, w.add("PRODUCT_DEFINITION_FORMATION", NONE, NONE, product),
                       w.add("PRODUCT_DEFINITION_CONTEXT", "'part definition'", app, "'design'"))
    length = w.add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    angle = w.add("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    solid = w.add("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    close = w.add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-05),{length},'distance_accuracy_value','')")
    space = w.add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({close}))"
                  f"GLOBAL_UNIT_ASSIGNED_CONTEXT(({length},{angle},{solid}))REPRESENTATION_CONTEXT('',''))")
    items = [w.round(s) if isinstance(s, Round) else w.flat(s) for s in solids]
    shape = w.add("ADVANCED_BREP_SHAPE_REPRESENTATION", title, [w.axes((0.0, 0.0, 0.0), UP), *items], space)
    w.add("SHAPE_DEFINITION_REPRESENTATION", w.add("PRODUCT_DEFINITION_SHAPE", NONE, NONE, definition), shape)
    w.add("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION", NONE,
          [w.styled(item, s.colour) for item, s in zip(items, solids)], space)
    return ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('KiCad 3D model'),'2;1');\n"
            f"FILE_NAME({title},'',(''),(''),'ipc-pretty','','');\n"
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n"
            + "\n".join(w.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n")
