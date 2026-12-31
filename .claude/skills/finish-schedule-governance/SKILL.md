---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-finish-code-governance-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/finish-code-governance-archicad.md
    title: "Archwiz Bridge domain/finish-code-governance-archicad.md"
name: finish-schedule-governance
description: Audits Archicad zone finish codes and renames them; writes only after preview and confirmation. 觸發條件：粉刷明細、材料代碼、跳號、重排、finish schedule、finish code remap。
---

# Finish code governance (Archicad)

Method: `domain/finish-code-governance-archicad.md`.

## Steps

1. `archicad-connect` → `port`; find the zone properties that hold the codes with `list_properties`.
2. `check_finish_codes(port, code_properties, story)`; present gaps, single-use codes, malformed and missing values. Several codes in one value are joined with `+` (`W01+W02` is two codes; `W 12` is one).
3. If the user wants to renumber: agree a mapping, e.g. `{"F03": "F02"}`; check it does not merge two codes by accident. Write each key as it appears in the property value (`W 12` and `W12` are different keys); `+` and other separators are kept.
4. `preview_finish_code_remap(port, code_properties, mapping, story)`; show old → new per zone, `skipped`, `unreadable` (zones whose codes could not be read; they are not changed), `dry_run_failures`.
5. After explicit confirmation: `apply_finish_code_remap(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report `success`, failures and mismatches; remind that materials boards and legends are not updated. When `note` gives a number of times to press Undo, relay it (every 500 values are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).
