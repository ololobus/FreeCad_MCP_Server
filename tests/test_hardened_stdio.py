"""Exercise the actual SDK stdio transport without connecting to FreeCAD."""

import os
import secrets
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HardenedStdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_stdio_registry(self):
        import anyio
        from mcp.client.session import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1",
                   FREECAD_MCP_TOKEN=secrets.token_urlsafe(32),
                   FREECAD_MCP_HOST="127.0.0.1", FREECAD_MCP_PORT="9875",
                   FREECAD_MCP_TOOLSETS="all,procurement,coordination")
        parameters = StdioServerParameters(command=sys.executable,
                                            args=["-m", "freecad_mcp.cli", "serve"],
                                            env=env, cwd=ROOT)
        # Registry discovery does not access the bridge or any existing FreeCAD process.
        with anyio.fail_after(30):
            async with stdio_client(parameters) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    names = {tool.name for tool in (await session.list_tools()).tools}
        self.assertEqual(len(names), 225)
        self.assertIn("assembly_create_joint", names)
        self.assertNotIn("execute_python", names)
        self.assertFalse(any(name.startswith(("cam_", "fem_", "bim_")) for name in names))
