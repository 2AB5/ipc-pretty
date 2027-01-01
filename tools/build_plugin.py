"""Build the downloads: python tools/build_plugin.py [out folder]

Writes dist/ipc-pretty-kicad11.zip, which unpacks to one folder for KiCad's plugins directory,
dist/ipc-pretty-window.zip with the standalone window, and dist/ipc-pretty-pcm.zip for KiCad's Plugin and Content
Manager. metadata.json is that package's entry for KiCad's repository.
"""
import hashlib, json, re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / "ipc-pretty-kicad11.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "LICENSE", "ipc-pretty/LICENSE")
        for f in sorted((ROOT / "kicad_plugin").iterdir()):
            if f.is_file():
                z.write(f, f"ipc-pretty/{f.name}")
        for f in sorted((ROOT / "ipc_pretty").glob("*.py")):
            z.write(f, f"ipc-pretty/ipc_pretty/{f.name}")
    with zipfile.ZipFile(out / "ipc-pretty-window.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "LICENSE", "ipc-pretty/LICENSE")
        z.write(ROOT / "ipc-pretty.pyw", "ipc-pretty/ipc-pretty.pyw")
        for f in sorted((ROOT / "ipc_pretty").glob("*.py")):
            z.write(f, f"ipc-pretty/ipc_pretty/{f.name}")
    version = re.search(r'^version = "(.*)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
    with zipfile.ZipFile(out / "ipc-pretty-pcm.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata.json", (ROOT / "pcm" / "metadata.json").read_text(encoding="utf-8").replace("VERSION", version))
        z.write(ROOT / "pcm" / "icon.png", "resources/icon.png")
        with zipfile.ZipFile(path) as plugin:
            for name in plugin.namelist():
                z.writestr(name.replace("ipc-pretty/", "plugins/", 1), plugin.read(name))
    return path


def listing(out: Path) -> str:
    """metadata.json as KiCad's repository wants it, with the address and size of the download."""
    path = out / "ipc-pretty-pcm.zip"
    with zipfile.ZipFile(path) as z:
        data, size = json.loads(z.read("metadata.json")), sum(i.file_size for i in z.infolist())
    v = data["versions"][0]
    v["download_url"] = f"{data['resources']['Homepage']}/releases/download/V{v['version']}/{path.name}"
    v["download_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    v.update(download_size=path.stat().st_size, install_size=size)
    return json.dumps(data, indent=4)


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
    print(build(folder))
    (folder / "metadata.json").write_text(listing(folder) + "\n", encoding="utf-8")
