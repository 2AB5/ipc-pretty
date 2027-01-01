"""The toolbar button in the Footprint Editor: opens KiCad's list of footprint wizards.

KiCad has no packages-free client for its API, so this sends the one request it needs by hand:
an nng request (SP protocol over a local socket or Windows pipe) holding a protobuf message.
"""
import os
import shutil
import socket
import struct
import subprocess
import sys

ACTION = "pcbnew.ModuleEditor.createFootprint"
HINT = "The PCB Editor is open, so please use File > Create Footprint in the Footprint Editor."


def field(number: int, data) -> bytes:
    data = data.encode() if isinstance(data, str) else data
    size, n = b"", len(data)
    while n > 127:
        size, n = size + bytes([n & 127 | 128]), n >> 7
    return bytes([number << 3 | 2]) + size + bytes([n]) + data


def request(token: str, name: str, message: bytes) -> bytes:
    return (field(1, field(1, token) + field(2, "ipc-pretty"))
            + field(2, field(1, "type.googleapis.com/kiapi.common.commands." + name) + field(2, message)))


def connect(address: str):
    path = address[6:] if address.startswith("ipc://") else address
    if sys.platform == "win32":
        return open("\\\\.\\pipe\\" + path, "r+b", buffering=0)
    s = socket.socket(socket.AF_UNIX)
    s.connect(path)
    return s.makefile("rwb", buffering=0)


def read(f, size: int) -> bytes:
    data = b""
    while len(data) < size:
        part = f.read(size - len(data))
        if not part:
            raise ConnectionError("KiCad closed the connection")
        data += part
    return data


def send(f, message: bytes) -> bytes:
    body = struct.pack(">I", 0x80000001) + message
    f.write(b"\1" + struct.pack(">Q", len(body)) + body)
    return read(f, struct.unpack(">xQ", read(f, 9))[0])[4:]


def tell(text: str) -> None:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "ipc-pretty", 0x10040)
    elif sys.platform == "darwin":
        subprocess.run(["osascript", "-e", f'display alert "ipc-pretty" message "{text}"'])
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", "ipc-pretty", text])
    else:
        print(text, file=sys.stderr)


def main() -> None:
    token = os.environ.get("KICAD_API_TOKEN", "")
    with connect(os.environ["KICAD_API_SOCKET"]) as f:
        f.write(b"\0SP\0" + struct.pack(">HH", 0x30, 0))
        read(f, 8)
        # With the PCB Editor open, KiCad hands the request to that window and nothing happens.
        if b"GetOpenDocumentsResponse" in send(f, request(token, "GetOpenDocuments", b"\x08\x03")):
            tell(HINT)
        else:
            send(f, request(token, "RunAction", field(1, ACTION)))


if __name__ == "__main__":
    main()
