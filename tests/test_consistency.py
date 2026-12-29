"""Host tests: versions, tool counts and documentation must agree (CI plan stage C2, docs/CI_PLAN.md).

No FreeCAD needed. The numbers in the READMEs are checked against the real tool registry, so a new tool or
a version bump cannot leave stale text behind.
"""

import json
import os
import re
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
ALL_OPT_INS = "all,procurement"  # the sets the READMEs total up; "coordination" (A2) is documented separately
REGISTRY_TOOLSETS = ALL_OPT_INS + ",coordination"


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _tool_names_with_all_toolsets() -> list[str]:
    code = ("import asyncio, json; from freecad_mcp import server; "
            "print(json.dumps([t.name for t in asyncio.run(server.mcp.list_tools())]))")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180,
                          env={**os.environ, "FREECAD_MCP_TOOLSETS": REGISTRY_TOOLSETS, "PYTHONPATH": str(SRC)})
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout.strip().splitlines()[-1])


class VersionConsistencyTests(unittest.TestCase):
    def test_package_version_matches_readmes_changelog_and_release_notes(self):
        version = re.search(r'^version\s*=\s*"([^"]+)"', _read("pyproject.toml"), re.MULTILINE).group(1)
        self.assertRegex(_read("README.md"), rf"\*\*Status:\*\* Version {re.escape(version)} \(Bridge API ")
        self.assertRegex(_read("README.de.md"), rf"\*\*Stand:\*\* Version {re.escape(version)} \(Bridge-API ")
        self.assertRegex(_read("CHANGELOG.md"), rf"Release {re.escape(version)}\b")
        self.assertTrue((ROOT / "docs" / f"RELEASE_{version}.md").is_file(), f"docs/RELEASE_{version}.md missing")

    def test_bridge_api_version_is_identical_in_host_addon_and_readmes(self):
        from freecad_mcp.connection import EXPECTED_BRIDGE_API_VERSION
        from freecad_mcp.app import EXPECTED_BRIDGE_API_VERSION as APP_BRIDGE_API_VERSION
        self.assertEqual(APP_BRIDGE_API_VERSION, EXPECTED_BRIDGE_API_VERSION)
        contracts = _read("freecad_addon/freecad_ai_bridge/contracts.py")
        addon = re.search(r'^BRIDGE_API_VERSION\s*=\s*"([^"]+)"', contracts, re.MULTILINE).group(1)
        self.assertEqual(EXPECTED_BRIDGE_API_VERSION, addon)
        self.assertIn("hardened", addon)
        self.assertIn("HARDENED_SETUP.md", _read("README.md"))
        self.assertIn("HARDENED_SETUP.md", _read("README.de.md"))


class DependencyPolicyTests(unittest.TestCase):
    def test_security_floor_and_lock_for_httpx2(self):
        project = tomllib.loads(_read("pyproject.toml"))["project"]
        pinned = _read(".python-version").strip()
        major, minor = map(int, pinned.split("."))
        self.assertEqual(project["requires-python"], f">={major}.{minor},<{major}.{minor + 1}")
        self.assertIn("httpx2>=2.18.2,<3", project["dependencies"])
        lock = _read("requirements.lock")
        for package in ("httpx2", "httpcore2"):
            pins = re.findall(rf"(?m)^{package}==([0-9.]+)", lock)
            self.assertEqual(pins, ["2.18.2"])
        self.assertNotIn("python_full_version < '3.11'", lock)


    def test_ci_uses_single_python_pin_and_no_hosted_macos(self):
        for workflow in ("test.yml", "security-dependencies.yml", "freecad-smoke.yml"):
            with self.subTest(workflow=workflow):
                text = _read(f".github/workflows/{workflow}")
                self.assertIn("python-version-file: .python-version", text)
                self.assertNotRegex(text, r"(?m)^\s*python-version:")
                self.assertNotIn("macos-latest", text)
                self.assertNotIn("feature/security-hardening]", text)
        self.assertEqual(tuple(sys.version_info[:2]), tuple(map(int, _read(".python-version").strip().split("."))))

class PackagingTests(unittest.TestCase):
    def test_source_package_excludes_local_agent_files(self):
        section = _read("pyproject.toml").split("[tool.hatch.build.targets.sdist]", 1)[1].split("\n[", 1)[0]
        self.assertRegex(section, r'(?m)^exclude\s*=\s*\[[^\]]*"/\.claude"')


class ToolCountDocumentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from freecad_mcp import schema
        cls.schema = schema
        cls.names = _tool_names_with_all_toolsets()

    def count(self, toolsets: str) -> int:
        enabled = self.schema.enabled_toolsets(toolsets)
        return sum(1 for name in self.names if self.schema.toolset_of(name) in enabled)

    def test_registry_has_no_duplicates_and_every_tool_has_a_known_toolset(self):
        self.assertEqual(len(self.names), len(set(self.names)))
        for name in self.names:
            self.assertIn(self.schema.toolset_of(name), self.schema.TOOLSETS, name)

    def test_hardened_registry_counts_and_documentation(self):
        self.assertEqual(self.count("all"), 218)
        self.assertEqual(self.count("all,procurement,coordination"), 225)
        self.assertNotIn("execute_python", self.names)
        for disabled in ("bim", "fem", "cam"):
            self.assertFalse(any(name.startswith(disabled + "_") for name in self.names))
            with self.assertRaises(ValueError):
                self.schema.enabled_toolsets("all," + disabled)
        self.assertIn("HARDENED_SETUP.md", _read("README.md"))
        self.assertIn("CAM", _read("SECURITY.md"))
    def test_default_toolset_excludes_every_opt_in_prefix(self):
        default_names = [n for n in self.names if self.schema.toolset_of(n) in self.schema.enabled_toolsets("all")]
        for prefix in ("bim_", "fem_", "cam_", "procurement_"):
            self.assertFalse([n for n in default_names if n.startswith(prefix)], prefix)


class SmokeSubsetTests(unittest.TestCase):
    def test_ci_smoke_tests_exist_in_the_native_suite(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import ci_freecad_smoke
        finally:
            sys.path.remove(str(ROOT / "scripts"))
        defined = set(re.findall(r"^    def (test_\w+)\(self\)", _read("tests/freecad_integration.py"), re.MULTILINE))
        wanted = [name for name in ci_freecad_smoke.DEFAULT_PATTERN.split(",") if name]
        self.assertTrue(wanted)
        self.assertEqual([name for name in wanted if name not in defined], [], "renamed native test in the C4 smoke subset")


if __name__ == "__main__":
    unittest.main()
