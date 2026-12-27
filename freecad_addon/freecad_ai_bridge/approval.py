"""Human confirmation for risky operations (defense against accidents, not access control).

Destructive confirmation is enabled by default. Explicit ``off`` is intended only for trusted automation.
The ``all`` mode also asks before file access, lifecycle changes and document mutations.
"""

import os
from pathlib import Path

from freecad_ai_bridge.contracts import BridgeError

MODE_ENVIRONMENT = "FREECAD_MCP_CONFIRM"
TIMEOUT_ENVIRONMENT = "FREECAD_MCP_CONFIRM_TIMEOUT_SECONDS"
MODES = ("off", "destructive", "all")
DESTRUCTIVE_OPERATIONS = [
    "delete_* / remove_* / edit_varset removal / clear spreadsheet cell / remove expression",
    "set_grounded(false) / replace container membership / undo / redo",
    "close_document / close_document_safe with discard_changes=true",
    "save or export to an existing file",
]

_decider = None  # native tests install a callable(description, timeout) -> "allow" | "deny" | "timeout"


def set_decider(decider):
    """Replace the dialog (native tests); None restores it."""
    global _decider
    _decider = decider


def mode() -> str:
    value = os.environ.get(MODE_ENVIRONMENT, "").strip().lower() or "destructive"
    return value if value in MODES else "destructive"


def timeout_seconds() -> float:
    from freecad_ai_bridge.gui_executor import default_gui_timeout

    try:
        wanted = float(os.environ.get(TIMEOUT_ENVIRONMENT, "").strip() or 20.0)
    except ValueError:
        wanted = 20.0
    if not 1 <= wanted <= 3600 or wanted != wanted:
        wanted = 20.0
    return max(1.0, min(wanted, default_gui_timeout() - 5.0))


def describe() -> dict:
    """Capability block: mode, timeout and the operations treated as destructive."""
    return {"mode": mode(), "modes": list(MODES), "timeout_seconds": timeout_seconds(),
            "destructive_operations": DESTRUCTIVE_OPERATIONS,
            "denial": "approval_denied / approval_timeout, model unchanged",
            "enable": f"{MODE_ENVIRONMENT}=destructive|all before FreeCAD starts"}


def _existing(path) -> bool:
    try:
        return bool(path) and Path(str(path)).exists()
    except (OSError, ValueError):
        return False


def destructive_reason(module: str, function: str, arguments: dict, document=None):
    """Return a human-readable reason for deletion, history changes and replacement."""
    if function.startswith(("delete", "remove")) or function in {"undo", "redo", "set_container_members"}:
        return f"Run '{function}' (may remove or replace data)"
    if (function == "edit_varset" and arguments.get("remove") or
            function == "set_grounded" and arguments.get("grounded") is False or
            function == "set_expression" and arguments.get("expression") is None or
            function == "set_spreadsheet_alias" and arguments.get("alias") is None or
            function == "set_spreadsheet_cells" and isinstance(arguments.get("cells"), dict) and None in arguments["cells"].values()):
        return f"Run '{function}' (removes existing data)"
    if function in {"close_document", "close_document_safe"} and arguments.get("discard_changes") is True:
        return f"Close '{arguments.get('doc_name') or arguments.get('name')}' and discard unsaved changes"
    if function in {"save_document", "save_document_safe"}:
        target = arguments.get("path") or (document.FileName if document is not None else None)
        if _existing(target):
            return f"Overwrite existing file {target}"
    if function.startswith("export_"):
        target = arguments.get("path")
        if _existing(target):
            return f"Overwrite existing file {target}"
    return None


def _dialog(description: str, timeout: float) -> str:
    try:
        from PySide6 import QtCore, QtWidgets
    except ImportError:
        from PySide2 import QtCore, QtWidgets
    import FreeCADGui

    box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
    box.setIcon(QtWidgets.QMessageBox.Warning)
    box.setWindowTitle("FreeCAD MCP: approval required")
    box.setTextFormat(QtCore.Qt.PlainText)
    box.setText(f"An AI assistant wants to:\n\n{description}\n\nAllow? (No after {int(timeout)} s)")
    box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
    box.setDefaultButton(QtWidgets.QMessageBox.No)
    box.setEscapeButton(QtWidgets.QMessageBox.No)
    expired = []

    def expire():
        expired.append(True)
        box.done(QtWidgets.QMessageBox.No)

    QtCore.QTimer.singleShot(int(timeout * 1000), expire)
    answer = box.exec()
    if expired:
        return "timeout"
    return "allow" if answer == QtWidgets.QMessageBox.Yes else "deny"


def require(description: str) -> None:
    """Ask for approval (GUI thread) or raise approval_denied / approval_timeout."""
    timeout = timeout_seconds()
    if _decider is not None:
        decision = _decider(description, timeout)
    else:
        decision = _dialog(description, timeout)
    if decision == "allow":
        return
    if decision == "timeout":
        raise BridgeError("approval_timeout", f"No answer within {timeout:g} s; nothing was changed: {description}")
    raise BridgeError("approval_denied", f"The user declined; nothing was changed: {description}")


def check(module: str, function: str, arguments: dict, mutates: bool, document=None) -> None:
    """Hook for the GUI executor: ask when the current mode requires it for this call."""
    current = mode()
    if current == "off":
        return
    reason = destructive_reason(module, function, arguments, document)
    if reason is None and current == "all":
        from freecad_ai_bridge import locks, workspace
        key = (module.rsplit(".", 1)[-1], function)
        file_access = key in workspace.PATH_OPERATIONS or key == ("techdraw_ops", "create_page") or (
            key == ("part_ops", "make_shapestring") and arguments.get("font_file") is not None)
        if file_access or mutates or locks.is_write(module, function) or function in {"create_document", "close_document", "close_document_safe"}:
            reason = f"Run '{function}'" + (f" on file {arguments.get('path')}" if file_access and arguments.get("path") else " (changes data or accesses files)")
    if reason is not None:
        require(reason)
