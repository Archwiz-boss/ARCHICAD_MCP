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

Method: `domain/layer-visibility-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `list_layers(port, keyword)`; agree which layers mean "planting", "furniture" and so on in this project.
3. `preview_layer_visibility(port, hide_keywords, show_keywords)`; show changes and conflicts.
4. Name the `window` in the preview: only the window in front changes, worksheets and layouts keep their own state; suggest noting the current layer combination.
5. After confirmation: `apply_layer_visibility(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report success; suggest saving a layer combination if the setting should last. Say that Ctrl+Z does not take this back and can undo earlier work instead.
7. To go back: same window in front, then preview again with the layers of `previous_state` - `hide_keywords` for those with `hidden` true, `show_keywords` for the others. Check that preview, because a keyword also matches longer names; show it, and after confirmation apply with its `plan_token`. If names contain each other and go back to different states, set one name per run, from the shortest to the longest.
