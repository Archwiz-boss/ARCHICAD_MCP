---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-finish-code-governance-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/finish-code-governance-archicad.md
    title: "Archwiz Bridge domain/finish-code-governance-archicad.md"
name: finish-schedule-governance
description: Audits finish codes (F/B/W/C...) stored in Archicad zone properties - codes per prefix, numbering gaps, zones per code, malformed and missing values - and renames codes with a Tapir dry-run preview, confirmation and read-back. Use for 粉刷明細, 材料代碼, 跳號, 重排, finish schedule, finish code remap.
---

# Finish code governance (Archicad)

Method: `domain/finish-code-governance-archicad.md`.

## Steps

1. `archicad-connect` → `port`; find the zone properties that hold the codes with `list_properties`.
2. `check_finish_codes(port, code_properties, story)`; present gaps, single-use codes, malformed and missing values.
3. If the user wants to renumber: agree a mapping, e.g. `{"F03": "F02"}`; check it does not merge two codes by accident.
4. `preview_finish_code_remap(port, code_properties, mapping, story)`; show old → new per zone, `skipped`, `unreadable` (zones whose codes could not be read; they are not changed), `dry_run_failures`.
5. After explicit confirmation: `apply_finish_code_remap(...)` with the same arguments plus `plan_token`.
6. Report `success`, failures and mismatches; remind that materials boards and legends are not updated. When `note` gives a number of times to press Undo, relay it: every 500 values are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.
