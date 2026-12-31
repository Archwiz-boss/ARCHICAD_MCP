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

Method: `domain/zone-numbering.md`. Read it first; it defines the two mandatory write gates. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `get_stories` if the story name is unusual. Ask for a missing story or start number, once.
2. `preview_zone_numbering(port, story, start_number)`; default `y_tolerance_m` is 3. For another number property than the built-in one, pass `number_property`; old numbers and conflicts are read from it.
3. Brief preview: story, number property, count, range, old → new of every changing zone (with name if the old number is empty or repeated), `skipped` by reason, `conflicts`, `number_read` (zones with an undefined number), `number_unreadable`, `dry_run_failures`. Other details on 「看明細」.
4. If `conflicts`, `number_unreadable` or `dry_run_failures` are non-empty, stop and ask how to resolve. Do not apply.
5. Ask for explicit confirmation; the write is not atomic (undo in Archicad).
6. After confirmation only: `apply_zone_numbering(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
7. Report `success`. If false, list `write_failed` and `read_back_mismatch` element by element. A returned call is not success. Relay `note`: Undo presses (every 500 zones are one undo step, so one Undo takes back only the last batch) and warnings (`domain/write-preview-archicad.md` 分批寫入與復原).

## Never

- Apply without a preview the user saw in this conversation.
- Retry apply with a new preview silently after a token mismatch; show the new preview first.
