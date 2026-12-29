---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: domain-zone-contents-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/zone-contents-archicad.md
    title: "Archwiz Bridge domain/zone-contents-archicad.md"
name: zone-contents
description: Lists what each Archicad zone of one story contains or is bounded by, counted by element type (furniture, lamps, doors, walls), with distinct totals. Read-only, works on Archicad 25 too. Use for 房間內容, 房間家具, 每個房間有幾個, 燈具數量, zone contents, furniture per room.
---

# Zone contents (Archicad)

Method: `domain/zone-contents-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `get_stories` when the story name is unclear.
2. `get_zone_contents(port, story, element_types)`; ask which types matter (`Object`, `Lamp`, `Door`, ...).
3. Present one row per zone, then `distinct_elements` as the totals. List `failed_zones` and `unreadable_zones` if any.
4. For GUIDs (to highlight or query further) call again with `include_guids=True`.

## Never

- Add up per-zone counts; bounding elements belong to several zones.
- Report a failed zone as empty.
