"""Run from a protected test directory as root with a real FB02 source.

python3 -I check_video.py /srv/redroid/ad12/framebus/capture.sock ./framebus-mpp
"""
import os
from pathlib import Path
import socket
import struct
import subprocess as sp
import sys
import time

PATH = "video.sock"
CONFIG, KEY = 1 << 62, 1 << 61


def connect(width):
    client = socket.socket(socket.AF_UNIX)
    client.settimeout(4)
    client.connect(PATH)
    client.sendall(f"FBV1 {width} 20 4000000\n".encode())
    return client


def read(client, n):
    buf = bytearray()
    while len(buf) < n:
        data = client.recv(n - len(buf))
        if not data:
            raise EOFError
        buf.extend(data)
    return buf


def inspect(client, w, h, count):
    assert struct.unpack("!III", read(client, 12)) == (0x80000000, w, h)
    stream = bytearray()
    last = 0
    keys = []
    for i in range(count):
        if i == 2:
            client.sendall(b"KKK")
        flags, size = struct.unpack("!QI", read(client, 12))
        if flags == CONFIG:
            stream.extend(read(client, size))
            flags, size = struct.unpack("!QI", read(client, 12))
            assert flags & KEY
            keys.append(i)
        else:
            assert flags < KEY
        pts = flags & (KEY - 1)
        assert pts > last
        last = pts
        stream.extend(read(client, size))
    assert keys[0] == 0 and (count < 10 or 2 <= keys[1] <= 10), keys
    print(w, h, "frames", count, "keys", keys, flush=True)
    return stream, w * h * 3 * count


def rejected():
    try:
        with connect(640) as client:
            assert not client.recv(1)
    except ConnectionResetError:
        pass


def test():
    os.setgroups([])
    os.setgid(100)
    os.setuid(100)
    with connect(1280) as first:
        full = inspect(first, 1280, 720, 15)
        with connect(960) as second:
            small = inspect(second, 960, 540, 4)
            rejected()
    time.sleep(0.4)
    with connect(640) as third:
        tiny = inspect(third, 640, 360, 5)
    for data, expected in [full, small, tiny]:
        rgb = sp.check_output(["ffmpeg", "-v", "error", "-xerror", "-i", "-",
                               "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], input=data)
        assert len(rgb) == expected
    print("All three real streams decoded", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "client":
        test()
    else:
        assert not os.path.lexists(PATH)
        server = sp.Popen([sys.executable, "-I", str(Path(__file__).with_name("video.py")),
                           "--capture", sys.argv[1], "--encoder", sys.argv[2],
                           "--output", PATH, "--uid", "100"])
        try:
            for _ in range(50):
                if os.path.exists(PATH):
                    break
                time.sleep(0.05)
            rejected()  # UID 0 cannot view.
            sp.run([sys.executable, "-I", __file__, "client"], check=True, timeout=20)
            time.sleep(0.6)
            assert server.poll() is None
            for task in Path(f"/proc/{server.pid}/task").iterdir():
                assert not (task / "children").read_text().strip()
        finally:
            server.terminate()
            server.wait(timeout=6)
        assert not os.path.exists(PATH)
