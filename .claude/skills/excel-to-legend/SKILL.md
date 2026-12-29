---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-table-worksheet-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/table-worksheet-archicad.md
    title: "Archwiz Bridge domain/table-worksheet-archicad.md"
name: excel-to-legend
description: Draws an Excel table into a new Archicad worksheet. Writes after preview and confirmation. 觸發條件：Excel 表格、表格匯入、excel to drafting、excel to legend。
---

# Excel table to worksheet (Archicad)

Method: `domain/table-worksheet-archicad.md`.

## Steps

1. Read the Excel sheet locally (e.g. openpyxl) into rows of display strings; note merged cells and tell the user they will be split.
2. `archicad-connect` → `port`.
3. Agree worksheet name and ID, column widths and row height (model metres) and text height (mm).
4. `preview_table_worksheet(port, name, reference_id, rows, col_widths_m, row_height_m, text_height_mm, layer_index)`; pick a layer that is visible in worksheets (`list_layers`); resolve conflicts.
5. After confirmation: `apply_table_worksheet(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明. If `on_hidden_layer` is not empty, the table cannot be seen: tell the user which layer to show. If `misplaced_texts` is not empty, some texts did not read back where the preview put them: list them and ask the user to look at the worksheet. Relay from `note` how many times to press Undo, and that the empty worksheet stays and must be deleted by hand. If lines or texts were refused or their result is unknown, relay `note`: check the model and the name of the step in Edit > Undo before pressing Undo.
6. Offer to place it with `viewport-arrangement` (`list_views` with `map="project"`).
