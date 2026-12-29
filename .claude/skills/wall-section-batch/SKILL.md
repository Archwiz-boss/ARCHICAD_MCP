---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-wall-section-batch-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/wall-section-batch-archicad.md
    title: "Archwiz Bridge domain/wall-section-batch-archicad.md"
name: wall-section-batch
description: Creates sections in batch for the straight walls of one Archicad story that host openings or sleeves - one section looking at each wall (parallel) or one across each opening (perpendicular) - after confirming the name prefix and start number, with a computed preview, name-conflict check and Project Map read-back. Use for 牆面套管剖面, 批次建立剖面, 開孔剖面, wall section batch.
---

# Wall section batch (Archicad)

Method: `domain/wall-section-batch-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask the user first: name prefix and start number, mode (`parallel` per wall or `perpendicular` per opening), and whether to limit to openings whose library part contains a keyword (e.g. 套管).
3. `preview_wall_sections(port, story, mode, name_prefix, offset_m, margin_m, opening_keywords, wall_guids, start_number, height_margin_m)`.
4. Show the list: name, wall, openings covered; `skipped` with reasons; `name_conflicts`. If there are conflicts, ask for another prefix or start number and preview again.
5. Ask for explicit confirmation; the write is not atomic.
6. After confirmation only: `apply_wall_sections(...)` with the same arguments plus `plan_token`.
7. Report `created`, `write_failed` and `read_back_missing`. When `note` gives a number of times to press Undo, relay it: every 50 sections are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results. Another installed add-on can add undo steps of its own after new sections, also after a single batch: ask the user to look at the name of the step in Edit > Undo.

## Never

- Apply with name conflicts or without a preview the user saw.
- Promise sections for curved or hotlinked walls.
