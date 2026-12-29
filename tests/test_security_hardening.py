"""Security boundary regression tests requiring neither FreeCAD nor an open socket."""

import ast
import io
import os
import shutil
import sys
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "freecad_addon"))

from freecad_ai_bridge import approval, auth, endpoint, security, transport, workspace
from freecad_ai_bridge.contracts import BRIDGE_API_VERSION, BridgeError
from freecad_mcp import cli, connection

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "aB0123456789_" * 4
ENV = {"FREECAD_MCP_TOKEN": TOKEN}


class TransportPolicyTests(unittest.TestCase):
    def test_explicit_startup_and_mandatory_token(self):
        for value in ("", "0", "true", "yes", " 1"):
            self.assertFalse(endpoint.startup_enabled({"FREECAD_MCP_ENABLE": value}))
        self.assertTrue(endpoint.startup_enabled({"FREECAD_MCP_ENABLE": "1"}))
        for value in ("", "short", "x" * 31, "x" * 513, TOKEN + " ", "é" * 40):
            with self.subTest(value=value), self.assertRaises(ValueError):
                auth.required_token({"FREECAD_MCP_TOKEN": value})
        self.assertFalse(auth.is_authorized(None, {}))
        self.assertTrue(auth.is_authorized("Bearer " + TOKEN, ENV))
        self.assertFalse(auth.is_authorized("Bearer " + TOKEN + "x", ENV))

    def test_endpoint_rejects_noncanonical_addresses_and_tool_override(self):
        for value in ("localhost", "0.0.0.0", "192.168.1.1", "::1", "127.1", "127.0.0.1@example.org"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    endpoint.validate_endpoint(value, 9875)
                with self.assertRaises(ValueError):
                    connection.FreeCADConnection(host=value)
        with patch.dict(os.environ, {"FREECAD_MCP_PORT": "9987"}, clear=True):
            self.assertEqual(connection.configured_endpoint(), ("127.0.0.1", 9987))
            with self.assertRaises(ValueError):
                connection.configured_endpoint("127.0.0.1", 9988)

    def test_client_no_request_without_token_or_matching_version(self):
        with patch.dict(os.environ, {}, clear=True), patch("xmlrpc.client.ServerProxy") as proxy:
            with self.assertRaises(ValueError):
                connection.FreeCADConnection().connect()
            proxy.assert_not_called()
        with patch.dict(os.environ, ENV, clear=True), patch("xmlrpc.client.ServerProxy") as proxy:
            proxy.return_value.ping.return_value = "pong"
            proxy.return_value.get_bridge_api_version.return_value = "1.0.0"
            client = connection.FreeCADConnection()
            self.assertFalse(client.connect())
            self.assertTrue(client.compatibility_failed)
            with self.assertRaises(ConnectionError):
                client.call_function("freecad_ai_bridge.operations", "create_document")
            proxy.return_value.execute_function.assert_not_called()
            proxy.return_value.get_bridge_api_version.return_value = BRIDGE_API_VERSION
            self.assertTrue(client.connect())

    def handler(self, body, headers):
        # Execute production HTTP post handler against an in-memory stream.
        h = object.__new__(transport.RequestHandler)
        h.path = "/RPC2"
        h.headers = Message()
        for name, value in headers:
            h.headers[name] = value
        h.rfile = Mock(wraps=io.BytesIO(body))
        h.wfile = io.BytesIO()
        h.server = Mock(bridge_token=TOKEN)
        h.server._marshaled_dispatch.return_value = b"response"
        h._read_timer = Mock()
        h.send_response = Mock()
        h.send_header = Mock()
        h.end_headers = Mock()
        h.do_POST()
        return h

    def test_transport_never_retries_and_rejects_external_endpoint(self):
        client = connection._TimeoutTransport(2)
        with patch.object(client, "single_request", side_effect=ConnectionResetError) as request:
            with self.assertRaises(ConnectionResetError):
                client.request("127.0.0.1:9875", "/RPC2", b"body")
            request.assert_called_once()
        with self.assertRaises(ValueError):
            client.make_connection("example.org:9875")

    def test_http_rejects_before_body_or_dispatch(self):
        authorization = ("Authorization", "Bearer " + TOKEN)
        length = ("Content-Length", "4")
        cases = [
            ([length], 401),
            ([authorization, authorization, length], 401),
            ([authorization], 400),
            ([authorization, length, length], 400),
            ([authorization, ("Content-Length", "-1")], 400),
            ([authorization, ("Content-Length", str(transport.MAX_REQUEST_BYTES + 1))], 413),
            ([authorization, length, ("Content-Encoding", "gzip")], 415),
            ([authorization, length, ("Transfer-Encoding", "chunked")], 415),
        ]
        for headers, status in cases:
            with self.subTest(status=status, headers=[name for name, _ in headers]):
                handler = self.handler(b"test", headers)
                self.assertEqual(handler.send_response.call_args.args[0], status)
                handler.rfile.read.assert_not_called()
                handler.server._marshaled_dispatch.assert_not_called()

    def test_http_xml_and_truncated_body_rejected(self):
        for body, length in ((b"<!DOCTYPE x>", 12), (b"<x\0>", 4), (b"abc", 9)):
            handler = self.handler(body, [("Authorization", "Bearer " + TOKEN),
                                          ("Content-Length", str(length))])
            self.assertEqual(handler.send_response.call_args.args[0], 400)
            handler.server._marshaled_dispatch.assert_not_called()

    def test_http_authenticated_request_dispatched(self):
        body = b"<methodCall><methodName>ping</methodName></methodCall>"
        handler = self.handler(body, [("Authorization", "Bearer " + TOKEN),
                                      ("Content-Length", str(len(body)))])
        handler.server._marshaled_dispatch.assert_called_once_with(body)
        self.assertEqual(handler.wfile.getvalue(), b"response")
        handler._read_timer.cancel.assert_called_once()


class FilePolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.other = self.base / "outside"
        self.other.mkdir()
        self.file = self.root / "part.FCStd"
        self.file.write_bytes(b"model")
        self.foreign = self.other / "secret.FCStd"
        self.foreign.write_bytes(b"secret")
        self.patch = patch.object(workspace, "_root", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_root_required(self):
        for value in ("", ".", "/", str(self.root / "missing")):
            with self.assertRaises(BridgeError):
                workspace.configured_root({"FREECAD_MCP_WORKSPACE": value})

    def test_existing_file_and_overwrite_policy(self):
        self.assertEqual(workspace.checked_file(str(self.file), {".fcstd"}), self.file)
        with self.assertRaises(BridgeError) as caught:
            workspace.checked_file(str(self.file), {".fcstd"}, writing=True)
        self.assertEqual(caught.exception.code, "file_exists")
        self.assertEqual(workspace.checked_file(str(self.file), {".fcstd"}, writing=True, overwrite=True), self.file)
        args = {"path": str(self.root / "new.FCStd")}
        workspace.check_arguments("freecad_ai_bridge.document_ops", "save_document_safe", args)

    def test_outside_relative_traversal_and_symlinks(self):
        file_link = self.root / "link.FCStd"
        file_link.symlink_to(self.foreign)
        dir_link = self.root / "other"
        dir_link.symlink_to(self.other, target_is_directory=True)
        for path in (self.foreign, "part.FCStd", self.root / ".." / "outside" / "secret.FCStd",
                     file_link, dir_link / "secret.FCStd", self.root / "test.txt"):
            for writing in (False, True):
                with self.subTest(path=path, writing=writing), self.assertRaises(BridgeError):
                    workspace.checked_file(str(path), {".fcstd"}, writing=writing, overwrite=True)

    def test_outside_open_document_blocks_operations(self):
        with self.assertRaises(BridgeError) as caught:
            workspace.check_documents([Mock(FileName=str(self.foreign))])
        self.assertEqual(caught.exception.code, "document_outside_workspace")
        workspace.check_documents([Mock(FileName=str(self.file)), Mock(FileName="")])

    def test_hardlinked_outputs_and_oversized_input(self):
        hardlink = self.root / "hard.FCStd"
        os.link(self.foreign, hardlink)
        with self.assertRaises(BridgeError):
            workspace.checked_file(str(hardlink), {".fcstd"}, writing=True, overwrite=True)
        with self.assertRaises(BridgeError):
            workspace.checked_file(str(hardlink), {".fcstd"})
        with self.assertRaises(BridgeError):
            workspace.checked_file(str(self.file), {".fcstd"}, max_bytes=1)

    def test_every_registered_path_operation_rejects_outside_destination(self):
        for (module, function), (fmt, writing) in workspace.PATH_OPERATIONS.items():
            fmt = fmt or "step"
            suffix = sorted(workspace.FORMATS[fmt])[0]
            args = {"path": str(self.other / ("target" + suffix)), "overwrite": True, "format": fmt}
            with self.subTest(module=module, function=function, writing=writing), self.assertRaises(BridgeError):
                workspace.check_arguments("freecad_ai_bridge." + module, function, args)


class CapabilityAndIntegrityTests(unittest.TestCase):
    def test_mechanical_operations_exist_and_other_operations_are_denied(self):
        for module, operations in security.OPERATIONS.items():
            source = ROOT / "freecad_addon" / Path(*module.split(".")).with_suffix(".py")
            names = {node.name for node in ast.parse(source.read_bytes()).body if isinstance(node, ast.FunctionDef)}
            self.assertTrue(operations <= names, (module, operations - names))
        for module, function in (("operations", "execute"), ("operations", "new_function"),
                                 ("cam_ops", "create_job"), ("fem_ops", "create_analysis"),
                                 ("bim_ops", "create_element"), ("operations", "_get_doc")):
            self.assertFalse(security.check_operation("freecad_ai_bridge." + module, function))
        with patch.dict(os.environ, {"FREECAD_MCP_ALLOW_RAW_PYTHON": "1"}, clear=True):
            self.assertFalse(security.raw_python_enabled())

    def test_all_enabled_host_targets_are_allowlisted(self):
        host = ROOT / "src" / "freecad_mcp"
        disabled = {"bim.py", "cam.py", "fem.py"}
        paths = [host / "app.py", host / "server.py",
                 *(p for p in (host / "tools").glob("*.py") if p.name not in disabled)]
        wrappers = {"_" + name + "_call": "freecad_ai_bridge." + name + "_ops"
                    for name in ("document", "geometry", "assembly", "techdraw", "draft", "mesh", "exchange", "lint")}
        targets = set()
        for path in paths:
            for node in ast.walk(ast.parse(path.read_bytes())):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                if isinstance(node.func, ast.Name):
                    if node.func.id == "_call" and len(node.args) >= 2 and all(isinstance(a, ast.Constant) for a in node.args[:2]):
                        targets.add((node.args[0].value, node.args[1].value))
                    elif node.func.id in wrappers and isinstance(node.args[0], ast.Constant):
                        targets.add((wrappers[node.func.id], node.args[0].value))
                elif isinstance(node.func, ast.Attribute) and node.func.attr == "call_function" and len(node.args) == 2 and all(isinstance(a, ast.Constant) for a in node.args):
                    targets.add((node.args[0].value, node.args[1].value))
        self.assertGreater(len(targets), 150)
        for module, function in targets:
            self.assertTrue(security.check_operation(module, function), (module, function))

    def test_destructive_default_decline_and_all_file_reads(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(approval.mode(), "destructive")
            with patch.object(approval, "require", side_effect=BridgeError("approval_denied", "declined")) as ask:
                with self.assertRaises(BridgeError):
                    approval.check("freecad_ai_bridge.operations", "undo", {}, False)
                ask.assert_called_once()
        with patch.dict(os.environ, {"FREECAD_MCP_CONFIRM": "all"}, clear=True), patch.object(approval, "require") as ask:
            approval.check("freecad_ai_bridge.operations", "open_document", {"path": "part.FCStd"}, False)
            ask.assert_called_once()
            ask.reset_mock()
            approval.check("freecad_ai_bridge.operations", "get_capabilities", {}, False)
            ask.assert_not_called()

    def test_startup_scripts_are_hashed_and_unexpected_payload_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "addon"
            shutil.copytree(cli.addon_source(), dest)
            before = cli.bridge_hash(dest)["sha256"]
            for name in ("Init.py", "InitGui.py"):
                path = dest / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n# modified\n")
                self.assertNotEqual(cli.bridge_hash(dest)["sha256"], before)
                path.write_bytes(original)
            (dest / "unexpected.so").write_bytes(b"x")
            with self.assertRaises(ValueError):
                cli.bridge_hash(dest)


if __name__ == "__main__":
    unittest.main()
