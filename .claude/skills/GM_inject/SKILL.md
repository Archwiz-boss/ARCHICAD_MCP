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
2. Ask for the expected filing date first and use it as `as_of`. When unknown, use today and say so. Select the target elements and assign wall materials in finish, substrate, then structure order. Tell the user which test fields cannot fit if the third material has TVOC, formaldehyde or other test data.
3. If the data comes from a TABC snapshot, report the snapshot date first; older than 30 days, suggest updating it.
4. Call `preview_green_material_write` with the selected GUIDs, slot data and `as_of`. Give `ValidUntil` when known. A replacement certificate clears omitted old values in that element's slot, including its validity date.
5. Before asking for confirmation, show the first 60 fields and old values in `cleared_fields`, the total and omitted counts, `cleared_by_field` (elements per slot and field), and `replacements_by_old_cert_no` (unique elements per old certificate). For `similar_certificate_numbers`, ask if they refer to the same certificate and report any expired old dates. Report skipped elements, dry-run failures and validity warnings. If `plan_token` is null, explain the reported issues and stop. Report each `unknown_validity` reason and suggest adding the date.
6. For expired licences, ask which earlier filing stage included the document while valid, record the answer, and obtain explicit approval before passing `allow_expired=true`. For each `unparsed_validity` group, show the slot, certificate, original date text, source, element count and omitted GUID count. Ask the user to check the certificate and explicitly approve each group. Never supply approvals on the user's behalf. If the date is corrected, preview again.
7. After confirmation: apply with `port`, `plan_token` and the approvals granted by the user. Pass approved row IDs as `approved_unparsed_validity`. A settings change calls for a new preview and confirmation. For a refusal or interruption, follow 單次預覽與套用規則 and 寫入中斷與結果不明 in `domain/write-preview-archicad.md`.
8. If apply refuses because fields changed or could not be read, nothing was written: relay the elements, fields and both values, then preview again and get a new confirmation.
9. Report `success`, failures, mismatches, `written_with_expired_licence` and `written_with_unparsed_validity`. Relay the undo instructions and warnings in `note` (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Never

- Repeat a refused write without showing the user what changed since the preview.
- Write an expired licence without explicit approval in this conversation.
- Invent certificate data; every value comes from the user or their data source.

## Change check before write

Apply rereads fields to write or clear and refuses the write if a value changed after preview. The clearance and new validity behaviour have offline tests. For reported changes or failed reads, follow 不蓋掉預覽後的變更 in `domain/green-material-properties-archicad.md`.
