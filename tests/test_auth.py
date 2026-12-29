"""Mandatory-token policy and actual HTTP integration tests (no FreeCAD needed)."""

import os
import sys
import threading
import unittest
import xmlrpc.client
from pathlib import Path
from unittest import mock
from xmlrpc.server import SimpleXMLRPCServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "freecad_addon"))

from freecad_ai_bridge import auth, transport
from freecad_mcp import connection

TOKEN = "aB0123456789_" * 4
ENV = {auth.TOKEN_ENVIRONMENT: TOKEN}


class TokenRuleTests(unittest.TestCase):
    def test_missing_token_fails_closed(self):
        for environ in ({}, {auth.TOKEN_ENVIRONMENT: ""}):
            with self.assertRaises(ValueError):
                auth.required_token(environ)
            self.assertFalse(auth.is_authorized(None, environ))
            self.assertFalse(auth.is_authorized("anything", environ))
            with self.assertRaises(ValueError):
                auth.bearer_header(environ)
            self.assertTrue(auth.describe(environ)["token_required"])

    def test_malformed_token_is_an_error_never_a_silent_fallback(self):
        for bad in ("short", "x" * 31, " " + TOKEN, TOKEN + " ", "é" * 32, "x" * 513):
            with self.assertRaises(ValueError) as raised:
                auth.required_token({auth.TOKEN_ENVIRONMENT: bad})
            if len(bad) >= 32:
                self.assertNotIn(bad.strip(), str(raised.exception))

    def test_authorization_decisions(self):
        self.assertTrue(auth.is_authorized(f"Bearer {TOKEN}", ENV))
        self.assertTrue(auth.is_authorized(f"bearer {TOKEN}", ENV))
        for header in (None, "", TOKEN, f"Basic {TOKEN}", "Bearer ", f"Bearer {TOKEN}x", f"Bearer  {TOKEN}", 5):
            self.assertFalse(auth.is_authorized(header, ENV), repr(header))
        self.assertEqual(auth.bearer_header(ENV), f"Bearer {TOKEN}")

    def test_comparison_is_constant_time(self):
        with mock.patch.object(auth.hmac, "compare_digest", wraps=auth.hmac.compare_digest) as compare:
            auth.is_authorized(f"Bearer {TOKEN}", ENV)
        compare.assert_called_once()


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.server = SimpleXMLRPCServer(("127.0.0.1", 0), requestHandler=transport.RequestHandler,
                                            allow_none=True, logRequests=False)
        except PermissionError:
            raise unittest.SkipTest("Local socket binding is unavailable in this environment")
        cls.server.bridge_token = TOKEN
        cls.server.register_function(lambda: "pong", "ping")
        cls.server.register_function(lambda: connection.EXPECTED_BRIDGE_API_VERSION, "get_bridge_api_version")
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/RPC2"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_unauthenticated_and_wrong_token_rejected(self):
        with xmlrpc.client.ServerProxy(self.url) as raw:
            with self.assertRaises(xmlrpc.client.ProtocolError) as raised:
                raw.ping()
            self.assertEqual(raised.exception.errcode, 401)
        with mock.patch.dict(os.environ, {auth.TOKEN_ENVIRONMENT: "X" * 40}, clear=True):
            client = connection.FreeCADConnection(port=self.server.server_address[1], timeout=5)
            self.assertFalse(client.connect())
            self.assertTrue(client.auth_failed)

    def test_matching_token_and_version(self):
        with mock.patch.dict(os.environ, ENV, clear=True):
            client = connection.FreeCADConnection(port=self.server.server_address[1], timeout=5)
            self.assertTrue(client.connect())


if __name__ == "__main__":
    unittest.main()
