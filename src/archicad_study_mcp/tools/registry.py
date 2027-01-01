"""Tool policy registry: every tool's access level, declared in one place.

access:
  read   - reads model data only
  visual - transient: selection, highlight, or a trial run Archicad rolls back; no model data is kept
  write  - changes the Archicad model (must go through a preview first)
"""

from __future__ import annotations

from typing import Literal

Access = Literal["read", "visual", "write"]

TOOL_POLICY: dict[str, Access] = {
    "list_archicad_instances": "read",
    "get_version_support": "read",
    "list_properties": "read",
    "find_elements": "read",
    "get_element_table": "read",
    "get_stories": "read",
    "preview_zone_numbering": "read",
    "apply_zone_numbering": "write",
    "check_wall_orientation": "read",
    "highlight_elements_by_value": "visual",
    "clear_highlight": "visual",
    "check_duplicate_marks": "read",
    "check_zone_area_definitions": "read",
    "check_collisions": "read",
    "count_openings_by_zone": "read",
    "get_zone_takeoff": "read",
    "get_wall_takeoff": "read",
    "get_exterior_openings_by_zone": "read",
    "check_parking_spaces": "read",
    "preview_zone_heights": "read",
    "apply_zone_heights": "write",
    "preview_text_edits": "read",
    "apply_text_edits": "write",
    "get_layout_book": "read",
    "list_views": "read",
    "preview_place_views": "read",
    "apply_place_views": "write",
    "preview_wall_sections": "read",
    "apply_wall_sections": "write",
    "preview_wall_thickness_dimensions": "read",
    "apply_wall_thickness_dimensions": "write",
    "preview_room_clear_dimensions": "read",
    "apply_room_clear_dimensions": "write",
    "check_detectors_by_zone": "read",
    "find_tall_walls": "read",
    "check_finish_codes": "read",
    "preview_finish_code_remap": "read",
    "apply_finish_code_remap": "write",
    "get_model_summary": "read",
    "check_issue_readiness": "read",
    "get_library_part_usage": "read",
    "get_unused_attributes": "read",
    "list_building_materials": "read",
    "get_mep_preference_tables": "read",
    "preview_beam_slab_alignment": "read",
    "apply_beam_slab_alignment": "write",
    "find_ifc_structural_candidates": "read",
    "get_grids": "read",
    "preview_create_grids": "read",
    "apply_create_grids": "write",
    "check_green_material_schema": "read",
    "get_green_material_info": "read",
    "preview_green_material_write": "read",
    "apply_green_material_write": "write",
    "get_curtain_wall_panels": "read",
    "preview_curtain_panel_pattern": "read",
    "apply_curtain_panel_pattern": "write",
    "preview_facade_panels": "read",
    "apply_facade_panels": "write",
    "check_walking_distance": "read",
    "list_layers": "read",
    "preview_layer_visibility": "read",
    "apply_layer_visibility": "write",
    "preview_table_worksheet": "read",
    "apply_table_worksheet": "write",
    "read_dxf_layers": "read",
    "read_dxf_columns": "read",
    "read_dxf_beams": "read",
    "preview_create_columns": "read",
    "apply_create_columns": "write",
    "preview_create_beams": "read",
    "apply_create_beams": "write",
    "preview_command_batch": "visual",
    "apply_command_batch": "write",
    "get_profile_preview": "read",
    "get_attribute_folders": "read",
    "get_classification_tree": "read",
    "get_zone_contents": "read",
    "check_height_ratio": "read",
    "preview_height_ratio_drawings": "read",
    "apply_height_ratio_drawings": "write",
}


def annotations_for(name: str) -> dict[str, bool]:
    if name not in TOOL_POLICY:
        raise RuntimeError(f"Tool {name!r} is missing from TOOL_POLICY; declare its access level first.")
    access = TOOL_POLICY[name]
    return {
        "readOnlyHint": access == "read",
        "destructiveHint": access == "write",
    }
