import array
import os
import socket
import threading
import unittest
from bridge import relay

class RelayTests(unittest.TestCase):
    def test_frame_and_fd_in_both_directions(self):
        a, b = socket.socketpair()
        c, d = socket.socketpair()
        with a, b, c, d, open(os.devnull, 'rb') as file:
            a.settimeout(2)
            d.settimeout(2)
            worker = threading.Thread(target=relay, args=(b, c), daemon=True)
            worker.start()
            d.sendmsg([b'\x01'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', [file.fileno()]))])
            marker, fds, flags, addr = socket.recv_fds(a, 1, 1)
            self.assertEqual(marker, b'\x01')
            self.assertEqual(len(fds), 1)
            os.close(fds[0])
            a.sendall(b'\x04')
            self.assertEqual(d.recv(1), b'\x04')
            a.shutdown(socket.SHUT_WR)
            worker.join(2)
            self.assertFalse(worker.is_alive())
