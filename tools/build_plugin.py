"""Build the downloads: python tools/build_plugin.py [out folder]

Writes dist/ipc-pretty-kicad11.zip, which unpacks to one folder for KiCad's plugins directory, and
dist/ipc-pretty-window.zip with the standalone window.
"""
import sys, zipfile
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
    return path


if __name__ == "__main__":
    print(build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"))
