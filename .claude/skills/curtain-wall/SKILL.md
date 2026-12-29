---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-curtain-wall-pattern-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/curtain-wall-pattern-archicad.md
    title: "Archwiz Bridge domain/curtain-wall-pattern-archicad.md"
name: curtain-wall
description: Reads Archicad curtain wall panels and assigns classes by pattern. Writes after preview and confirmation. 觸發條件：帷幕牆、面板排列、curtain wall、panel pattern。
---

# Curtain wall panel pattern (Archicad)

Method: `domain/curtain-wall-pattern-archicad.md`.

## Steps

1. `archicad-connect` → `port`; get the curtain wall GUID (selection via `find_elements`).
2. `get_curtain_wall_panels(port, cw_guid)`; show classes and the current grid.
3. Agree a pattern with the user (rows from the top, class names or indexes).
4. `preview_curtain_panel_pattern(port, cw_guid, pattern)`; show the resulting grid and change count. If `blocked` is set, give the reason and stop. Tell the user that Archicad rebuilds the frames and panels, so hand-made changes to single ones can be lost.
5. After confirmation: `apply_curtain_panel_pattern(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report success, mismatches and `grid_changed`; relay what `note` says about undo. If the grid moved after a write, ask the user to undo. If `note` says nothing was written, do not ask for Undo; if the write was refused or its result is unknown, ask the user to check the model and the name of the step in Edit > Undo first.
