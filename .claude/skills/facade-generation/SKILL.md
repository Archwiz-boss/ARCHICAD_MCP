---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-facade-panels-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/facade-panels-archicad.md
    title: "Archwiz Bridge domain/facade-panels-archicad.md"
name: facade-generation
description: Creates flat box panels (Morphs) on one side of a straight Archicad wall. Writes after preview and confirmation. 觸發條件：立面、立面板、格柵、facade panels。
---

# Facade panels (Archicad)

Method: `domain/facade-panels-archicad.md`. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`; get the wall GUID. These tools need Tapir 3.2.0 or later (see 版本需求 below); if refused, relay the reason and the connected version and ask the user to update Tapir.
2. Propose width, height, gap, depths and side as numbers (from a photo if given); ask once.
3. `preview_facade_panels(port, wall_guid, panel_width_m, panel_height_m, gap_m, depths_m, side, face_offset_m, bottom_m, top_m, favorite_name, layer_index)`; `favorite_name` and `layer_index` if any.
4. Brief preview: wall, number of new panels (nothing overwritten), grid and sizes, side they face (to be confirmed), face offset, favorite, layer index, and that openings are not cut. Relay `warning` if set. If `plan_omitted` is above 0, the preview lists only the first `plan_listed` rows: before asking for confirmation, tell the user `plan_total`, `plan_omitted` and the count of each size in `sizes`. Give `to_create` and `not_created`; list `duplicates` (not created), mention `overlaps` (`by_outline`: may not really touch); if `unreadable_existing` is above 0, say first that more duplicates are possible. Create a duplicate only if the user names it: preview again with its `approval_id` in `approved_duplicates`; never decide for the user (`domain/write-preview-archicad.md` section 同位置的重複元件). Panel rows on 「看明細」.
5. After confirmation: `apply_facade_panels(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
6. Report created count and failures; ask the user to check the model. Relay `note`: Undo presses (every 100 panels are one undo step, so one Undo takes back only the last batch) and warnings (`domain/write-preview-archicad.md` 分批寫入與復原).

## 版本需求

Tools refuse older or unreadable Tapir versions (a pre-release such as 3.2.0-beta counts as unreadable): according to the release notes and source code of Tapir, earlier versions turn a new Morph the opposite way, so panels land in the wrong place on walls in some directions (3.2.0 is tested live, 3.0.0 and 3.1.0 are not).

## Never

- Promise curved, chamfered or tilted panels; they are not implemented.
