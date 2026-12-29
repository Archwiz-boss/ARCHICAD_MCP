---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-green-material-properties-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/green-material-properties-archicad.md
    title: "Archwiz Bridge domain/green-material-properties-archicad.md"
name: GM_inject
description: Writes green material data (certified flag, ratios, Mat1-Mat6 slot fields per GM schema v5) to chosen Archicad elements as custom properties, with a Tapir dry-run preview, an expired-licence block that needs the user's explicit approval, confirmation and read-back. Use for 寫入綠建材, 綠建材標註, GM inject, green material write.
---

# Green material write (Archicad)

Method: `domain/green-material-properties-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `check_green_material_schema(port)` must be complete for the fields to write.
2. Select the target elements with the user (e.g. `find_elements` for one wall build-up) and collect the data per slot.
3. If the data comes from a TABC snapshot, report the snapshot date first; older than 30 days, suggest updating it.
4. `preview_green_material_write(port, element_guids, certified, recycled_ratio, acoustic_nrc, slots)`.
5. If `plan_token` is null, show `unreadable_fields` and stop: `not_available` means the property does not exist for that element, `read_failed` means Archicad did not give the value. Otherwise show fields and values, `skipped_not_editable`, `dry_run_failures`, and every expired licence.
6. Expired licences: stop and ask. Only on the user's explicit approval pass `allow_expired=true`.
7. After confirmation: `apply_green_material_write(...)` with the same arguments plus `plan_token`.
8. If apply refuses because fields changed or could not be read, nothing was written: relay the elements, fields and both values, then preview again and get a new confirmation.
9. Report `success`, failures, mismatches and `written_with_expired_licence`. When `note` gives a number of times to press Undo, relay it: every 500 values are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.

## Never

- Repeat a refused write without showing the user what changed since the preview.
- Write an expired licence without explicit approval in this conversation.
- Invent certificate data; every value comes from the user or their data source.

## Single-use preview (live-tested on Archicad 28; the report of an interrupted write has offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview; a different setting at apply is refused before writing. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

Live-tested on Archicad 28, except for failed reads: apply reads the fields to write again and refuses the whole batch when one of them differs from the preview. A change made in the short time between that read and the end of the write is not noticed.
