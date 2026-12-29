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
2. Ask for bay spacings in metres (x left to right, y bottom to top), origin, extension and labels.
3. `preview_create_grids(...)`; show lines with labels; warn if grids already exist.
4. After confirmation: `apply_create_grids(port, plan_token)`.
5. Report `created` and mismatches; if labels were not written, say so. If every line was refused or the result is unknown, relay `note`: check the model and the name of the step in Edit > Undo before pressing Undo.

## Single-use preview (live-tested on Archicad 28 before apply took the token alone; that change and the report of an interrupted write have offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview. Apply takes only `port` and `plan_token` and refuses any other argument; to change a setting, preview again and get a new confirmation. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Known limit: duplicates are not refused

If someone added grid lines at the same position after the preview, apply still writes what was previewed, so the model ends up with duplicate or overlapping elements. Tell the user before applying, ask them to check the model afterwards, and mention that Archicad's undo takes the write back.
