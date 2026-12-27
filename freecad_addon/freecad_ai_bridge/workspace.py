"""Application-level project file policy; not an operating-system sandbox."""

import os
from pathlib import Path

from freecad_ai_bridge.contracts import BridgeError

WORKSPACE_ENVIRONMENT = "FREECAD_MCP_WORKSPACE"
MAX_INPUT_BYTES = 512 * 1024 * 1024
_root = None


def configured_root(environ=None):
    value = (os.environ if environ is None else environ).get(WORKSPACE_ENVIRONMENT, "")
    try:
        path = Path(value)
        if not value or not path.is_absolute() or ".." in path.parts:
            raise ValueError
        path = path.resolve(strict=True)
        if not path.is_dir() or path == path.parent:
            raise ValueError
        return path
    except (OSError, RuntimeError, ValueError):
        raise BridgeError("workspace_required", "FREECAD_MCP_WORKSPACE must name an existing absolute project directory (not the filesystem root)") from None


def configure_workspace():
    """Freeze the canonical root at bridge startup."""
    global _root
    _root = configured_root()
    return _root


def workspace_root():
    return _root if _root is not None else configured_root()


def checked_file(value, suffixes, *, writing=False, overwrite=False, root=None, max_bytes=MAX_INPUT_BYTES):
    """Canonicalize a file, check containment and both apparent/actual suffixes.

    This cannot prevent another process with filesystem access from racing a native file operation.
    """
    root = workspace_root() if root is None else root
    if not isinstance(value, str) or not value or "\0" in value:
        raise BridgeError("invalid_path", "An absolute project file path is required")
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or path.suffix.lower() not in suffixes:
        raise BridgeError("invalid_path", "Absolute project file path with a supported extension required; traversal is not allowed")
    try:
        if path.is_symlink():
            raise BridgeError("invalid_path", "Symbolic links to files are not allowed")
        target = path.resolve(strict=not writing)
        if not target.is_relative_to(root) or target == root:
            raise BridgeError("path_outside_workspace", "File must be inside the configured project directory")
        if target.suffix.lower() not in suffixes or not target.parent.is_dir():
            raise BridgeError("invalid_path", "Resolved file must have a supported extension and an existing directory")
        if target.exists() and not target.is_file():
            raise BridgeError("invalid_path", "Only regular files are supported")
        if writing:
            if type(overwrite) is not bool:
                raise BridgeError("invalid_arguments", "overwrite must be boolean")
            if target.exists() and not overwrite:
                raise BridgeError("file_exists", "Existing destination requires explicit overwrite")
            if target.exists() and target.stat().st_nlink != 1:
                raise BridgeError("invalid_path", "Hard-linked output files are not allowed")
        elif not target.is_file() or not 0 < target.stat().st_size <= max_bytes or target.stat().st_nlink != 1:
            raise BridgeError("invalid_path", "Input must be a nonempty regular file within the size limit and not hard-linked")
    except BridgeError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise BridgeError("invalid_path", "File cannot be safely resolved") from None
    return target


# File-bearing RPC operations. Internal generated files and bundled resources are not caller-selected paths.
FORMATS = {
    "step": {".step", ".stp"}, "stl": {".stl"}, "obj": {".obj"}, "3mf": {".3mf"},
    "iges": {".iges", ".igs"}, "dxf": {".dxf"}, "svg": {".svg"}, "pdf": {".pdf"},
    "csv": {".csv"}, "json": {".json"}, "xlsx": {".xlsx"}, "fcstd": {".fcstd"},
}

PATH_OPERATIONS = {
    ("operations", "open_document"): ("fcstd", False),
    ("operations", "save_document"): ("fcstd", True),
    ("document_ops", "save_document_safe"): ("fcstd", True),
    ("lint_ops", "compare_document_state"): ("fcstd", False),
    ("view_ops", "export_step"): ("step", True),
    ("view_ops", "export_stl"): ("stl", True),
    ("view_ops", "export_obj"): ("obj", True),
    ("view_ops", "import_step"): ("step", False),
    ("view_ops", "import_stl"): ("stl", False),
    ("exchange_ops", "export_model"): (None, True),
    ("exchange_ops", "import_model"): (None, False),
    ("assembly_ops", "export_bom"): (None, True),
    ("techdraw_ops", "export_page"): (None, True),
}


def check_documents(documents):
    """Fail closed if an existing saved document is outside the configured project.

    Native operations may follow links to other open documents. Do not mix project and unrelated documents in a bridge session.
    Unsaved documents are allowed; use a dedicated FreeCAD instance, not a regular working session.
    """
    root = workspace_root()
    for document in documents:
        name = document.FileName
        if name:
            try:
                checked_file(name, FORMATS["fcstd"], writing=True, overwrite=True, root=root)
            except BridgeError:
                raise BridgeError("document_outside_workspace", "Close documents outside the workspace before using this bridge") from None


def check_arguments(module, function, arguments, document=None):
    """Validate file-bearing RPC parameters, replacing them with canonical paths."""
    key = (module.rsplit(".", 1)[-1], function)
    if key in PATH_OPERATIONS:
        fmt, writing = PATH_OPERATIONS[key]
        if fmt is None:
            options = arguments.get("options")
            fmt = options.get("format") if isinstance(options, dict) else arguments.get("format")
        if not isinstance(fmt, str) or fmt not in FORMATS:
            raise BridgeError("invalid_path", "Unsupported file format")
        value = arguments.get("path")
        own_file = getattr(document, "FileName", None)
        if function in {"save_document", "save_document_safe"} and not value:
            value = own_file
        overwrite = arguments.get("overwrite", False)
        # Legacy save_document intentionally saves its own file without an overwrite flag; approval still applies.
        if function == "save_document" and own_file and isinstance(value, str) and type(overwrite) is bool:
            if Path(value).resolve() == Path(own_file).resolve():
                overwrite = True
        target = checked_file(value, FORMATS[fmt], writing=writing, overwrite=overwrite)
        # Preserve the implicit save behavior, but validate its real FileName first.
        if arguments.get("path") is not None:
            arguments["path"] = str(target)
    elif key == ("part_ops", "make_shapestring") and arguments.get("font_file") is not None:
        arguments["font_file"] = str(checked_file(arguments["font_file"], {".ttf", ".otf", ".ttc"}, max_bytes=64 * 1024 * 1024))
    elif key == ("techdraw_ops", "create_page"):
        template = arguments.get("template")
        if not isinstance(template, str) or not template:
            raise BridgeError("invalid_path", "An SVG template is required")
        if Path(template).is_absolute():
            arguments["template"] = str(checked_file(template, {".svg"}))
        elif ".." in Path(template).parts or Path(template).suffix.lower() != ".svg":
            raise BridgeError("invalid_path", "Use a named bundled SVG template or an in-workspace absolute SVG file")
        # The named template resolver separately enforces the canonical bundled template directory.
