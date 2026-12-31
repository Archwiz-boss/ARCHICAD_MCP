---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-layer-visibility-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/layer-visibility-archicad.md
    title: "Archwiz Bridge domain/layer-visibility-archicad.md"
name: view-category-visibility
description: Hides or shows Archicad layers by name keyword. Writes after preview and confirmation. 觸發條件：隱藏、顯示、圖層、隱藏植栽、隱藏家具、category visibility、layer visibility。
---

# Layer visibility (Archicad)

Method: `domain/layer-visibility-archicad.md`. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `list_layers(port, keyword)`; propose which layers mean "planting", "furniture" and so on; ask first only when the names leave it unclear.
3. `preview_layer_visibility(port, hide_keywords, show_keywords)`; show the `window`, layers going shown → hidden and back, and conflicts (settle first).
4. Say only the front window changes (worksheets and layouts keep their state), Ctrl+Z will not revert it, and suggest noting the layer combination.
5. After confirmation: `apply_layer_visibility(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
6. Report success; suggest saving a layer combination. Ctrl+Z would undo earlier work instead.
7. To go back: same window in front, then preview again with the layers of `previous_state` - `hide_keywords` for those with `hidden` true, `show_keywords` for the others. Check that preview, because a keyword also matches longer names; show it, and after confirmation apply with its `plan_token`. If names contain each other and go back to different states, set one name per run, from the shortest to the longest.
