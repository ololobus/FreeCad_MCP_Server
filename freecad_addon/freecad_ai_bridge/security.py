"""Explicit, fail-closed RPC operation allowlist for mechanical CAD only."""

import importlib
import inspect

from freecad_ai_bridge.contracts import BridgeError

# Reviewed, static host-tool targets. Adding an operation requires an explicit policy change.
OPERATIONS = {
    "freecad_ai_bridge.assembly_ops": frozenset("""
        add_component bom_to_spreadsheet check_bom check_collisions create_assembly create_bom
        create_exploded_view create_joint export_bom get_bom inspect_assembly set_component_pose set_grounded
        set_joint summarize_bom update_exploded_view
    """.split()),
    "freecad_ai_bridge.document_ops": frozenset("""
        activate_document add_properties close_document_safe copy_object create_container create_link
        create_spreadsheet create_varset delete_objects edit_varset get_dependencies get_expressions
        get_properties inspect_document inspect_varset preview_delete read_spreadsheet recompute_document
        remove_properties rename_object run_parameter_study save_document_safe set_body_tip set_container_members
        set_expression set_properties set_properties_bulk set_spreadsheet_alias set_spreadsheet_cells
    """.split()),
    "freecad_ai_bridge.draft_ops": frozenset("""
        create_array create_element edit_array edit_element inspect_element
    """.split()),
    "freecad_ai_bridge.exchange_ops": frozenset("""
        export_model import_model
    """.split()),
    "freecad_ai_bridge.geometry_ops": frozenset("""
        capture_view check_interference get_mass_properties get_view_state highlight_subelements list_subelements
        measure_angle measure_distance resolve_subelement select_subelement
    """.split()),
    "freecad_ai_bridge.lint_ops": frozenset("""
        compare_document_state lint_document
    """.split()),
    "freecad_ai_bridge.mesh_ops": frozenset("""
        create_mesh from_shape inspect_mesh repair_mesh to_shape
    """.split()),
    "freecad_ai_bridge.operations": frozenset("""
        close_document create_document delete_object execute_batch get_capabilities get_document_state
        inspect_object list_objects list_objects_page open_document resolve_reference save_document
    """.split()),
    "freecad_ai_bridge.part_ops": frozenset("""
        boolean_common boolean_cut boolean_fuse create_surface extrude loft make_box make_cone make_cylinder
        make_face make_helix make_shapestring make_shell make_solid make_sphere make_torus make_wedge make_wire
        mirror_object move_object offset_2d offset_shape part_chamfer part_fillet refine_shape repair_shape
        revolve rotate_object scale_object scrub_edges section set_placement sew_faces split_shape sweep
        validate_shape
    """.split()),
    "freecad_ai_bridge.partdesign_ops": frozenset("""
        chamfer create_body create_datum create_shapebinder draft edit_feature fillet groove hole linear_pattern
        loft mirrored multi_transform pad pocket polar_pattern revolution subtractive_loft subtractive_pipe sweep
        thickness
    """.split()),
    "freecad_ai_bridge.sketcher_ops": frozenset("""
        add_arc add_bspline add_circle add_constraint_angle add_constraint_angle_to_axis add_constraint_block
        add_constraint_coincident add_constraint_diameter add_constraint_distance add_constraint_distance_x
        add_constraint_distance_x_between add_constraint_distance_y add_constraint_distance_y_between
        add_constraint_equal add_constraint_horizontal add_constraint_length add_constraint_lock
        add_constraint_parallel add_constraint_perpendicular add_constraint_point_on_object add_constraint_radius
        add_constraint_symmetric add_constraint_tangent add_constraint_vertical add_ellipse add_external_geometry
        add_line add_point add_polygon add_profile add_rectangle add_slot copy_geometry create_sketch
        delete_constraint delete_external_geometry delete_geometry extend_geometry fillet_geometry get_sketch_info
        mirror_geometry move_geometry_point set_constraint_mode set_constraint_value set_geometry_construction
        set_sketch_attachment trim_geometry
    """.split()),
    "freecad_ai_bridge.techdraw_ops": frozenset("""
        create_annotation create_balloons create_bom_table create_detail create_dimension create_leader
        create_page create_projection_group create_section create_view export_page inspect_page list_geometry
        list_templates set_layout update_bom_annotations update_page
    """.split()),
    "freecad_ai_bridge.view_ops": frozenset("""
        export_obj export_step export_stl fit_all get_console_log get_screenshot import_step import_stl
        measure_object redo set_color set_transparency set_view set_visibility undo
    """.split()),
}
ALLOWED_MODULES = tuple(OPERATIONS)


def raw_python_enabled():
    return False  # compatibility capability; there is no code-execution endpoint


def check_operation(module, function):
    return isinstance(module, str) and isinstance(function, str) and function in OPERATIONS.get(module, ())


def check_module(module):
    return isinstance(module, str) and module in OPERATIONS


def resolve_function(module, function):
    if not check_operation(module, function):
        raise BridgeError("rpc_not_allowed", "RPC operation is not allowed")
    target = getattr(importlib.import_module(module), function, None)
    if not inspect.isfunction(target) or target.__module__ != module:
        raise BridgeError("rpc_not_allowed", "RPC target must be an explicitly allowed bridge operation")
    return target
