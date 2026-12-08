"""Cancellable TLS header/body reads with one monotonic operation deadline."""
from __future__ import annotations

import http.client
import io
import socket
import time
from urllib.request import HTTPSHandler

class _DeadlineReader(io.RawIOBase):
    """Poll the TLS socket directly; slow headers/body cannot renew a deadline."""

    def __init__(self, holder, sock, check, deadline):
        super().__init__()
        self.holder, self.sock, self.check, self.deadline = holder, sock, check, deadline

    def readable(self):
        return True

    def readinto(self, buffer):
        while True:
            self.check()
            self.sock.settimeout(min(0.1, max(0.001, self.deadline - time.monotonic())))
            try:
                return self.sock.recv_into(buffer)
            except socket.timeout:
                continue

    def close(self):
        if not self.closed:
            self.holder.close()
        super().close()


class _DeadlineSocket:
    def __init__(self, sock, check, deadline):
        self.sock, self.check, self.deadline = sock, check, deadline

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def makefile(self, mode='rb', buffering=-1):
        # The holder keeps the real TLS socket alive after HTTPConnection hands
        # a Connection:close response over to urllib. Reads bypass SocketIO's
        # permanent timeout flag, so idle polls remain safely cancellable.
        holder = self.sock.makefile(mode, buffering=0)
        return io.BufferedReader(_DeadlineReader(holder, self.sock, self.check, self.deadline))


class _DeadlineHTTPSHandler(HTTPSHandler):
    def __init__(self, check, deadline):
        super().__init__()
        self.check, self.deadline = check, deadline

    def https_open(self, request):
        check, deadline = self.check, self.deadline
        class Connection(http.client.HTTPSConnection):
            def connect(self):
                check()
                super().connect()
                check()
                self.sock = _DeadlineSocket(self.sock, check, deadline)
        return self.do_open(Connection, request, context=self._context)


