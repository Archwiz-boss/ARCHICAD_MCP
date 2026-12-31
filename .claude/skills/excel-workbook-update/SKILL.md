---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-excel-workbook-update-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/excel-workbook-update-archicad.md
    title: "Archwiz Bridge domain/excel-workbook-update-archicad.md"
name: excel-workbook-update
description: Writes Archicad takeoff results into an existing Excel file; backup, dry-run and confirmation first. 觸發條件：更新既有 Excel、回寫估算表、update existing workbook。
---

# Update an existing Excel workbook from Archicad quantities

Method: `domain/excel-workbook-update-archicad.md`. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`; run the takeoff tool the workbook needs (e.g. `get_zone_takeoff`, `get_wall_takeoff`) and keep its formulas and sources.
2. Inspect the workbook locally: sheet, header row, column addresses, formula columns.
3. Match model records to rows; list unmatched records and rows instead of guessing; ask open mapping questions once.
4. Dry-run: file, sheet, old → new per cell (identical ones grouped), formulas in full, unmatched and unread items; never touch formula cells.
5. After confirmation: back up with a timestamp, write values only (give the formulas separately), mark changed cells, save. Never add or delete rows; list extra and missing items.
6. Reopen and read back the written cells and subtotals; report differences and the backup file.
