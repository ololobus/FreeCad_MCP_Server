"""Bounded HTTP transport for authenticated local XML-RPC requests."""

import re
import socket
import threading
from xmlrpc.server import SimpleXMLRPCRequestHandler

from freecad_ai_bridge import auth, locks

MAX_REQUEST_BYTES = 2 * 1024 * 1024
READ_TIMEOUT_SECONDS = 5
READ_DEADLINE_SECONDS = 10


class RequestHandler(SimpleXMLRPCRequestHandler):
    rpc_paths = ("/RPC2",)

    def setup(self):
        super().setup()
        self.connection.settimeout(READ_TIMEOUT_SECONDS)
        self._read_timer = threading.Timer(READ_DEADLINE_SECONDS, self._abort_read)
        self._read_timer.daemon = True
        self._read_timer.start()

    def _abort_read(self):
        """Absolute header/body read deadline, including slow trickle requests."""
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self._read_timer.cancel()
        super().finish()

    def _reject(self, status):
        self.close_connection = True
        self.send_response(status)
        self.send_header("Connection", "close")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        # Do not parse XML or drain bodies until the peer has authenticated.
        if auth.reject_unauthorized(self, {auth.TOKEN_ENVIRONMENT: self.server.bridge_token}):
            return
        if self.path not in self.rpc_paths:
            self._reject(404)
            return
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Encoding", "identity").lower() != "identity":
            self._reject(415)
            return
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
            self._reject(400)
            return
        length = int(lengths[0])
        if not 0 < length <= MAX_REQUEST_BYTES:
            self._reject(413)
            return
        try:
            data = self.rfile.read(length)
        except OSError:
            self._reject(408)
            return
        if len(data) != length:
            self._reject(400)
            return
        # The deadline protects HTTP reads, not legitimate long CAD computations.
        self._read_timer.cancel()
        # XML-RPC does not need DTDs/entities. Reject both before parsing, including UTF-16/NUL input.
        if b"\x00" in data or b"<!doctype" in data.lower() or b"<!entity" in data.lower():
            self._reject(400)
            return
        locks.set_current_agent(self.headers.get(locks.AGENT_HEADER))
        try:
            response = self.server._marshaled_dispatch(data)
        finally:
            locks.clear_current_agent()
        self.send_response(200)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)
