"""The KiCad 11 wizard, run the way KiCad runs it."""
import base64, hashlib, json, subprocess, sys, zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "kicad_plugin"), str(ROOT / "tools")]
import build_plugin, wizard  # noqa: E402

PLUGIN = json.loads((ROOT / "kicad_plugin/plugin.json").read_text())
FAMILIES = list(wizard.FAMILIES)


def run(folder, family, *args):
    action = next(a for a in PLUGIN["actions"] if a["identifier"] == family)
    p = subprocess.run([sys.executable, str(folder / action["entrypoint"]), *args], capture_output=True, check=True)
    return json.loads(p.stdout.decode("ascii"))


def generate(family, **changes):
    """Values as KiCad sends them: zero, false and empty ones are left out."""
    sent = []
    for p in wizard.parameters(family):
        default = wizard.nm(p["default"]) if p["kind"] == "DISTANCE" else p["default"]
        value = changes.get(p["key"], default)
        sent.append({"identifier": p["key"], p["slot"]: {"value": value} if value else {}})
    return wizard.generate(family, json.dumps({"parameters": sent}))


def test_every_action_has_a_family():
    button, *wizards = PLUGIN["actions"]
    assert button["scopes"] == ["footprint"] and button["show-button"]
    assert all((ROOT / "kicad_plugin" / icon).is_file() for icon in button["icons-light"] + button["icons-dark"])
    assert [a["identifier"] for a in wizards] == FAMILIES
    assert all(a["scopes"] == ["footprint_wizard"] for a in wizards)
    # KiCad 11.0.0-rc1 puts "args" before the script, so Python takes them as its own options.
    assert not any("args" in a for a in PLUGIN["actions"])


@pytest.mark.parametrize("family", FAMILIES)
def test_installed_plugin_answers(family, tmp_path):
    zipfile.ZipFile(build_plugin.build(tmp_path)).extractall(tmp_path)
    info = run(tmp_path / "ipc-pretty", family, "--get-info", "--lang", "en")
    assert info["meta"]["identifier"] == f"{PLUGIN['identifier']}.{family}"
    params = json.dumps({"parameters": info["parameters"]})
    answer = run(tmp_path / "ipc-pretty", family, "--generate", "--lang", "en", "--params", params)
    assert answer["status"] == "WGS_OK"


@pytest.mark.parametrize("family", FAMILIES)
def test_pads_match_the_library(family):
    fp = wizard.build(family, wizard.read_values(family, None))
    pads = [i for i in generate(family)["content"]["definition"]["items"] if i["@type"].endswith(".Pad")]
    assert [(p["number"], p["position"], p["padStack"]["copperLayers"][0]["size"]) for p in pads] == \
        [(p.number, wizard.xy(p.x, p.y), wizard.xy(p.w, p.h)) for p in fp.pads]


def test_value_left_out_by_kicad_means_zero():
    assert generate("qfn", pins_x=0, ep_w=0, ep_h=0)["content"]["definition"]["id"]["entryName"].startswith("DFN-8_")


def test_sot23_5():
    d = generate("soic", style="SOT-23", pins=6, omit="5", pitch=950000)["content"]["definition"]
    assert [i["number"] for i in d["items"] if i["@type"].endswith(".Pad")] == ["1", "2", "3", "4", "5"]


def test_thermal_vias():
    pads = [i for i in generate("qfn", vias_x=2, vias_y=3)["content"]["definition"]["items"] if i["@type"].endswith(".Pad")]
    holes = [p for p in pads if p["type"] == "PT_PTH"]
    assert len(holes) == 6 and {p["number"] for p in holes} == {"17"}
    assert all(p["padStack"]["drill"]["diameter"] == {"xNm": 300000, "yNm": 300000} for p in holes)


@pytest.mark.parametrize("family, changes, message", [
    ("chip", {"length_min": 9_000_000}, "larger than the max"),
    ("chip", {"terminal_min": 0}, "must be larger than 0"),
    ("qfn", {"omit": "x"}, "use position numbers"),
    ("qfn", {"mask_w": 1_000_000}, "both the width and the height"),
    ("qfn", {"pitch": 0}, "positive pitch"),
    ("qfn", {"vias_x": 2}, "the X and the Y count"),
    ("soic", {"vias_x": 2, "vias_y": 2}, "need an exposed pad"),
    ("soic", {"pins": 7}, "must be even"),
])
def test_bad_input_is_explained(family, changes, message):
    answer = generate(family, **changes)
    assert answer["status"] == "WGS_ERROR" and message in answer["errorMessage"]


def unpack(frame):
    try:
        from compression import zstd
        return zstd.decompress(frame)
    except ImportError:
        assert frame[:5] == bytes.fromhex("28b52ffda0")
    out, at, last = b"", 9, 0
    while not last:
        head = int.from_bytes(frame[at:at + 3], "little")
        last, size = head & 1, head >> 3
        assert head >> 1 & 3 == 0 and size <= 1 << 17
        out, at = out + frame[at + 3:at + 3 + size], at + 3 + size
    assert at == len(frame) and len(out) == int.from_bytes(frame[5:9], "little")
    return out


@pytest.mark.parametrize("size", [0, 1, 131071, 131072, 131073, 300000])
def test_zstd_frame(size):
    data = bytes(range(251)) * (size // 251 + 1)
    assert unpack(wizard.zstd_frame(data[:size])) == data[:size]


@pytest.mark.parametrize("family", [f for f in FAMILIES if f not in wizard.NO_MODEL])
def test_3d_model_is_inside_the_footprint(family):
    content = generate(family)["content"]
    fp = wizard.build(family, wizard.read_values(family, None))
    [file], [model] = content["embeddedFiles"]["files"], content["definition"]["items"][-1:]
    assert model["@type"].endswith(".Footprint3DModel") and model["filename"] == f"kicad-embed://{file['name']}"
    assert unpack(base64.b64decode(base64.b64decode(file["data"]))).decode() == wizard.step.dumps(fp.name, fp.solids())


def test_3d_model_can_be_left_out():
    content = generate("soic", model=False)["content"]
    assert "embeddedFiles" not in content and "3DModel" not in json.dumps(content)


def test_kicad_package(tmp_path):
    build_plugin.build(tmp_path)
    path = tmp_path / "ipc-pretty-pcm.zip"
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        inside = json.loads(z.read("metadata.json"))
    assert {"resources/icon.png", "plugins/plugin.json"} <= set(names)
    assert {n.split("/")[0] for n in names} == {"metadata.json", "plugins", "resources"}
    assert len(inside["description"]) <= 150
    assert "download_url" not in inside["versions"][0]
    entry = json.loads(build_plugin.listing(tmp_path))["versions"][0]
    assert entry["version"] == inside["versions"][0]["version"] != "VERSION"
    assert entry["download_size"] == path.stat().st_size
    assert entry["download_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
