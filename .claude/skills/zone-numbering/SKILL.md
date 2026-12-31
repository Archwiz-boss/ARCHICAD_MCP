---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-zone-numbering
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/zone-numbering.md
    title: "Archwiz Bridge domain/zone-numbering.md"
name: zone-numbering
description: Renumbers one story's Archicad Zones top-down, left to right. Writes after preview and confirmation. 觸發條件：房間編號、區域編號、重新排序、B1F 從 B134 開始、renumber zones、room numbering、renumber 1F from 101。
---

# Zone numbering (Archicad)

Method: `domain/zone-numbering.md`. Read it first; it defines the two mandatory write gates.

## Steps

1. `archicad-connect` → `port`. Confirm the story with `get_stories` if the name is unusual.
2. `preview_zone_numbering(port, story, start_number)`; default `y_tolerance_m` is 3. For another number property than the built-in one, pass `number_property`; old numbers and conflicts are read from it.
3. Show the user: resolved story, count, number range, the ordered list (name, old → new), `skipped` with reasons, `conflicts`, `number_read` (zones with an undefined number), `number_unreadable`, `dry_run_failures`.
4. If `conflicts`, `number_unreadable` or `dry_run_failures` are non-empty, stop and ask how to resolve. Do not apply.
5. Ask for explicit confirmation. State that the batch write is not atomic and can be undone in Archicad. After apply: when `note` gives a number of times to press Undo, relay it (every 500 zones are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).
6. After confirmation only: `apply_zone_numbering(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
7. Report `success`. If false, list `write_failed` and `read_back_mismatch` element by element. Never claim success from the call returning.

## Never

- Apply without a preview the user saw in this conversation.
- Retry apply with a new preview silently after a token mismatch; show the new preview first.
