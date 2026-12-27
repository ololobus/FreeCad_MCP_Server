"""Mandatory shared secret for the local bridge (no unauthenticated mode)."""

import hmac
import os
import re

TOKEN_ENVIRONMENT = "FREECAD_MCP_TOKEN"
HEADER = "Authorization"
MIN_LENGTH = 32
MAX_LENGTH = 512


def required_token(environ=None):
    """Require an ASCII URL-safe secret; generate it with secrets.token_urlsafe(32)."""
    raw = (os.environ if environ is None else environ).get(TOKEN_ENVIRONMENT, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,512}", raw):
        raise ValueError("FREECAD_MCP_TOKEN is required (32..512 URL-safe ASCII characters; generate a random secret)")
    return raw


def enabled(environ=None):
    required_token(environ)
    return True


def bearer_header(environ=None):
    return f"Bearer {required_token(environ)}"


def is_authorized(header_value, environ=None):
    try:
        token = required_token(environ)
    except ValueError:
        return False  # fail closed even if configuration changes unexpectedly
    if not isinstance(header_value, str):
        return False
    scheme, _, supplied = header_value.partition(" ")
    if scheme.lower() != "bearer" or not supplied.isascii():
        return False
    return hmac.compare_digest(supplied, token)


def reject_unauthorized(handler, environ=None):
    """Reject without draining untrusted request bodies."""
    headers = handler.headers.get_all(HEADER, [])
    if len(headers) == 1 and is_authorized(headers[0], environ):
        return False
    handler.close_connection = True
    handler.send_response(401, "Unauthorized")
    handler.send_header("WWW-Authenticate", "Bearer")
    handler.send_header("Connection", "close")
    handler.send_header("Content-Length", "0")
    handler.end_headers()
    return True


def describe(environ=None):
    return {"token_required": True, "scheme": "Bearer", "transport": "plain HTTP on IPv4 loopback"}
