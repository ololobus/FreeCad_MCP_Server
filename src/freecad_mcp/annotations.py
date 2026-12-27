"""MCP tool annotations (title and behaviour hints) derived centrally from the tool name and signature.

Rules (hints only, never enforcement):
- readOnlyHint: tool is in READ_ONLY_TOOLS (explicit list) or has a read prefix (get_, list_, inspect_, ...).
- destructiveHint (only meaningful for non-read-only tools): deletes or removes data, discards unsaved changes,
  replaces files (tool has an ``overwrite`` or ``discard_changes`` parameter, or writes a file in place), reverts
  history, or runs free code. Creating and editing objects is not marked destructive.
- idempotentHint: read-only tools, set_* tools and a few explicit state setters; repeating the call with the same
  arguments has no further effect.
- openWorldHint: true for operations that access files outside the FreeCAD model.
"""

import inspect

from mcp.types import ToolAnnotations

READ_ONLY_TOOLS = frozenset({
    "assembly_check_collisions", "assembly_get_bom", "assembly_inspect",
    "capture_view", "compare_document_state", "check_interference", "draft_inspect",
    "get_activity_log", "get_console_log", "get_capabilities", "get_dependencies", "get_document_locks", "get_expressions",
    "get_job", "get_mass_properties", "get_properties", "get_status", "get_view_state",
    "inspect_document", "inspect_object", "inspect_varset", "lint_document", "list_objects", "list_objects_page",
    "list_subelements", "measure", "measure_angle", "measure_distance", "mesh_inspect",
    "part_validate", "preview_delete", "procurement_check_bom", "procurement_summarize_bom",
    "read_spreadsheet", "resolve_reference", "resolve_subelement", "screenshot", "sketch_info",
    "techdraw_inspect_page", "techdraw_list_geometry", "techdraw_list_templates",
})

DESTRUCTIVE_TOOLS = frozenset({
    "delete_object", "delete_objects", "edit_varset", "remove_properties", "sketch_delete_constraint",
    "sketch_delete_external", "sketch_delete_geometry", "close_document", "close_document_safe", "undo", "redo",
    "save_document", "save_document_safe",
    "export_step", "export_stl", "export_obj",  # file exporters
    "exchange_export", "assembly_export_bom", "techdraw_export_page",
    "cancel_job", "execute_batch", "start_batch_job",  # batches may contain delete_object steps
})

IDEMPOTENT_TOOLS = frozenset({
    "activate_document", "connect", "fit_view", "highlight_subelements", "select_subelement",
    "recompute_document", "open_document", "claim_document", "release_document",
})

ACRONYMS = {"bom": "BOM", "ifc": "IFC", "stl": "STL", "obj": "OBJ", "step": "STEP", "cam": "CAM", "fem": "FEM",
            "bim": "BIM", "2d": "2D", "gcode": "G-code", "id": "ID", "pdf": "PDF", "svg": "SVG", "3mf": "3MF",
            "iges": "IGES", "varset": "VarSet", "techdraw": "TechDraw", "partdesign": "PartDesign"}


def tool_title(name):
    words = name.split("_")
    text = " ".join(ACRONYMS.get(word, word) for word in words)
    return text[0].upper() + text[1:]


def tool_annotations(name, function=None):
    parameters = set(inspect.signature(function).parameters) if function is not None else set()
    read_only = name in READ_ONLY_TOOLS
    destructive = (not read_only) and (name in DESTRUCTIVE_TOOLS or bool({"overwrite", "discard_changes"} & parameters))
    idempotent = read_only or name.startswith("set_") or name in IDEMPOTENT_TOOLS
    return ToolAnnotations(
        title=tool_title(name),
        readOnlyHint=read_only,
        destructiveHint=destructive,
        idempotentHint=idempotent,
        openWorldHint=name in {"open_document", "save_document", "save_document_safe", "import_step", "import_stl",
                               "export_step", "export_stl", "export_obj", "exchange_import", "exchange_export",
                               "techdraw_export_page", "techdraw_create_page", "assembly_export_bom", "part_shapestring",
                               "compare_document_state"},
    )
