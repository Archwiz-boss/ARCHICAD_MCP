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

Method: `domain/grid-setout-archicad.md`. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `get_grids(port)` to see existing grids.
2. Ask once for missing bay spacings in metres (x left to right, y bottom to top); propose origin, extension and labels (defaults: domain 預設軸號; the user's labels unchanged).
3. `preview_create_grids(...)`; brief preview: story (or that none is set), new lines per direction with spacings and labels, existing grid count (warn if any), and that labels are not written without `label_parameter`. Say that duplicates added after the preview are not refused; ask for a model check afterwards (`domain/write-preview-archicad.md` section 重複套用不會被擋). Each line on 「看明細」.
4. After confirmation: `apply_create_grids(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
5. Report `created` and mismatches; if labels were not written, say so. If every line was refused or the result is unknown, relay `note`: check the model and the name of the step in Edit > Undo before pressing Undo.
