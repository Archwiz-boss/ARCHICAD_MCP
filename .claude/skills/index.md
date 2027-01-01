---
okf_version: "0.3"
title: Archwiz Bridge skills
description: AI workflow skills that drive the Archwiz Bridge tools in Archicad 25–29; each skill follows a domain entry for its method.
license: MIT
---

# Setup

* [archicad-connect](archicad-connect/SKILL.md) - Find running Archicad instances, check versions, pick the port

# Query

* [element-query](element-query/SKILL.md) - Three-stage element query with GUID-backed tables
* [floor-level-ordering](floor-level-ordering/SKILL.md) - Story name parsing and report order

# Write

* [zone-numbering](zone-numbering/SKILL.md) - Renumber zones with dry-run preview, confirmation and read-back
* [batch-room-height](batch-room-height/SKILL.md) - Zone heights by keyword rules with preview and read-back
* [text-note-batch](text-note-batch/SKILL.md) - Replace or move Text elements in the model or on named layouts and worksheets, with preview and read-back

# Checks and visualisation

* [wall-orientation-check](wall-orientation-check/SKILL.md) - Interior/exterior wall candidates from zone boundaries
* [element-coloring](element-coloring/SKILL.md) - Temporary highlight by property value
* [model-consistency-checks](model-consistency-checks/SKILL.md) - Duplicate marks and zone area definitions
* [detect-clashes](detect-clashes/SKILL.md) - Collisions between two groups of elements, ordered by severity

# Regulatory review data

* [building-compliance](building-compliance/SKILL.md) - Daylight ratios and preliminary floor area, pending data
* [smoke-exhaust](smoke-exhaust/SKILL.md) - Opening area inside a band below the zone top
* [parking-check](parking-check/SKILL.md) - Parking space counts and minimum sizes
* [fire-safety-check](fire-safety-check/SKILL.md) - Fire-rating colour review and exterior openings

# Reviews

* [smoke-detector-check](smoke-detector-check/SKILL.md) - Detector counts and spacing per zone, pending data
* [tall-partition-index](tall-partition-index/SKILL.md) - Walls above a height threshold and their zones
* [finish-schedule-governance](finish-schedule-governance/SKILL.md) - Finish code audit and guarded remap
* [qa-review](qa-review/SKILL.md) - Quick pre-issue check by default, general or detailed on request

# Attributes and library

* [family-inventory-cleanup](family-inventory-cleanup/SKILL.md) - Placed and unused library parts and attributes
* [batch-material](batch-material/SKILL.md) - Building material list and white-model guidance
* [mep-settings-curation](mep-settings-curation/SKILL.md) - MEP preference table sizes

# Structure and setting out

* [beam-slab-alignment](beam-slab-alignment/SKILL.md) - Beam tops to structural slab tops or undersides, with calibration
* [ifc-structural-sync](ifc-structural-sync/SKILL.md) - Structural IFC type review and non-native candidates
* [cad-floor-grid-align](cad-floor-grid-align/SKILL.md) - Read grids and create an orthogonal grid

# Green materials

* [GM_query](GM_query/SKILL.md) - Green material data by certificate with validity
* [GM_inject](GM_inject/SKILL.md) - Guarded green material write with expired-licence block

# Geometry and paths

* [curtain-wall](curtain-wall/SKILL.md) - Panel class pattern on a curtain wall
* [facade-generation](facade-generation/SKILL.md) - Box panel grid on a wall face
* [walking-egress-review](walking-egress-review/SKILL.md) - Grid-path walking distance to exits, pending data
* [height-ratio-review](height-ratio-review/SKILL.md) - Front roads, 3.6 slope lines and road shadow of a site, with drawings on request, no verdict

# Official JSON API reads

* [project-standards-review](project-standards-review/SKILL.md) - Profile picture, attribute folder tree, classification tree
* [zone-contents](zone-contents/SKILL.md) - Elements per zone counted by type

# General writes

* [guarded-batch-write](guarded-batch-write/SKILL.md) - Trial-run, confirm and apply a batch of Tapir write commands

# Visibility, tables and import

* [view-category-visibility](view-category-visibility/SKILL.md) - Hide or show layers by keyword
* [excel-to-legend](excel-to-legend/SKILL.md) - Table drawn into a new worksheet
* [dwg-column-import](dwg-column-import/SKILL.md) - Columns from a DXF layer
* [dwg-beam-import](dwg-beam-import/SKILL.md) - Beams from a DXF layer
* [excel-workbook-update](excel-workbook-update/SKILL.md) - Write takeoff results into an existing workbook

# Sheets and documentation

* [sheet-management](sheet-management/SKILL.md) - Layout Book inventory, sheet number checks, view lists
* [viewport-arrangement](viewport-arrangement/SKILL.md) - Place views on a layout in a grid with overlap check
* [wall-section-batch](wall-section-batch/SKILL.md) - Sections per wall or per opening with name checks
* [auto-dimension](auto-dimension/SKILL.md) - Associative wall-thickness dimensions, and clear width and depth of rooms

# Takeoff

* [quantity-takeoff](quantity-takeoff/SKILL.md) - Zone-based baseboard, wall finish, room table and volume
* [partition-takeoff](partition-takeoff/SKILL.md) - Partition wall length, area and hosted opening deductions
* [scaffold-takeoff](scaffold-takeoff/SKILL.md) - Indoor scaffolding by zone class
* [threshold-opening-takeoff](threshold-opening-takeoff/SKILL.md) - Door and window counts by the zones on their two sides
