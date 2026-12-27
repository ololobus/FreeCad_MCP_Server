"""Opt-in native gate for a dedicated FreeCAD process; no SDK or installed addon needed.

Launch only this process with a temporary profile and project. Never stop an existing
FreeCAD process. On macOS, run from a separate OS account for stronger isolation.
"""

import argparse
import os
import secrets
import socket
import sys
import tempfile
import time
import xmlrpc.client
from pathlib import Path
from unittest.mock import patch

from freecad_process import start, stop

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from freecad_mcp import cli, connection  # noqa: E402


def run(executable):
    with tempfile.TemporaryDirectory(prefix="freecad-hardened-") as directory:
        root = Path(directory).resolve()
        project, profile = root / "project", root / "profile"
        project.mkdir()
        profile.mkdir()
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        token = secrets.token_urlsafe(32)
        env = {**os.environ, "FREECAD_MCP_ENABLE": "1", "FREECAD_MCP_TOKEN": token,
               "FREECAD_MCP_WORKSPACE": str(project), "FREECAD_MCP_HOST": "127.0.0.1",
               "FREECAD_MCP_PORT": str(port), "FREECAD_MCP_CONFIRM": "off",
               "FREECAD_USER_DATA": str(profile), "PYTHONDONTWRITEBYTECODE": "1"}
        # "off" is explicitly selected in this isolated disposable test only.
        # The real GUI approval behavior must also be tested interactively.
        addon = cli.addon_source()
        expected_hash = cli.bridge_hash(addon)["sha256"]
        command = [str(executable), "-u", str(profile / "user.cfg"), "-s", str(profile / "system.cfg"),
                   "-M", str(addon)]
        with (root / "freecad.log").open("w") as log, patch.dict(os.environ, env):
            process = start(command, env=env, stdout=log, stderr=log)
            try:
                client = connection.FreeCADConnection(port=port, timeout=5)
                deadline = time.monotonic() + 90
                while not client.connect():
                    if process.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Dedicated FreeCAD did not start the hardened bridge")
                    time.sleep(0.5)

                def call(module, function, **kwargs):
                    return client.call_function("freecad_ai_bridge." + module, function, **kwargs)

                def deny(module, function, code, **kwargs):
                    try:
                        call(module, function, **kwargs)
                    except connection.FreeCADRemoteError as error:
                        if error.code != code:
                            raise
                    else:
                        raise AssertionError(f"Expected {code}: {module}.{function}")

                caps = call("operations", "get_capabilities")
                assert caps["bridge_install"]["sha256"] == expected_hash
                assert Path(caps["bridge_install"]["package_path"]).resolve() == addon / "freecad_ai_bridge"
                assert caps["security"]["workspace"] == str(project)
                assert caps["authentication"]["token_required"]
                assert not caps["features"]["raw_python_enabled"]
                assert not client.get_document_state()["documents"], "Refusing to touch preexisting documents"

                with xmlrpc.client.ServerProxy(client.url, allow_none=True) as unauthenticated:
                    try:
                        unauthenticated.ping()
                    except xmlrpc.client.ProtocolError as error:
                        assert error.errcode == 401
                    else:
                        raise AssertionError("Unauthenticated request was accepted")
                deny("operations", "execute", "rpc_not_allowed")
                deny("cam_ops", "create_job", "rpc_not_allowed")
                deny("fem_ops", "create_analysis", "rpc_not_allowed")
                deny("bim_ops", "create_element", "rpc_not_allowed")
                foreign = root / "outside.FCStd"
                foreign.write_bytes(b"not a CAD file")
                deny("operations", "open_document", "path_outside_workspace", path=str(foreign))

                doc = call("operations", "create_document", name="HardeningSmoke")["name"]
                sketch = call("sketcher_ops", "create_sketch", doc_name=doc, name="Profile")["name"]
                call("sketcher_ops", "add_rectangle", doc_name=doc, sketch_name=sketch,
                     x1=0, y1=0, x2=20, y2=10)
                first = call("part_ops", "make_box", doc_name=doc, name="LeafA", length=20, width=10, height=2)["name"]
                second = call("part_ops", "make_box", doc_name=doc, name="LeafB", length=20, width=10, height=2)["name"]
                assembly = call("assembly_ops", "create_assembly", doc_name=doc)["name"]
                components = [
                    call("assembly_ops", "add_component", doc_name=doc, assembly_name=assembly,
                         source_document=doc, source_object=source, name=name)["reference"]["object"]
                    for source, name in ((first, "FixedLeaf"), (second, "MovingLeaf"))
                ]
                call("assembly_ops", "set_grounded", doc_name=doc, assembly_name=assembly, component_name=components[0])
                call("assembly_ops", "create_joint", doc_name=doc, assembly_name=assembly, joint_type="revolute",
                     component1=components[0], component2=components[1])
                target = project / "hinge.FCStd"
                deny("document_ops", "save_document_safe", "path_outside_workspace", doc_name=doc, path=str(root / "escape.FCStd"))
                call("document_ops", "save_document_safe", doc_name=doc, path=str(target))
                assert target.stat().st_size > 0
                deny("document_ops", "save_document_safe", "file_exists", doc_name=doc, path=str(target))
                export = project / "leaf.stl"
                call("view_ops", "export_stl", doc_name=doc, obj_names=[first], path=str(export))
                assert export.stat().st_size > 0
                deny("view_ops", "export_stl", "file_exists", doc_name=doc, obj_names=[first], path=str(export))
                call("document_ops", "close_document_safe", doc_name=doc, discard_changes=True)
                reopened = call("operations", "open_document", path=str(target))["name"]
                call("document_ops", "close_document_safe", doc_name=reopened, discard_changes=True)
                print("PASS: authenticated isolated FreeCAD sketch, revolute joint, file round trip and negative policy checks")
            finally:
                stop(process)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freecad", type=Path, required=True)
    args = parser.parse_args()
    run(args.freecad.resolve(strict=True))
