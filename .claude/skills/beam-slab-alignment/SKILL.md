---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-beam-slab-alignment-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/beam-slab-alignment-archicad.md
    title: "Archwiz Bridge domain/beam-slab-alignment-archicad.md"
name: beam-slab-alignment
description: Moves straight level Archicad beams to meet the slab underside. Writes after preview and confirmation. 觸發條件：降樑、梁貼樓板底、樑頂貼齊樓板底、beam top to slab underside。
---

# Beam top to slab underside (Archicad)

Method: `domain/beam-slab-alignment-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. `preview_beam_slab_alignment(port, story, max_gap_m)`; show each beam's old → new level, shift, slab, warnings; `unchanged`; `skipped`.
3. Calibrate: pick one beam, preview with `beam_guids=[guid]`, show it, and after the user confirms apply with its `plan_token`; ask the user to check it in a section.
4. After the user confirms the calibration: preview again for the full story and show it. After confirmation of that preview: `apply_beam_slab_alignment(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
5. Report `success`, `write_failed`, `read_back_mismatch`. When `note` gives a number of times to press Undo, relay it (every 100 beams are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Never

- Skip the calibration beam while live verification is not recorded.
