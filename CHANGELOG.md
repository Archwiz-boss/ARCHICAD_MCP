# Changelog

## Unreleased

- principles/ bundle mirroring BIM_MCP_study governance docs (principles, skill authoring, tool capability boundary, session guard, QA checklist, lessons, anti-lessons); upstream philosophy pages are linked, not copied.
- domain/ and .claude/skills/ are OKF v0.3 bundles (index.md, log.md, OKF frontmatter alongside BIM_MCP_study keys); `scripts/validate_okf.py` in CI.

## 0.2.0 — 2026-12-21

First batch of workflows ported from BIM_MCP_study (offline-tested only, not yet live-verified):

- element-query: `list_properties`, `find_elements`, `get_element_table` (SI units, per-cell errors, no widening of empty selection).
- floor-level-ordering: `get_stories` with name parsing and story-order consistency flag.
- zone-numbering: `preview_zone_numbering` (Tapir dryRun) and `apply_zone_numbering` (plan token, IsEditable gate, per-element results, read-back).
- wall-orientation-check: `check_wall_orientation` from Zone wallParts.
- element-coloring: `highlight_elements_by_value`, `clear_highlight`.
- model-consistency-checks: `check_duplicate_marks`, `check_zone_area_definitions`.
- Six domain files and six skills; in-memory fake Archicad for tests (53 tests).

## 0.1.0 — 2026-12-21

- Skeleton: MCP server on `multiconn_archicad`, gateway abstraction, tool policy registry.
- Tools: `list_archicad_instances`, `get_version_support`.
- Version matrix Archicad 25–29 (all `offline`), minimum Tapir 3.0.0.
- Public-safety scan script with a local untracked denylist.
- Skill `archicad-connect`.
