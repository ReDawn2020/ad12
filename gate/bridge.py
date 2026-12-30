"""One R16b instance per service. Only Gate's UID may reach the two fixed endpoints."""
import os
import selectors
import socket
import stat
import struct
import sys
import threading
from pathlib import Path

LIMIT = threading.BoundedSemaphore(16)


def peer_uid(sock):
    return struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def relay(client, upstream):
    # Only the capture service sends descriptors. Never accept descriptors from Gate.
    with selectors.DefaultSelector() as selector:
        selector.register(client, selectors.EVENT_READ)
        selector.register(upstream, selectors.EVENT_READ)
        while True:
            ready = selector.select(40)
            if not ready:
                return
            for key, _ in ready:
                if key.fileobj is client:
                    msg = client.recv(4096)
                    if not msg:
                        return
                    upstream.sendall(msg)
                else:
                    msg, fds, flags, _ = socket.recv_fds(upstream, 4096, 1, socket.MSG_CMSG_CLOEXEC)
                    try:
                        if not msg or flags & socket.MSG_CTRUNC or len(fds) > 1:
                            return
                        if fds:
                            # The marker may follow an FB02 header in this read. Attach
                            # rights to the last byte only, so ReadFull cannot lose them.
                            if msg[-1] not in (1, 2):
                                return
                            client.sendall(msg[:-1])
                            socket.send_fds(client, [msg[-1:]], fds)
                        else:
                            client.sendall(msg)
                    finally:
                        for fd in fds:
                            os.close(fd)


def handle(client, target):
    try:
        with client, socket.socket(socket.AF_UNIX) as upstream:
            client.settimeout(3)
            upstream.settimeout(3)
            upstream.connect(str(target))
            if peer_uid(upstream) == 0:
                relay(client, upstream)
    except OSError:
        pass
    finally:
        LIMIT.release()


def main(source, destination, uid):
    if uid <= 0 or source.resolve() == destination.resolve():
        raise ValueError('Use a separate directory and the non-root Gate UID')
    if destination.is_symlink() or destination.stat().st_uid or destination.stat().st_mode & 0o022:
        raise ValueError('The destination must be owned by root and not writable by others')
    os.umask(0o077)
    with selectors.DefaultSelector() as listeners:
        for name in ('capture.sock', 'input.sock'):
            path = destination / name
            if path.exists() and stat.S_ISSOCK(path.lstat().st_mode):
                path.unlink()
            listener = socket.socket(socket.AF_UNIX)
            listener.bind(str(path))
            os.chown(path, uid, -1)
            os.chmod(path, 0o600)
            listener.listen(16)
            listeners.register(listener, selectors.EVENT_READ, source / name)
        while True:
            for key, _ in listeners.select():
                client, _ = key.fileobj.accept()
                if peer_uid(client) != uid or not LIMIT.acquire(blocking=False):
                    client.close()
                    continue
                threading.Thread(target=handle, args=(client, key.data), daemon=True).start()


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
