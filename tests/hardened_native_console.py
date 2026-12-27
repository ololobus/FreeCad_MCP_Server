"""Opt-in native CAD policy gate without GUI or sockets.

The subprocess executes only this trusted test code, never model-provided Python.
Run with the installed FreeCAD console executable (freecadcmd).
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

from isolated_freecad import prepare

ROOT = Path(__file__).resolve().parents[1]
PASS = "PASS: native dispatcher, sketch, revolute joint, export and file policy"


def native_checks():
    import json
    import sys

    import FreeCAD

    sys.path.insert(0, str(ROOT / "freecad_addon"))
    from freecad_ai_bridge.contracts import BridgeError
    from freecad_ai_bridge.gui_executor import GuiExecutor
    from freecad_ai_bridge.workspace import configure_workspace

    assert not FreeCAD.GuiUp, "Console gate must not access the GUI"
    assert not FreeCAD.listDocuments(), "Refusing to touch preexisting documents"
    print("FreeCAD:", ".".join(FreeCAD.Version()[:3]), flush=True)
    project = configure_workspace()
    executor = GuiExecutor()

    def call(module, function, **kwargs):
        return executor._execute_function("freecad_ai_bridge." + module, function, json.dumps(kwargs))

    def deny(module, function, code, **kwargs):
        try:
            call(module, function, **kwargs)
        except BridgeError as error:
            assert error.code == code, (error.code, code)
        else:
            raise AssertionError(f"Expected {code}: {module}.{function}")

    deny("operations", "execute", "rpc_not_allowed")
    for module, function in (("cam_ops", "create_job"), ("fem_ops", "create_analysis"),
                             ("bim_ops", "create_element")):
        deny(module, function, "rpc_not_allowed")

    foreign = project.parent / "outside.FCStd"
    foreign.write_bytes(b"not a CAD file")
    deny("operations", "open_document", "path_outside_workspace", path=str(foreign))

    doc = call("operations", "create_document", name="HardeningConsole")["name"]
    sketch = call("sketcher_ops", "create_sketch", doc_name=doc, name="Profile")["name"]
    call("sketcher_ops", "add_rectangle", doc_name=doc, sketch_name=sketch, x1=0, y1=0, x2=20, y2=10)
    assert FreeCAD.getDocument(doc).getObject(sketch).GeometryCount == 4
    first = call("part_ops", "make_box", doc_name=doc, name="LeafA", length=20, width=10, height=2)["name"]
    second = call("part_ops", "make_box", doc_name=doc, name="LeafB", length=20, width=10, height=2)["name"]
    assert abs(FreeCAD.getDocument(doc).getObject(first).Shape.Volume - 400) < 1e-6
    assembly = call("assembly_ops", "create_assembly", doc_name=doc)["name"]
    components = [
        call("assembly_ops", "add_component", doc_name=doc, assembly_name=assembly,
             source_document=doc, source_object=source, name=name)["reference"]["object"]
        for source, name in ((first, "FixedLeaf"), (second, "MovingLeaf"))
    ]
    call("assembly_ops", "set_grounded", doc_name=doc, assembly_name=assembly, component_name=components[0])
    joint = call("assembly_ops", "create_joint", doc_name=doc, assembly_name=assembly, joint_type="revolute",
                 component1=components[0], component2=components[1])
    assert joint["joint_type"] == "Revolute" and joint["relative_dof"] == 1
    assert joint["solver_code"] == 0
    print("Revolute joint:", joint, flush=True)

    deny("document_ops", "save_document_safe", "path_outside_workspace", doc_name=doc, path=str(foreign))
    export = project / "leaf.stl"
    call("view_ops", "export_stl", doc_name=doc, obj_names=[first], path=str(export))
    assert export.stat().st_size > 0
    deny("view_ops", "export_stl", "file_exists", doc_name=doc, obj_names=[first], path=str(export))

    # save_document_safe/close_document_safe use GUI document APIs. The trusted
    # native test performs those two actions itself; the GUI gate covers their RPCs.
    target = project / "hinge.FCStd"
    FreeCAD.getDocument(doc).saveAs(str(target))
    assert target.stat().st_size > 0
    deny("document_ops", "save_document_safe", "file_exists", doc_name=doc, path=str(target))
    FreeCAD.closeDocument(doc)
    reopened = call("operations", "open_document", path=str(target))["name"]
    assert FreeCAD.getDocument(reopened).getObject(first).Shape.isValid()
    assert FreeCAD.getDocument(reopened).getObject(joint["name"]) is not None
    FreeCAD.closeDocument(reopened)
    print(PASS, flush=True)


def run(executable):
    with tempfile.TemporaryDirectory(prefix="freecad-native-console-") as directory:
        command, env, _project = prepare(executable, Path(directory))
        # FreeCAD's console can exit with status zero after a Python exception,
        # so require our explicit success sentinel as well as a successful exit.
        script = Path(__file__).resolve()
        source = ("import sys; sys.path.insert(0, " + repr(str(script.parent)) +
                  "); from hardened_native_console import native_checks; native_checks()\n")
        result = subprocess.run(command + ["-c"], input=source, env=env, cwd=directory, capture_output=True,
                                text=True, timeout=120)
        output = result.stdout + "\n" + result.stderr
        print(output)
        if result.returncode or PASS not in output.splitlines():
            raise RuntimeError("Native console gate failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freecadcmd", type=Path, required=True)
    run(parser.parse_args().freecadcmd.resolve(strict=True))
