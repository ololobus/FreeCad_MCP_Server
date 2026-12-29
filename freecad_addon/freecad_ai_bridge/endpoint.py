"""Local-only bridge endpoint and explicit startup policy."""

import ipaddress
import os

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9875
HOST_ENVIRONMENT = "FREECAD_MCP_HOST"
PORT_ENVIRONMENT = "FREECAD_MCP_PORT"
ENABLE_ENVIRONMENT = "FREECAD_MCP_ENABLE"


def startup_enabled(environ=None):
    return (os.environ if environ is None else environ).get(ENABLE_ENVIRONMENT) == "1"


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


def resolve_endpoint(preference_host=DEFAULT_HOST, preference_port=DEFAULT_PORT, environ=None):
    """Use explicit environment configuration; never fall back from invalid values."""
    environ = os.environ if environ is None else environ
    host = environ.get(HOST_ENVIRONMENT, preference_host)
    raw = environ.get(PORT_ENVIRONMENT)
    try:
        port = int(raw) if raw is not None else preference_port
    except (ValueError, TypeError):
        raise ValueError("FREECAD_MCP_PORT must be an integer between 1 and 65535") from None
    return validate_endpoint(host, port)
