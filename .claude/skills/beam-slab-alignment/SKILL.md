---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T01:12:17+08:00" }
sources:
  - id: domain-beam-slab-alignment-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/beam-slab-alignment-archicad.md
    title: "Archwiz Bridge domain/beam-slab-alignment-archicad.md"
name: beam-slab-alignment
description: Aligns Archicad beam tops to structural slab tops or undersides. Writes after preview and confirmation. 觸發條件：降樑、梁貼樓板底、樑頂貼齊樓板底、梁頂齊樓板頂、beam top to slab。
---

# Beam top to structural slab (Archicad)

Method: `domain/beam-slab-alignment-archicad.md`. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask both questions in one message; never choose for the user. To suggest, call `preview_beam_slab_alignment(port, story)` alone for `slab_groups`.
   - How are the slabs drawn? Up to the sides of the beam → `alignment="slab_top"` (beam top = slab top). Over the beam → `alignment="slab_bottom"` (beam top = slab underside).
   - What marks a structural slab? `structural_layers` (whole layer names, see `list_layers`), `load_bearing_only=true` (Structural Function), or both.
3. `preview_beam_slab_alignment(port, story, alignment, structural_layers, load_bearing_only, target_slabs, max_gap_m, search_distance_m, beam_guids)`.
4. Brief preview: `slab_filter` (conditions, matched, excluded, unreadable; unreadable slabs are not used), beam count, alignment, slab layers, old → new levels (identical ones grouped), `skipped` with reasons, and every warning with its beams (`unchanged_warnings` included). Per beam shift, slab and `basis` on 「看明細」. If `slab_layer` is a finish layer, ask before going on.
5. For every beam in `needs_decision` (slabs of different heights, or slabs at too few sample points), show the reason, the warning and all candidates (GUID, ID, layer, height, points) and let the user pick. Preview again with `target_slabs={beam GUID: slab GUID}`. Without a pick the beam is not written.
6. Calibrate: pick one beam, preview with `beam_guids=[guid]`, show it, and after the user confirms apply with its `plan_token`; ask the user to check it in a section.
7. After the user confirms the calibration: preview the full story again and show it. After confirmation of that preview: `apply_beam_slab_alignment(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
8. Report `success`, `write_failed`, `read_back_mismatch`, and the beams left in `needs_decision`. Relay `note`: Undo presses (every 100 beams are one undo step, so one Undo takes back only the last batch) and warnings (`domain/write-preview-archicad.md` 分批寫入與復原).

## Never

- Guess `alignment`, the layer names or the slab of a beam in `needs_decision`.
- Skip the calibration beam while live verification is not recorded.
