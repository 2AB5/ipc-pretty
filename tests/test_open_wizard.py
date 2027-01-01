"""The toolbar button, against a stand-in for KiCad's API server."""
import os, socket, struct, sys, threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kicad_plugin"))
import open_wizard  # noqa: E402


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="needs Unix sockets")
@pytest.mark.parametrize("pcb_open", [False, True])
def test_button(tmp_path, monkeypatch, pcb_open):
    path, seen, told = str(tmp_path / "s"), [], []
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen()

    def kicad():
        f = server.accept()[0].makefile("rwb", buffering=0)
        assert open_wizard.read(f, 8) == b"\0SP\0\0\x30\0\0"
        f.write(b"\0SP\0\0\x31\0\0")
        while head := f.read(9):
            seen.append(open_wizard.read(f, struct.unpack(">xQ", head)[0]))
            answer = seen[-1][:4] + (b"GetOpenDocumentsResponse" if pcb_open else b"")
            f.write(b"\1" + struct.pack(">Q", len(answer)) + answer)

    thread = threading.Thread(target=kicad, daemon=True)
    thread.start()
    monkeypatch.setitem(os.environ, "KICAD_API_SOCKET", "ipc://" + path)
    monkeypatch.setitem(os.environ, "KICAD_API_TOKEN", "token")
    monkeypatch.setattr(open_wizard, "tell", told.append)
    open_wizard.main()
    thread.join(5)
    assert b"token" in seen[0] and b"GetOpenDocuments" in seen[0]
    if pcb_open:
        assert len(seen) == 1 and told == [open_wizard.HINT]
    else:
        assert b"RunAction" in seen[1] and seen[1].endswith(open_wizard.ACTION.encode()) and not told
