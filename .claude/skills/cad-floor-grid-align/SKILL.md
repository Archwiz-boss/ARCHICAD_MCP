---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-grid-setout-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/grid-setout-archicad.md
    title: "Archwiz Bridge domain/grid-setout-archicad.md"
name: cad-floor-grid-align
description: Creates Archicad grids from user-given bay spacings; cannot read DWG. Writes after preview and confirmation. 觸發條件：軸線、建立軸網、柱線、grid from CAD、setting out。
---

# Grid set-out (Archicad)

Method: `domain/grid-setout-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `get_grids(port)` to see existing grids.
2. Ask for bay spacings in metres (x left to right, y bottom to top), origin, extension and labels. Default labels: vertical lines 1, 2, 3 … left to right; horizontal lines A, B, C … bottom to top, skipping I and O (after Z: AA, AB). Labels the user gives are used unchanged.
3. `preview_create_grids(...)`; show lines with labels; warn if grids already exist. Duplicates added after the preview are not refused; warn the user before applying and ask them to check the model afterwards (read `domain/write-preview-archicad.md` section 重複套用不會被擋).
4. After confirmation: `apply_create_grids(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
5. Report `created` and mismatches; if labels were not written, say so. If every line was refused or the result is unknown, relay `note`: check the model and the name of the step in Edit > Undo before pressing Undo.
