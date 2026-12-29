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

Method: `domain/facade-panels-archicad.md`.

## Steps

1. `archicad-connect` → `port`; get the wall GUID. These tools need Tapir 3.2.0 or later and refuse older or unreadable versions (a pre-release such as 3.2.0-beta counts as unreadable): according to the release notes and source code of Tapir, earlier versions turn a new Morph the opposite way, so panels land in the wrong place on walls in some directions (3.2.0 is tested live, 3.0.0 and 3.1.0 are not). If refused, relay the reason and the connected version, and ask the user to update Tapir.
2. If the user brings a photo, agree panel width, height, gap and depth rhythm from it; state the result as numbers.
3. `preview_facade_panels(port, wall_guid, panel_width_m, panel_height_m, gap_m, depths_m, side, face_offset_m, bottom_m, top_m, favorite_name, layer_index)`; `favorite_name` and `layer_index` if any.
4. Show grid size, favorite, layer index, panel count, first panels and which side they face; confirm the side with the user. Relay `warning` if set. If `plan_omitted` is above 0, the preview lists only the first `plan_listed` rows: before asking for confirmation, tell the user `plan_total`, `plan_omitted` and the count of each size in `sizes`. Warn that duplicates added after the preview (or applying two previews of the same wall) are not refused (read `domain/write-preview-archicad.md` section 重複套用不會被擋).
5. After confirmation: `apply_facade_panels(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report created count and failures; ask the user to check the model afterwards. When `note` gives a number of times to press Undo, relay it (every 100 panels are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Never

- Promise curved, chamfered or tilted panels; they are not implemented.
