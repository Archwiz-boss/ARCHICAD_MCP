"""Archicad / Tapir version support matrix.

This is the single source of truth for which Archicad versions this server
claims to support. Docs (docs/version-support.md) and tests read it from here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

SupportStatus = Literal["supported", "unsupported", "unknown"]

# Archicad versions this project targets. Tapir publishes Add-On builds for
# Archicad 25-29 on Windows and macOS (see Tapir README, "archicad-versions").
SUPPORTED_ARCHICAD_VERSIONS: tuple[int, ...] = (25, 26, 27, 28, 29)

# Lowest Tapir release this project is written against. Older Tapir builds may
# lack commands; the server reports that instead of failing silently.
MIN_TAPIR_VERSION = "3.0.0"

# Facade panels alone need a newer Tapir, because CreateMorphs changed the direction in which it turns a Morph.
FACADE_MIN_TAPIR_VERSION = "3.2.0"

# Text edits on layouts and worksheets alone need the Tapir whose source code they were written from.
TEXT_PAGES_MIN_TAPIR_VERSION = "3.2.0"

# Each Archicad version is verified on real hardware separately. "offline"
# means only unit tests have run; it is NOT a claim that the version works.
# "partial-windows" means some tools passed on a live Archicad and others did not or changed since: see LIVE_TOOLS.
VerificationLevel = Literal["offline", "partial-windows", "live-windows", "live-macos", "live-both"]
VERIFICATION: dict[int, VerificationLevel] = {v: "offline" for v in SUPPORTED_ARCHICAD_VERSIONS} | {
    28: "partial-windows"}

# Live results per tool (evidence: docs/version-support.md).
#   passed - results were checked against a known answer, or a write was applied and read back correctly
#   ran    - the call worked, but its values were not checked independently
#   retest - it failed, or it passed and its behaviour changed afterwards; treat it as offline-tested
LiveResult = Literal["passed", "ran", "retest"]
LIVE_TOOLS: dict[int, dict[str, LiveResult]] = {28: {
    **dict.fromkeys(("list_archicad_instances", "find_elements", "list_layers",
                     "check_collisions", "check_green_material_schema", "read_dxf_layers",
                     "count_openings_by_zone", "get_stories", "list_properties", "get_element_table",
                     "highlight_elements_by_value", "clear_highlight",
                     "preview_wall_thickness_dimensions",
                     "get_curtain_wall_panels"), "passed"),
    # live_tests read-only run of 2026-12-30 (commit 8ccb8b0, Tapir 3.2.0) matched the known answers.
    **dict.fromkeys(("check_zone_area_definitions", "check_detectors_by_zone", "list_building_materials",
                     "get_attribute_folders", "get_classification_tree", "get_grids"), "passed"),
    # live_tests write run of 2026-12-30 (commit e5ff509, Tapir 3.2.0): preview, apply and read-back matched.
    **dict.fromkeys(("preview_zone_heights", "apply_zone_heights",
                     "preview_curtain_panel_pattern", "apply_curtain_panel_pattern",
                     "apply_wall_thickness_dimensions"), "passed"),
    # Rerun after their path fix (commit a1e8397, Tapir 3.2.0).
    **dict.fromkeys(("get_layout_book", "list_views"), "passed"),
    **dict.fromkeys(("get_version_support", "get_model_summary",
                     "get_unused_attributes", "get_mep_preference_tables", "get_profile_preview",
                     "find_ifc_structural_candidates", "get_library_part_usage", "get_zone_contents"), "ran"),
    # Only designated exits count since its last live round; the one live case has a single door.
    "check_walking_distance": "retest",
    # It can now apply the smoke exhaust factors by operation type; offline-tested only since its live run.
    "get_exterior_openings_by_zone": "retest",
    # Accessible spaces now have their own minimum length; offline-tested only.
    "check_parking_spaces": "retest",
    # The table texts were one row low live; the batch case stopped before apply.
    # Batch preview also needs a live retest of its warning when rollback cannot be verified.
    **dict.fromkeys(("preview_table_worksheet", "apply_table_worksheet", "preview_command_batch",
                     "apply_command_batch"), "retest"),
    # Finish codes joined by "+" or written with a space, and one-pass renaming, are offline-tested only.
    **dict.fromkeys(("check_finish_codes", "preview_finish_code_remap", "apply_finish_code_remap"), "retest"),
    # Default grid letters skip I and O and go on as AA, AB after Z, lines that are already there are not created, and
    # without a story the preview asks which one; offline-tested only.
    **dict.fromkeys(("preview_create_grids", "apply_create_grids"), "retest"),
    # Panels are not created where a morph already stands; offline-tested only since their live run.
    **dict.fromkeys(("preview_facade_panels", "apply_facade_panels"), "retest"),
    # Marks are compared after NFKC, without spaces and in upper case, by a reading the user chooses; offline only.
    **dict.fromkeys(("check_duplicate_marks",), "retest"),
    # Balcony zones count as outdoors and walls can be partly exterior; offline-tested only since its live run.
    "check_wall_orientation": "retest",
    # Layout database errors and unreadable navigator branches are reported separately; offline-tested only.
    "check_issue_readiness": "retest",
    # New tools; offline-tested only. The faces 10 and 20, column corners and following a moved wall are unconfirmed.
    **dict.fromkeys(("preview_room_clear_dimensions", "apply_room_clear_dimensions"), "retest"),
    # Old numbers and conflicts now come from the property that is written; live so far: the built-in one only.
    **dict.fromkeys(("preview_zone_numbering", "apply_zone_numbering"), "retest"),
    # Licences written without ValidUntil are judged by the date on the element, and as_of may not be in the past.
    # Apply now reports approved unparsed dates by confirmed slot when other writes on the same element fail.
    **dict.fromkeys(("get_green_material_info", "preview_green_material_write", "apply_green_material_write"), "retest"),
    # Without a story they now cover the model texts of every story instead of the window in front. Named layouts and
    # worksheets are written with another command; offline-tested only.
    **dict.fromkeys(("preview_text_edits", "apply_text_edits"), "retest"),
    # Numbered by position in plan by default; the one live section says nothing about the order.
    **dict.fromkeys(("preview_wall_sections", "apply_wall_sections"), "retest"),
    # They now read the drawings already on the layout and skip the cells those block; live so far: an empty layout.
    **dict.fromkeys(("preview_place_views", "apply_place_views"), "retest"),
    # Only closed rectangles are columns now; the live runs before had no open or slanted outlines.
    "read_dxf_columns": "retest",
    # It can now pair double lines and read marks; the single-line reading is unchanged. Offline tests only.
    "read_dxf_beams": "retest",
    # Sizes, places and angles that are no finite number are now refused, in the check beams use too, and columns are
    # not created where the story already has one; offline-tested only.
    **dict.fromkeys(("preview_create_columns", "apply_create_columns"), "retest"),
    # Every beam may carry its own section and mark, the batch section became optional, and beams are not created
    # where the story already has one at that level; offline-tested only.
    **dict.fromkeys(("preview_create_beams", "apply_create_beams"), "retest"),
    # The preview is now bound to the very window, not only its type; offline-tested only.
    **dict.fromkeys(("preview_layer_visibility", "apply_layer_visibility"), "retest"),
    # Rewritten after their live run: alignment, slab filter, samples along the beam. Offline tests only since then.
    **dict.fromkeys(("preview_beam_slab_alignment", "apply_beam_slab_alignment"), "retest"),
    # New tool; offline-tested only. Reading a fill outline (coordinates, arcs, holes) is unconfirmed live.
    "check_height_ratio": "retest",
    # New tools; offline-tested only. Nothing was drawn in a live Archicad yet.
    **dict.fromkeys(("preview_height_ratio_drawings", "apply_height_ratio_drawings"), "retest"),
    # Behaviour changed after its live run; offline-tested only.
    "get_zone_takeoff": "retest",
    # Behaviour changed after its live run; offline-tested only.
    "get_wall_takeoff": "retest",
    # Behaviour changed after its live run; offline-tested only.
    "find_tall_walls": "retest",
}}

# Lowest Archicad version of the Tapir and official JSON API ("API.") commands this server uses, for commands that
# need more than Archicad 25. Sources: the Tapir command documentation shipped with multiconn_archicad 0.11.2, and
# the per-version command lists in Graphisoft's `archicad` Python packages. The gateway
# enforces it for every call, so a tool cannot reach an unavailable command.
COMMAND_MIN_ARCHICAD: dict[str, int] = {
    "GetRelationsOfElements": 26,
    "GetGridElements": 26,
    "CreateGridElements": 26,
    "GetUnusedAttributes": 27,
    "GetMEPPreferenceTables": 28,
    "API.GetAttributeFolderStructure": 27,
}

# The same requirement seen from the tools, for get_version_support and the docs. Tools not listed work with
# every supported version as far as the documentation says. tests/test_versions.py derives this from the code.
TOOL_MIN_ARCHICAD: dict[str, int] = {
    "check_wall_orientation": 26,
    "count_openings_by_zone": 26,
    "get_zone_takeoff": 26,
    "get_exterior_openings_by_zone": 26,
    "find_tall_walls": 26,
    "get_grids": 26,
    "preview_create_grids": 26,
    "apply_create_grids": 26,
    "check_walking_distance": 26,
    "get_unused_attributes": 27,
    "get_mep_preference_tables": 28,
    "get_attribute_folders": 27,
}


class ArchicadVersionError(RuntimeError):
    """The running Archicad is too old for a command."""


def require_command_version(command: str, archicad_version: int | None) -> None:
    """Raise if the command needs a newer Archicad. An unreadable version is let through to Archicad."""
    need = COMMAND_MIN_ARCHICAD.get(command)
    if need is not None and archicad_version is not None and archicad_version < need:
        raise ArchicadVersionError(
            f"This needs Archicad {need} or later (command {command}); "
            f"the connected Archicad is {archicad_version}. Nothing was changed by this command.")


@dataclass(frozen=True)
class VersionCheck:
    archicad_version: int | None
    status: SupportStatus
    verification: VerificationLevel | None
    message: str


def check_archicad_version(version: int | None) -> VersionCheck:
    """Classify an Archicad major version against the support matrix."""
    if version is None:
        return VersionCheck(None, "unknown", None, "Archicad version could not be read.")
    if version in SUPPORTED_ARCHICAD_VERSIONS:
        level = VERIFICATION[version]
        note = {"offline": " Not yet verified on a live Archicad; treat results with care.",
                "partial-windows": " Only part of the tools passed on a live Archicad (Windows); get_version_support "
                                   "lists the result per tool."}.get(level, "")
        return VersionCheck(version, "supported", level, f"Archicad {version} is in the support matrix.{note}")
    return VersionCheck(
        version,
        "unsupported",
        None,
        f"Archicad {version} is outside the support matrix "
        f"({SUPPORTED_ARCHICAD_VERSIONS[0]}-{SUPPORTED_ARCHICAD_VERSIONS[-1]}).",
    )


def _parse(v: str) -> tuple[int, ...]:
    parts = []
    for p in v.split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


class TapirVersionError(RuntimeError):
    """The running Tapir is too old for a tool, or its version could not be read."""


def require_facade_tapir(tapir_version: str | None) -> None:
    """Raise unless the Tapir version is known and new enough for facade panels.

    Only two to four plain numbers count as a version. A pre-release such as 3.2.0-beta may lack the correction, so
    anything else is treated as unreadable. This is stricter than _parse, which the other checks use."""
    known = isinstance(tapir_version, str) and re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,9}){1,3}", tapir_version)
    if known:
        have, need = (tuple(map(int, v.split("."))) for v in (tapir_version, FACADE_MIN_TAPIR_VERSION))
        if have + (0,) * (len(need) - len(have)) >= need:
            return
    found = (f"The connected Tapir is {tapir_version}." if known else
             "The version of the connected Tapir could not be read" +
             (f" as plain numbers: it says {tapir_version!r}." if tapir_version else "."))
    raise TapirVersionError(
        f"Facade panels need Tapir {FACADE_MIN_TAPIR_VERSION} or later. {found} Nothing was created. Reason: according to "
        "the release notes and source code of Tapir, earlier versions turn a new Morph the opposite way, so on walls in "
        f"some directions the panels would end up in the wrong place. {FACADE_MIN_TAPIR_VERSION} was checked on a live "
        "Archicad 28; earlier versions were judged from the source code and not tested live. Ask the user to update Tapir. "
        "The other tools are not affected.")


def require_text_pages_tapir(tapir_version: str | None) -> None:
    """Raise unless the Tapir version is known and new enough for text edits on layouts and worksheets. As for facade
    panels, only plain numbers count as a version, so a pre-release is refused."""
    known = isinstance(tapir_version, str) and re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,9}){1,3}", tapir_version)
    if known:
        have, need = (tuple(map(int, v.split("."))) for v in (tapir_version, TEXT_PAGES_MIN_TAPIR_VERSION))
        if have + (0,) * (len(need) - len(have)) >= need:
            return
    found = (f"The connected Tapir is {tapir_version}." if known else
             "The version of the connected Tapir could not be read" +
             (f" as plain numbers: it says {tapir_version!r}." if tapir_version else "."))
    raise TapirVersionError(
        f"Text edits on layouts and worksheets need Tapir {TEXT_PAGES_MIN_TAPIR_VERSION} or later. {found} Nothing was "
        f"changed. Reason: how texts of a page that is not in front are read and written was checked in the source code of "
        f"{TEXT_PAGES_MIN_TAPIR_VERSION} only. Ask the user to update Tapir. Text edits in the model, without layouts or "
        "worksheets, work with the usual minimum version.")


def tapir_meets_minimum(tapir_version: str | None) -> bool | None:
    """True/False if comparable, None if the version is missing."""
    if not tapir_version:
        return None
    return _parse(tapir_version) >= _parse(MIN_TAPIR_VERSION)
