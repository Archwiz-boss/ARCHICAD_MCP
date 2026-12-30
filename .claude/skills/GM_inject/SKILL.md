---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-green-material-properties-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/green-material-properties-archicad.md
    title: "Archwiz Bridge domain/green-material-properties-archicad.md"
name: GM_inject
description: Writes green material data to Archicad after preview and confirmation; expired licences need approval. 觸發條件：寫入綠建材、綠建材標註、GM inject、green material write。
---

# Green material write (Archicad)

Method: `domain/green-material-properties-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `check_green_material_schema(port)` must be complete for the fields to write.
2. Select the target elements with the user (e.g. `find_elements` for one wall build-up) and collect the data per slot.
3. If the data comes from a TABC snapshot, report the snapshot date first; older than 30 days, suggest updating it.
4. `preview_green_material_write(port, element_guids, certified, recycled_ratio, acoustic_nrc, slots)`. Give `ValidUntil` with every certificate. Without it the tool judges by the date the element already holds; an empty text erases that date. Leave `as_of` out; a date before today is refused.
5. If `plan_token` is null, show `unreadable_fields` and stop: `not_available` means the property does not exist for that element, `read_failed` means Archicad did not give the value. Otherwise show fields and values, `skipped_not_editable`, `dry_run_failures`, every expired licence, `unparsed_validity` (dates that could not be understood), and `unknown_validity`: say that the validity is unknown, give the reason and suggest adding the date. Reasons: `empty` or `not_available` (no date in the write or on the element), `erased` (this write empties the date), `other_certificate` (the element keeps the date of its old certificate number, shown in `element_cert_no`).
6. Expired licences: stop and ask. Only on the user's explicit approval pass `allow_expired=true`.
7. After confirmation: `apply_green_material_write(port, plan_token)`; add `allow_expired=true` only with the approval from step 6. Apply takes only `port` and `plan_token` (plus `allow_expired=true` when approved); to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
8. If apply refuses because fields changed or could not be read, nothing was written: relay the elements, fields and both values, then preview again and get a new confirmation.
9. Report `success`, failures, mismatches and `written_with_expired_licence`. When `note` gives a number of times to press Undo, relay it (every 500 values are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Never

- Repeat a refused write without showing the user what changed since the preview.
- Write an expired licence without explicit approval in this conversation.
- Invent certificate data; every value comes from the user or their data source.

## Change check before write

Live-tested on Archicad 28, except for failed reads: apply reads the fields to write again and refuses the whole batch when one of them differs from the preview (read `domain/green-material-properties-archicad.md` section 不蓋掉預覽後的變更 when a change or failed read is reported). A change made in the short time between that read and the end of the write is not noticed.
