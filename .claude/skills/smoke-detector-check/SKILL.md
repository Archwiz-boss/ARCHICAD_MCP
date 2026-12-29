---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-smoke-detector-check-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/smoke-detector-check-archicad.md
    title: "Archwiz Bridge domain/smoke-detector-check-archicad.md"
name: smoke-detector-check
description: Smoke detector review data per Archicad zone of one story - detectors inside each zone, count required by a user-supplied coverage area, detectors too close to the zone boundary or air outlets - always pending, never a verdict. Read-only. Use for 偵煙探測器, 偵煙設置, 探測器檢討, smoke detector check.
---

# Smoke detector review (Archicad)

Method: `domain/smoke-detector-check-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask the user for the coverage area per detector (from the code for the detector type and ceiling height) and confirm the distance limits; do not assume them.
3. Check the keywords with `find_elements` if detectors or outlets are named unusually.
4. `check_detectors_by_zone(port, story, coverage_area_m2, detector_keywords, outlet_keywords, min_wall_distance_m, min_outlet_distance_m, exclude_zone_keywords)`.
5. Present per zone: area, detectors, required, short_by, and flags; then detectors outside zones.
6. State `not_checked` items and the pending status. Offer `highlight_elements_by_value` to mark zones that are short.

## Never

- Say a zone complies; give data for review only.
