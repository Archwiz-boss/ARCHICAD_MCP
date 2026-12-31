---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T14:22:00+08:00" }
sources:
  - id: domain-wall-section-batch-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/wall-section-batch-archicad.md
    title: "Archwiz Bridge domain/wall-section-batch-archicad.md"
name: wall-section-batch
description: Creates Archicad sections per wall or opening on walls with openings. Writes after preview and confirmation. 觸發條件：牆面套管剖面、批次建立剖面、開孔剖面、wall section batch。
---

# Wall section batch (Archicad)

Method: `domain/wall-section-batch-archicad.md`. Reply style: `domain/reply-style-archicad.md`. Write safety: `domain/write-preview-archicad.md`.

1. `archicad-connect` → `port`; resolve the story. Suggest settings and ask once for missing choices: name prefix and start number, one section per wall (`parallel`) or opening (`perpendicular`), library-part keyword filter (e.g. 套管), and numbering order.
2. `preview_wall_sections(port, story, mode, name_prefix, offset_m, margin_m, opening_keywords, wall_guids, start_number, height_margin_m, sort_order, column_tolerance_m)`. Show story, mode, count and name range, with a compact section name → wall → column → covered openings list (include `wall_guid` for shared IDs). Report `skipped` with reasons, `name_conflicts`, unreadable or unchecked items, and `teamwork_warning` if present. Conflicts require a revised prefix or start number and a new preview.
3. State the write can be partial. After explicit confirmation of the displayed preview, `apply_wall_sections(port, plan_token)` with its single-use token. Changed settings require a fresh preview and consent. Follow the write safety Domain for refusal, interruption or unverified results; check the model before retrying an unknown result.
4. Report `created`, `write_failed` and `read_back_missing`; relay Undo instructions and warnings from `note`. Ask the user to check the Edit > Undo step name.

## Reference

Plan order defaults to `sort_order="x_then_y"` (left to right, then top to bottom); `"element_id"` orders by wall ID. `column_tolerance_m` (default 0.5) groups nearby X positions into a column numbered from the top; see 編號順序 in the method. Curved, trapezoid, polygonal and hotlinked walls have no promised sections. Each batch of up to 50 sections has its own Undo step; other add-ons can add steps even after one batch.
