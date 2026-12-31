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

Method: `domain/wall-section-batch-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask the user first: name prefix and start number, mode (`parallel` per wall or `perpendicular` per opening), whether to limit to openings whose library part contains a keyword (e.g. 套管), and the numbering order: by position in plan, left to right then top to bottom (`sort_order="x_then_y"`, the default), or by wall element ID (`"element_id"`).
3. `preview_wall_sections(port, story, mode, name_prefix, offset_m, margin_m, opening_keywords, wall_guids, start_number, height_margin_m, sort_order, column_tolerance_m)`. `column_tolerance_m` (default 0.5) is how far apart in X two walls may be and still count as one column, numbered from the top; see the Domain section 編號順序.
4. Show the list so the user can check which number goes to which wall: name, wall (add `wall_guid` when two walls share an ID), `column`, openings covered; `skipped` with reasons; `name_conflicts`. If there are conflicts, ask for another prefix or start number and preview again.
5. Ask for explicit confirmation; the write is not atomic.
6. After confirmation only: `apply_wall_sections(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
7. Report `created`, `write_failed` and `read_back_missing`. When `note` gives a number of times to press Undo, relay it (every 50 sections are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原). Another installed add-on can add undo steps of its own after new sections, also after a single batch: ask the user to look at the name of the step in Edit > Undo.

## Never

- Apply with name conflicts or without a preview the user saw.
- Promise sections for curved, trapezoid, polygonal or hotlinked walls.
