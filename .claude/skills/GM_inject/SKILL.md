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

Method: `domain/green-material-properties-archicad.md`. Reply style: `domain/reply-style-archicad.md`. Write safety: `domain/write-preview-archicad.md`.

## Steps

1. `archicad-connect` → `port`; verify the fields to write with `check_green_material_schema`. Propose targets and slots (wall finish, substrate, structure in order) and ask once for missing inputs, including expected filing date. Use it as `as_of`; if unknown, state today's date. Name any third-slot test fields that cannot fit. Report TABC snapshot date, if used; suggest updating it after 30 days.
2. `preview_green_material_write` with target GUIDs, slot data and `as_of`; give `ValidUntil` when known. Summarize location, count, slot, certificate and old → new values (group identical changes). Replacements clear omitted old values, including validity; show the first 60 `cleared_fields` with old values, total and omitted counts, `cleared_by_field` and `replacements_by_old_cert_no`. Report skips, dry-run failures, unreadable or unchecked items, validity warnings, and each `unknown_validity` reason; suggest adding missing dates. Distinguish failed reads from unavailable fields. If old values are missing, check with the read-only tool first; if still unavailable, obtain the missing preview data before seeking consent. Relay `teamwork_warning` when present. With no `plan_token`, explain and stop.
3. Bundle the preview decisions: ask whether `similar_certificate_numbers` are the same certificate and show expired old dates. For expired licences, ask which earlier filing stage included the valid document, record it, and get explicit approval for the affected rows or groups. For each `unparsed_validity` group, show slot, certificate, original date text, source, element count and omitted GUID count; ask the user to check the certificate and explicitly approve that group. Date corrections require a new preview. Get explicit consent to the displayed write.
4. After explicit confirmation of the displayed preview, apply with `port`, single-use `plan_token` and only the user's approvals (`allow_expired=true` for approved expired licences, approved row IDs in `approved_unparsed_validity`). A change needs a fresh preview and consent. If apply refuses on changed or unreadable fields, report the elements, fields and both values; no write occurred. Follow the write safety Domain for refusal or interruption; check the model before retrying an unknown result.
5. Report `success`, failures, read-back mismatches, `written_with_expired_licence` and `written_with_unparsed_validity`. Relay Undo instructions and warnings from `note`. Use certificate data only from the user or their source.

## Reference

`allow_expired` covers the whole plan. Use it only when the user approved every expired row or group. To write a subset, preview that subset and get new consent.

Apply rereads fields to write or clear. See 不蓋掉預覽後的變更 in the method. Clearance and the new validity behaviour have offline tests. Clearance breakdowns count elements per slot and field, and unique elements per old certificate, respectively.
