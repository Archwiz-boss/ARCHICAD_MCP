---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-excel-workbook-update-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/excel-workbook-update-archicad.md
    title: "Archwiz Bridge domain/excel-workbook-update-archicad.md"
name: excel-workbook-update
description: Writes Archicad takeoff results into the user's existing estimate workbook - contract inspection, row matching, dry-run, formula protection, timestamped backup, change marking and read-back of subtotals. The workbook side follows the upstream method; quantities come from this repo's takeoff tools. Use for 更新既有 Excel, 回寫估算表, update existing workbook.
---

# Update an existing Excel workbook from Archicad quantities

Method: `domain/excel-workbook-update-archicad.md`.

## Steps

1. Run the takeoff tool the workbook needs (e.g. `get_zone_takeoff`, `get_wall_takeoff`) and keep its formulas and sources.
2. Inspect the workbook locally: sheet, header row, column addresses, formula columns.
3. Match model records to rows; list unmatched records and rows instead of guessing.
4. Dry-run: show old → new per cell; never touch formula cells.
5. After confirmation: back up with a timestamp, write values, mark changed cells, save.
6. Reopen and read back the written cells and subtotals; report differences.
