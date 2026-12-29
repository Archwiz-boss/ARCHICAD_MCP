---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-beam-slab-alignment-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/beam-slab-alignment-archicad.md
    title: "Archwiz Bridge domain/beam-slab-alignment-archicad.md"
name: beam-slab-alignment
description: Moves straight horizontal Archicad beams of one story so the beam top meets the underside of the slab found at the beam midpoint, with a computed preview, a one-beam calibration, confirmation and level read-back. Use for 降樑, 梁貼樓板底, 樑頂貼齊樓板底, beam top to slab underside.
---

# Beam top to slab underside (Archicad)

Method: `domain/beam-slab-alignment-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. `preview_beam_slab_alignment(port, story, max_gap_m)`; show each beam's old → new level, shift, slab, warnings; `unchanged`; `skipped`.
3. Calibrate: pick one beam, preview and apply with `beam_guids=[guid]`, ask the user to check it in a section.
4. After the user confirms the calibration and the batch: preview again for the full story and apply with its `plan_token`.
5. Report `success`, `write_failed`, `read_back_mismatch`. When `note` gives a number of times to press Undo, relay it: every 100 beams are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.

## Never

- Skip the calibration beam while live verification is not recorded.
