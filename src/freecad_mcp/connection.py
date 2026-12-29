"""Connection manager for the FreeCAD XML-RPC bridge.

Handles connection, reconnection, and health checks to the FreeCAD addon.
"""

import json
import ipaddress
import math
import os
import re
import threading
import uuid
import xmlrpc.client
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 30.0
TIMEOUT_ENVIRONMENT = "FREECAD_MCP_TIMEOUT_SECONDS"


def default_timeout() -> float:
    """Per-request transport timeout; FREECAD_MCP_TIMEOUT_SECONDS overrides 30 s (finite, 0.1..3600)."""
    raw = os.environ.get(TIMEOUT_ENVIRONMENT)
    if raw is None or raw.strip() == "":
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or not 0.1 <= value <= 3600:
        raise ValueError(f"{TIMEOUT_ENVIRONMENT} must be a finite number of seconds in 0.1..3600, got {raw!r}")
    return value


class FreeCADRemoteError(RuntimeError):
    """Bridge failure with machine-readable details and legacy compatibility."""

    def __init__(self, message: str, code: str = "legacy_error", details: dict = None):
        super().__init__(f"FreeCAD error: {message}")
        self.code = code
        self.details = details or {}


AGENT_HEADER = "X-FreeCAD-MCP-Agent"
TOKEN_ENVIRONMENT = "FREECAD_MCP_TOKEN"
AUTH_HINT = ("the bridge requires a token: set the same FREECAD_MCP_TOKEN (32+ URL-safe characters) in the environment of FreeCAD and of "
             "this MCP server")


def bearer_header():
    """Mandatory secret; never log or echo the value."""
    token = os.environ.get(TOKEN_ENVIRONMENT, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,512}", token):
        raise ValueError("FREECAD_MCP_TOKEN is required (32..512 URL-safe ASCII characters; generate a random secret)")
    return f"Bearer {token}"


def agent_id() -> str:
    """Identity of this MCP server process for document locks: FREECAD_MCP_AGENT_ID, else a random ID per process."""
    global _agent_id
    configured = (os.environ.get("FREECAD_MCP_AGENT_ID") or "").strip()
    if configured:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", configured):
            raise ValueError("FREECAD_MCP_AGENT_ID must be 1..64 characters of letters, digits, '.', '_' or '-'")
        return configured
    if _agent_id is None:
        _agent_id = "agent-" + uuid.uuid4().hex[:12]
    return _agent_id


_agent_id = None


class _TimeoutTransport(xmlrpc.client.Transport):
    def __init__(self, timeout):
        super().__init__()
        self.timeout = timeout

    def send_headers(self, connection, headers):
        super().send_headers(connection, headers)
        connection.putheader(AGENT_HEADER, agent_id())
        connection.putheader("Authorization", bearer_header())

    def request(self, host, handler, request_body, verbose=False):
        # The stdlib Transport.request can replay a request after disconnect.
        # CAD mutations have unknown outcome if the response is lost.
        return self.single_request(host, handler, request_body, verbose)

    def make_connection(self, host):
        if not isinstance(host, str) or not re.fullmatch(r"[0-9.]+:[0-9]+", host):
            raise ValueError("RPC transport requires a numeric IPv4 loopback endpoint with port")
        address, port = host.rsplit(":", 1)
        validate_endpoint(address, int(port))
        connection = super().make_connection(host)
        connection.timeout = self.timeout
        return connection


EXPECTED_BRIDGE_API_VERSION = "1.0.0-hardened.1"


def validate_endpoint(host, port):
    try:
        address = ipaddress.IPv4Address(host) if isinstance(host, str) else None
    except ipaddress.AddressValueError:
        address = None
    if address is None or not address.is_loopback or str(address) != host:
        raise ValueError("FreeCAD MCP requires a numeric IPv4 loopback address")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("FreeCAD MCP port must be an integer between 1 and 65535")
    return host, port


def default_endpoint() -> tuple[str, int]:
    host = os.environ.get("FREECAD_MCP_HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("FREECAD_MCP_PORT", "9875"))
    except ValueError:
        raise ValueError("FREECAD_MCP_PORT must be an integer between 1 and 65535") from None
    return validate_endpoint(host, port)


def configured_endpoint(host="127.0.0.1", port=9875):
    """The MCP tool can reconnect, but cannot select another endpoint."""
    configured = default_endpoint()
    if (host, port) != ("127.0.0.1", 9875) and validate_endpoint(host, port) != configured:
        raise ValueError("The bridge endpoint is fixed by FREECAD_MCP_HOST / FREECAD_MCP_PORT")
    return configured


class FreeCADConnection:
    """Manages the XML-RPC connection to the FreeCAD AI Bridge addon."""

    def __init__(self, host: str | None = None, port: int | None = None, timeout: float | None = None):
        default_host, default_port = default_endpoint()
        self.host, self.port = validate_endpoint(default_host if host is None else host,
                                                default_port if port is None else port)
        self.timeout = default_timeout() if timeout is None else timeout
        # xmlrpc.client.ServerProxy shares one HTTP connection and is not thread-safe, while the MCP SDK runs
        # synchronous tool handlers in worker threads. One proxy per thread keeps parallel calls apart.
        self._local = threading.local()
        self._connected = False
        self.auth_failed = False
        self.compatibility_failed = False

    @property
    def _proxy(self):
        return getattr(self._local, "proxy", None)

    @_proxy.setter
    def _proxy(self, value):
        self._local.proxy = value

    @property
    def url(self) -> str:
        host, port = validate_endpoint(self.host, self.port)
        return f"http://{host}:{port}/RPC2"

    def connect(self) -> bool:
        """Establish connection to FreeCAD."""
        bearer_header()  # fail before any socket or request is created
        self.compatibility_failed = False
        self.auth_failed = False
        try:
            self._proxy = xmlrpc.client.ServerProxy(
                self.url,
                allow_none=True,
                transport=_TimeoutTransport(self.timeout),
            )
            result = self._proxy.ping()
            self._connected = result == "pong" and self._proxy.get_bridge_api_version() == EXPECTED_BRIDGE_API_VERSION
            self.compatibility_failed = result == "pong" and not self._connected
            self.auth_failed = False
            return self._connected
        except xmlrpc.client.Fault:
            self._connected = False
            self.compatibility_failed = True
            return False
        except xmlrpc.client.ProtocolError as error:
            self._connected = False
            self.auth_failed = error.errcode == 401
            return False
        except Exception:
            self._connected = False
            return False

    @property
    def is_connected(self) -> bool:
        """Check if connection is alive."""
        if not self._connected:
            return False
        if not self._proxy:
            return self.connect()  # independent worker-thread proxy must also verify the peer
        try:
            if self._proxy.ping() == "pong" and self._proxy.get_bridge_api_version() == EXPECTED_BRIDGE_API_VERSION:
                return True
            self._connected = False
            self.compatibility_failed = True
            return False
        except Exception:
            self._connected = False
            return False

    def ensure_connected(self):
        """Ensure connection is established, attempt reconnect if needed."""
        bearer_header()  # a malformed FREECAD_MCP_TOKEN is reported by name instead of as "cannot connect"
        if not self.is_connected:
            if not self.connect():
                if self.compatibility_failed:
                    raise ConnectionError("The peer is not the expected hardened FreeCAD bridge; update both components together")
                if self.auth_failed:
                    raise ConnectionError(f"FreeCAD AI Bridge at {self.url} rejected the connection: {AUTH_HINT}.")
                raise ConnectionError(
                    f"Cannot connect to FreeCAD AI Bridge at {self.url}. "
                    "Make sure FreeCAD is running with the AI Bridge addon enabled."
                )

    def get_version(self) -> str:
        """Get FreeCAD version."""
        self.ensure_connected()
        return self._proxy.get_version()

    def call_function(self, module: str, function: str, **kwargs) -> Any:
        """Call a specific function in FreeCAD via the RPC bridge.

        This is the primary method for MCP tools - type-safe and validated.
        """
        self.ensure_connected()
        args_json = json.dumps(kwargs)
        response = self._proxy.execute_function(module, function, args_json)
        return self._parse_response(response)

    def claim_document(self, document: str, ttl_seconds: int) -> dict:
        """A2: claim a document for this agent (bridge started with FREECAD_MCP_LOCKS=1)."""
        self.ensure_connected()
        return self._parse_response(self._proxy.claim_document(document, ttl_seconds))

    def release_document(self, document: str) -> dict:
        self.ensure_connected()
        return self._parse_response(self._proxy.release_document(document))

    def get_activity_log(self, limit: int, agent: str) -> dict:
        """A4: recent changing calls with the agent ID that made them."""
        self.ensure_connected()
        return self._parse_response(self._proxy.get_activity_log(limit, agent))

    def get_document_locks(self) -> dict:
        self.ensure_connected()
        return self._parse_response(self._proxy.get_document_locks())

    def start_job(self, module: str, function: str, **kwargs) -> dict:
        """Queue a structured bridge operation and return its process-local job record."""
        self.ensure_connected()
        response = self._proxy.start_job(module, function, json.dumps(kwargs))
        return self._parse_response(response)

    def get_job(self, job_id: str) -> dict:
        """Read a job without replaying its operation."""
        self.ensure_connected()
        return self._parse_response(self._proxy.get_job(job_id))

    def cancel_job(self, job_id: str) -> dict:
        """Cancel queued work or report that running work cannot be interrupted."""
        self.ensure_connected()
        return self._parse_response(self._proxy.cancel_job(job_id))

    def get_document_state(self) -> dict:
        """Get current document state."""
        self.ensure_connected()
        response = self._proxy.get_document_state()
        return self._parse_response(response)

    def _parse_response(self, response: str) -> Any:
        """Parse JSON response from RPC server."""
        data = json.loads(response)
        if "error" in data:
            error_msg = data.get("error_details", data["error"])
            if isinstance(error_msg, dict):
                raise FreeCADRemoteError(
                    error_msg["message"], error_msg["code"], error_msg,
                )
            if "traceback" in data:
                error_msg += f"\n{data['traceback']}"
            raise FreeCADRemoteError(error_msg)
        return data.get("result")
