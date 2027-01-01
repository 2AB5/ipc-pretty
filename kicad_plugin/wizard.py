"""KiCad 11 footprint wizards for ipc_pretty.

KiCad runs the script of a family, such as qfn.py: once with --get-info to learn the parameters, then
with --generate and --params each time the footprint has to be redrawn. Both answers are one JSON
message on stdout, in the protobuf JSON form of KiCad's WizardInfo and WizardGeneratedContent
(api/proto in the KiCad source). Writing that JSON directly needs no packages, so the plugin works
without a download, and it allows dropdown lists.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Installed, ipc_pretty sits next to this file; in the repository it is one level up.
sys.path.insert(0, str(HERE if (HERE / "ipc_pretty").is_dir() else HERE.parent))
from ipc_pretty import step  # noqa: E402
from ipc_pretty.footprint import Arc  # noqa: E402
from ipc_pretty.forms import FAMILIES, NO_MODEL, build, param  # noqa: E402

NM = 1_000_000
TYPE_URL = "type.googleapis.com/kiapi.board.types."
MODEL = param("BOOL", "model", "3D model", "3DMODEL", True,
              "Keeps a simple STEP model inside the footprint. Type the height for an exact one")


def nm(mm: float) -> int:
    return round(mm * NM)


def parameters(family: str) -> list[dict]:
    return [*FAMILIES[family][1], *([] if family in NO_MODEL else [MODEL])]


def wizard_info(family: str, identifier: str) -> dict:
    title, params = FAMILIES[family][0], parameters(family)
    out = []
    for p in params:
        value = {"value": p["default"], "default": p["default"],
                 **{k: v for k, v in p["limits"].items() if k != "choices"}}
        if p["kind"] == "DISTANCE":
            value = {k: nm(v) for k, v in value.items()}
        if p["slot"] == "enum":
            value["choices"] = [{"identifier": i, "label": label} for i, label in p["limits"]["choices"]]
        out.append({"identifier": p["key"], "name": p["name"], "description": p["tip"],
                    "category": "WPC_" + p["category"], "type": "WPDT_" + p["kind"], p["slot"]: value})
    return {"meta": {"identifier": identifier, "name": title,
                     "description": f"Pads from datasheet dimensions, by {title.split()[0]}" if "IPC" in title else
                     "IPC-7351 has no rules for this part. Check it against the maker's layout.",
                     "typesGenerated": ["WCT_FOOTPRINT"]},
            "parameters": out}


def read_values(family: str, text: str | None) -> dict:
    """Parameter values by key. Protobuf JSON leaves out zero, false and empty values, so a
    parameter that is listed without a value has that value, and only a missing one has the default."""
    params = {p["key"]: p for p in parameters(family)}
    values = {key: nm(p["default"]) if p["kind"] == "DISTANCE" else p["default"] for key, p in params.items()}
    for item in json.loads(text or "{}").get("parameters", []):
        p = params.get(item.get("identifier"))
        if p and p["slot"] in item:
            empty = {"real": 0.0, "bool": False, "string": ""}.get(p["slot"], 0)
            values[p["key"]] = type(empty)(item[p["slot"]].get("value", empty))
    for key, p in params.items():
        if p["kind"] == "DISTANCE":
            values[key] /= NM
        elif p["kind"] == "ENUM":
            values[key] = p["limits"]["choices"][values[key]][0]
    return values


def kiid() -> dict:
    return {"value": str(uuid.uuid4())}


def xy(x, y) -> dict:
    return {"xNm": nm(x), "yNm": nm(y)}


def layer_name(layer: str) -> str:
    return "BL_" + layer.replace(".", "_")


def layer_names(layers) -> list[str]:
    if layers[0] == "*.Cu":
        mask = ["BL_F_Mask", "BL_B_Mask"] if "*.Mask" in layers else []
        return ["BL_F_Cu", *(f"BL_In{i}_Cu" for i in range(1, 31)), "BL_B_Cu", *mask]
    return [layer_name(n) for n in layers]


def pad_message(p) -> dict:
    ratio = p.corner_ratio
    # KiCad keeps the shape of a normal pad stack on F.Cu, also for pads with only paste or mask.
    shape = {"layer": "BL_F_Cu", "shape": "PSS_ROUNDRECT" if ratio else "PSS_RECTANGLE", "size": xy(p.w, p.h),
             "cornerRoundingRatio": ratio}
    if ratio >= 0.5 and (p.drill or p.w == p.h):
        shape.update(shape="PSS_CIRCLE" if p.w == p.h else "PSS_OVAL", cornerRoundingRatio=0)
    stack = {"type": "PST_NORMAL", "layers": layer_names(p.layers), "copperLayers": [shape]}
    if p.drill:
        stack["drill"] = {"startLayer": "BL_F_Cu", "endLayer": "BL_B_Cu", "diameter": xy(p.drill, p.drill),
                          "shape": "DS_CIRCLE"}
    return {"@type": TYPE_URL + "Pad", "id": kiid(), "number": p.number, "type": "PT_SMD" if not p.drill else "PT_PTH" if p.plated else "PT_NPTH",
            "position": xy(p.x, p.y), "padStack": stack}


def graphic_message(g) -> dict:
    shape = {"attributes": {"stroke": {"width": {"valueNm": nm(g.width)}, "style": "SLS_SOLID"},
                            "fill": {"fillType": "GFT_FILLED" if g.filled else "GFT_UNFILLED"}}}
    if isinstance(g, Arc) and g.full:
        shape["circle"] = {"center": xy(g.x, g.y), "radiusPoint": xy(*g.at(0))}
    elif isinstance(g, Arc):
        shape["arc"] = {"start": xy(*g.at(g.start)), "mid": xy(*g.at((g.start + g.end) / 2)), "end": xy(*g.at(g.end))}
    elif len(g.points) == 2:
        shape["segment"] = {"start": xy(*g.points[0]), "end": xy(*g.points[1])}
    else:
        nodes = [{"point": xy(*pt)} for pt in g.points]
        shape["polygon"] = {"polygons": [{"outline": {"nodes": nodes, "closed": True}}]}
    return {"@type": TYPE_URL + "BoardGraphicShape", "id": kiid(), "layer": layer_name(g.layer), "shape": shape}


def text_message(t) -> dict:
    return {"id": kiid(), "layer": layer_name(t.layer), "text": {"position": xy(t.x, t.y), "text": t.text, "attributes": {
        "horizontalAlignment": "HA_CENTER", "verticalAlignment": "VA_CENTER", "visible": True, "keepUpright": True,
        "size": xy(t.size, t.size), "strokeWidth": {"valueNm": nm(t.thickness)}}}}


def zstd_frame(data: bytes) -> bytes:
    """KiCad wants embedded files in zstd format. Python has that from 3.14; before, store them uncompressed."""
    try:
        from compression import zstd
        return zstd.compress(data)
    except ImportError:
        pass
    out = b"\x28\xb5\x2f\xfd\xa0" + len(data).to_bytes(4, "little")  # magic number, one segment, 4-byte size
    block = 1 << 17
    for start in range(0, len(data) or 1, block):
        part = data[start:start + block]
        out += (len(part) << 3 | (start + block >= len(data))).to_bytes(3, "little") + part
    return out


def add_model(message: dict, fp) -> None:
    """Embed the 3D model, so that it stays with the footprint wherever KiCad saves it."""
    name, axes = f"{fp.name}.step", ("xNm", "yNm", "zNm")  # also for the scale, which has no unit
    data = base64.b64encode(zstd_frame(step.dumps(fp.name, fp.solids()).encode("ascii")))
    # KiCad keeps the data as base64 text, and protobuf JSON encodes that once more.
    message["embeddedFiles"] = {"files": [{"name": name, "type": "EFT_MODEL",
                                           "data": base64.b64encode(data).decode("ascii")}]}
    message["definition"]["items"].append({
        "@type": TYPE_URL + "Footprint3DModel", "filename": f"kicad-embed://{name}", "scale": dict.fromkeys(axes, 1.0),
        "rotation": dict.fromkeys(axes, 0.0), "offset": dict.fromkeys(axes, 0.0), "visible": True, "opacity": 1.0})


def footprint_message(fp, model: bool = False) -> dict:
    reference, value, inner = fp.texts()
    notes = "".join(f" Note: {w}." for w in fp.warnings)  # the wizard window has no place for warnings
    items = [*map(graphic_message, fp.graphics), *map(pad_message, fp.pads),
             {"@type": TYPE_URL + "BoardText", **text_message(inner)}]
    attributes = {"description": fp.description + ("." + notes if notes else ""), "keywords": fp.tags,
                  "mountingStyle": {"smd": "FMS_SMD", "through_hole": "FMS_THROUGH_HOLE"}.get(fp.mount, "FMS_UNSPECIFIED")}
    if not fp.mount:  # holes and vias are no parts to buy or place
        attributes |= {"excludeFromPositionFiles": True, "excludeFromBillOfMaterials": True}
    out = {"@type": TYPE_URL + "FootprintInstance", "id": kiid(), "layer": "BL_F_Cu", "attributes": attributes,
           "definition": {"id": {"entryName": fp.name}, "attributes": attributes, "items": items},
           "referenceField": {"name": "Reference", "visible": True, "text": text_message(reference)},
           "valueField": {"name": "Value", "visible": True, "text": text_message(value)}}
    if model and fp.solids:
        add_model(out, fp)
    return out


def generate(family: str, text: str | None) -> dict:
    try:
        values = read_values(family, text)
        return {"status": "WGS_OK", "content": footprint_message(build(family, values), values.get("model", False))}
    except ValueError as e:
        return {"status": "WGS_ERROR", "errorMessage": str(e)[:1].upper() + str(e)[1:]}


def main(family: str, argv=None) -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--get-info", action="store_true")
    mode.add_argument("--generate", action="store_true")
    parser.add_argument("--params")
    parser.add_argument("--lang")
    a, _ = parser.parse_known_args(argv)
    if a.get_info:
        plugin = json.loads((HERE / "plugin.json").read_text(encoding="utf-8"))["identifier"]
        answer = wizard_info(family, f"{plugin}.{family}")
    else:
        answer = generate(family, a.params)
    print(json.dumps(answer))
    return 0

