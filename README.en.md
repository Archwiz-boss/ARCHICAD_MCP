<p align="center">
  <a href="https://mcp.archwiz.net/en/"><img src="docs/img/readme/banner-en.png" alt="Archwiz Bridge: Bring AI into Archicad workflows. The right panel previews renumbering 1F rooms starting from 101 with fictional data." width="100%"></a>
</p>

<p align="center">
  <a href="https://mcp.archwiz.net/en/"><img src="docs/img/readme/btn-site-en.svg" alt="Knowledge Site" height="44"></a>
  <a href="#installation"><img src="docs/img/readme/btn-install-en.svg" alt="Installation" height="44"></a>
  <a href="#available-tools"><img src="docs/img/readme/btn-tools-en.svg" alt="Tools" height="44"></a>
  <a href="docs/version-support.md"><img src="docs/img/readme/btn-versions-en.svg" alt="Versions" height="44"></a>
  <a href="README.md"><img src="docs/img/readme/btn-readme-zh.svg" alt="閱讀繁體中文 README" height="44"></a>
</p>

<p align="center">
  <a href="https://github.com/Archwiz-boss/ARCHICAD_MCP/actions/workflows/ci.yml"><img src="https://github.com/Archwiz-boss/ARCHICAD_MCP/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status" height="24"></a>
  <a href="CHANGELOG.md"><img src="docs/img/readme/badge-version-en.svg" alt="Current version" height="24"></a>
  <a href="docs/version-support.md"><img src="docs/img/readme/badge-archicad.svg" alt="Supported Archicad versions" height="24"></a>
  <a href="docs/version-support.md"><img src="docs/img/readme/badge-live-28-en.svg" alt="Tools passed live testing on Archicad 28" height="24"></a>
  <a href="https://github.com/ENZYME-APD/tapir-archicad-automation"><img src="docs/img/readme/badge-tapir-en.svg" alt="Minimum Tapir version" height="24"></a>
  <a href="LICENSE"><img src="docs/img/readme/badge-license-en.svg" alt="License" height="24"></a>
</p>

# Archwiz Bridge

Archwiz Bridge is an open-source Model Context Protocol (MCP) server for use with Graphisoft® Archicad® software. It lets AI carry out architectural workflows in Archicad and is the Archicad counterpart of [BIM_MCP_study](https://github.com/shuotao/REVIT_MCP_study). It gives AI clients a way to follow architects' working methods through domain SOPs, skills, and named tools.

> **Status (0.20.0)** — All workflow batches are complete. The three batches covered 6, 15, and 20 workflows respectively, including evaluation items in the third batch. On Archicad 28 for Windows, 27 of 81 tools passed live testing, 8 ran with output values still to be checked, and 46 need retesting. The 46 are: the height ratio check (`check_height_ratio`, new, tested offline only), the height ratio drawings (`preview_height_ratio_drawings` and `apply_height_ratio_drawings`, new tools, tested offline only), the green material query (date parsing changed and has only been tested offline), the interior and exterior wall check (`check_wall_orientation`), which now treats balcony and terrace zones as outdoors and lists partly exterior walls, tested offline only since; the issue readiness check (`check_issue_readiness`), a new tool, tested offline only; the tall wall index (`find_tall_walls`), whose zone exclusion changed, tested offline only since; the wall takeoff (`get_wall_takeoff`), which now lists walls above the adjacent Zone tops and deducts hosted openings of other stories, tested offline only since; the zone takeoff (`get_zone_takeoff`), which now takes clear heights, tested offline only since; the exterior opening tool (`get_exterior_openings_by_zone`), which can now apply the natural smoke exhaust factors by operation type, tested offline only since; the worksheet table (preview and apply), whose texts came out one row low live and are now placed with an explicit anchor, tested offline only since; the two batch write tools (`preview_command_batch` and `apply_command_batch`), whose live case stopped before apply because of a comparison fault in the test script, after apply and the new element story rule had changed; the walking distance (`check_walking_distance`), whose live case has a single door and so does not exercise the blocking of undesignated exterior doors; the three finish code tools (`check_finish_codes`, `preview_finish_code_remap` and `apply_finish_code_remap`), whose splitting of codes joined with `+` or written with a space and whose renaming changed, tested offline only since; the two grid creation tools (`preview_create_grids` and `apply_create_grids`), whose default letters now skip I and O and go on as AA after Z, tested offline only since; the duplicate mark check (`check_duplicate_marks`), whose mark normalisation changed and which now counts, by default, only a mark shared by different types, tested offline only since; Zone renumbering (preview and apply), which read the built-in number when a custom number property was chosen and now reads the property it writes, tested offline only since; the green material write (preview and apply), which let an expired licence through when the write had no date or a past `as_of`, tested offline only since the fix; the text edits (preview and apply), which without a story worked on the window in front, possibly a layout or worksheet, and now cover model texts only, tested offline only since; the DXF column reader (`read_dxf_columns`), which took open or slanted four-point outlines for rectangular columns and no longer does, tested offline only since; the DXF beam reader and beam creation (`read_dxf_beams`, `preview_create_beams` and `apply_create_beams`), which can now pair double lines, look up beam marks in a size table and give each beam its own section, and beam creation skips beams already at the same place by default, tested offline only since; column creation (`preview_create_columns` and `apply_create_columns`), which now refuses sizes and places that are not finite numbers and skips columns already at the same place by default, tested offline only since; the beam to slab alignment (`preview_beam_slab_alignment` and `apply_beam_slab_alignment`), whose alignment choice, structural slab filter and sampling were rewritten after the live run and are tested offline only; placing views on a layout (`preview_place_views` and `apply_place_views`), whose preview now reads the drawings already on the layout and skips the cells they block, tested offline only since; the wall sections (`preview_wall_sections` and `apply_wall_sections`), now numbered by position in plan, left to right then top to bottom, by default, tested offline only since; the room clear width and depth dimensions (`preview_room_clear_dimensions` and `apply_room_clear_dimensions`), new tools, tested offline only; the facade panels (`preview_facade_panels` and `apply_facade_panels`), which now skip panels already at the same place by default, tested offline only since; the layer visibility tools (`preview_layer_visibility` and `apply_layer_visibility`), whose preview is now bound to the very window in front, tested offline only since; and the parking check (`check_parking_spaces`), whose accessible spaces now have their own minimum length of 6.0 m instead of sharing the 5.5 m of standard spaces, tested offline only since. Applying a write takes only the port and the preview's `plan_token`; apart from the tools listed above for retesting, this passed a live retest with Tapir 3.2.0, one small case per tool, with Undo not tested this time. On composite walls, the wall thickness dimensions (preview and apply) show the core thickness instead of the total. The preview now marks composite walls and gives the expected values, and apply reads the values back; a value that differs or cannot be checked is not reported as success. This passed a retest with Tapir 3.2.0; how values that differ and failed reads are handled is tested offline only. The retest of 2026-12-30 used Tapir 3.2.0; the full tests of other tools mostly used Tapir 3.0.0, with spot checks on 3.2.0. Coverage for Archicad 25, 26, 27, and 29, and for macOS, is limited to offline tests. See the [per-tool test results](docs/version-support.md) (Traditional Chinese).

## Architecture

```text
AI Client (Claude Code / Claude Desktop / Codex / Gemini CLI / VS Code)
  -> stdio
archwiz-bridge (Python, this repository)
  -> multiconn_archicad
  -> Official Archicad JSON API + Tapir Add-On
  -> Archicad 25–29 (Windows / macOS)
```

| Layer | Location | Purpose |
|---|---|---|
| Domain | `domain/*.md` | Architectural SOPs, regulations, and formulas for people and AI, primarily in Traditional Chinese and in OKF v0.3 format |
| Skill | `.claude/skills/*/SKILL.md` | Instructions for AI clients on which tools to call, in what order, and how to verify results |
| Principles | `principles/*.md` | Project principles, skill authoring standards, tool capabilities and limits, session safeguards, QA checklists, and lessons from successful and misleading results |
| Tool | `src/archicad_study_mcp/tools/` | Named MCP tools with access levels declared in `tools/registry.py` |

[tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) exposes general-purpose Tapir commands for AI clients to choose from. Archwiz Bridge sits at the workflow layer, with each tool supporting a specific architectural task. Both servers can run in the same MCP client.

## Installation

### Quickest way: Let an AI Agent install it for you

If you use an AI agent with shell and file access (Claude Code, Codex, Cursor, Gemini CLI, etc.), paste the prompt below to have it clone this repository, install Tapir Add-On, and configure the MCP server:

```text
Please install and set up https://github.com/Archwiz-boss/ARCHICAD_MCP.git for me:
1. Clone this repository locally and sync the Python environment (`uv sync`).
2. Check which Archicad versions (25–29) are installed on my machine, then download and install Tapir Add-On 3.0.0+.
3. Configure the `archwiz-bridge` MCP server in my active AI client, pointing to the cloned local repository.
4. Walk me through the first connection check (`list_archicad_instances`).
Follow `docs/install.md` in that repository, and pause to ask me whenever admin privileges, installer dialogs, or restarting Archicad / the client are needed.
```

> **Note for AI Agents**: See [docs/install.md](docs/install.md) for the complete setup checklist, Tapir installer options, per-client configuration paths, and verification steps.

### Manual setup: Clone this repository (Recommended)

Requirements: Archicad 25–29 (with a project open), [Tapir Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation/releases) 3.0.0+, [Git](https://git-scm.com/), and [uv](https://docs.astral.sh/uv/getting-started/installation/).

Cloning the full repository gives your AI agent access to all 56 `domain/` SOPs, 45 `.claude/skills/`, `principles/`, and the built-in `.mcp.json` (not just the MCP tools):

```bash
git clone https://github.com/Archwiz-boss/ARCHICAD_MCP.git
cd ARCHICAD_MCP
uv sync
```

- **Claude Code**: Open the cloned `ARCHICAD_MCP` folder directly to use the built-in `.mcp.json`. It keeps the `archicad-study` key so existing tool allowlists stay valid.
- **Claude Desktop / other MCP clients**: Add the entry below to `mcpServers`, replacing `<repo>` with the absolute path to your cloned folder:

```json
{
  "mcpServers": {
    "archwiz-bridge": {
      "command": "uv",
      "args": ["--directory", "<repo>", "run", "archwiz-bridge"]
    }
  }
}
```

### Run without cloning (`uvx`, MCP tools only)

If you want to try the 81 MCP tools without cloning the repository (without local `domain/` guides or `.claude/skills/`), use `uvx`. Git and uv are still required. `--with ezdxf` is for the three DXF reading tools; drop it if you do not need them:

```json
{
  "mcpServers": {
    "archwiz-bridge": {
      "command": "uvx",
      "args": ["--with", "ezdxf", "--from", "git+https://github.com/Archwiz-boss/ARCHICAD_MCP", "archwiz-bridge"]
    }
  }
}
```

Existing users do not need to change anything: the old command `archicad-study-mcp` and the `archicad-study` key keep working. See [upgrading from the old name](docs/install.md#從舊名稱升級) (Traditional Chinese).

With Archicad open, ask your AI client “List the Archicad projects that are currently open.”

The [installation guide](docs/install.md) ([web version](https://mcp.archwiz.net/install.html), Traditional Chinese) covers the Tapir installer, client configuration file locations, macOS setup, optional DXF dependencies, and troubleshooting. If you are coming from Revit, see the [Archicad terminology and data mapping](domain/archicad-terminology-map.md) (Traditional Chinese) or jump to the [Archicad English–Chinese terminology table](#archicad-terminology) below.

## Available tools

| Tool | Access | Purpose | Skill |
|---|---|---|---|
| `list_archicad_instances` | read | List running Archicad instances, Archicad and Tapir versions, project names, and support status | `archicad-connect` |
| `get_version_support` | read | Show supported Archicad versions, the minimum Tapir version, and verification progress by version | `archicad-connect` |
| `list_properties` | read | Find property definitions by keyword | `element-query` |
| `find_elements` | read | List element GUIDs by type, filter, story, or selection | `element-query` |
| `get_element_table` | read | Read element property values in SI units and retain errors for individual cells | `element-query` |
| `get_stories` | read | List stories, parse story names, and provide report ordering | `floor-level-ordering` |
| `preview_zone_numbering` | read | Preview Zone renumbering using Tapir's `dryRun` | `zone-numbering` |
| `apply_zone_numbering` | **write** | Apply confirmed Zone numbers, checking and reading back each change | `zone-numbering` |
| `check_wall_orientation` | read | Classify walls as interior, exterior or partly exterior candidates from Zone boundaries; balcony and terrace zones count as outdoors | `wall-orientation-check` |
| `highlight_elements_by_value` | visual | Temporarily highlight elements by property value and return a legend | `element-coloring` |
| `clear_highlight` | visual | Clear element highlights | `element-coloring` |
| `check_duplicate_marks` | read | Find duplicate door or window marks: by default one mark on different types; optionally one mark on more than one element | `model-consistency-checks` |
| `check_zone_area_definitions` | read | Flag discrepancies between two Zone area definitions | `model-consistency-checks` |
| `check_collisions` | read | Report clashes between two sets of elements, ordered by severity and excluding hotlinks | `detect-clashes` |
| `count_openings_by_zone` | read | Count doors and windows by their adjacent Zones, with exclusions and grouping | `threshold-opening-takeoff` |
| `get_zone_takeoff` | read | Read each Zone's area, perimeter, height, bounding walls, doors, and windows to calculate skirting, wall finishes, and volume | `quantity-takeoff`, `scaffold-takeoff` |
| `get_wall_takeoff` | read | Report each wall's length, area, and deductions for hosted doors and windows, with property filters and grouping | `partition-takeoff` |
| `get_exterior_openings_by_zone` | read | Report exterior doors and windows, opening ratios, upper height-band areas and, on request, smoke exhaust effective areas by operation type per Zone (pending verification) | `building-compliance`, `smoke-exhaust`, `fire-safety-check` |
| `check_parking_spaces` | read | Count parking spaces by category and flag spaces below the specified dimensions (pending verification) | `parking-check` |
| `preview_zone_heights` | read | Calculate proposed Zone height changes from keyword rules without changing the model | `batch-room-height` |
| `apply_zone_heights` | **write** | Apply confirmed Zone heights, checking and reading back each change | `batch-room-height` |
| `preview_text_edits` | read | Preview text replacement and movement while preserving AutoText content; Layouts and Worksheets have to be named one by one (needs Tapir 3.2.0 or later, offline-tested only) | `text-note-batch` |
| `apply_text_edits` | **write** | Apply confirmed text edits and read back the text and positions, on Layouts and Worksheets also the formatting | `text-note-batch` |
| `get_layout_book` | read | List Layout Book subsets, Layouts, and Master Layouts, and flag duplicate or missing Layout IDs | `sheet-management` |
| `list_views` | read | List saved views from the View Map or viewpoints from the Project Map | `sheet-management`, `viewport-arrangement` |
| `preview_place_views` | read | Preview placing views in a grid on a Layout, skipping cells blocked by existing Drawings | `viewport-arrangement` |
| `apply_place_views` | **write** | Create Drawings from the confirmed preview, read back placements, and check for overlaps with new and existing Drawings | `viewport-arrangement` |
| `preview_wall_sections` | read | Preview parallel or perpendicular sections through walls with openings, including section names, numbered left to right, then top to bottom | `wall-section-batch` |
| `apply_wall_sections` | **write** | Create confirmed sections and verify them in the Project Map | `wall-section-batch` |
| `preview_wall_thickness_dimensions` | read | Preview locations for wall thickness dimensions on straight walls | `auto-dimension` |
| `apply_wall_thickness_dimensions` | **write** | Create and read back the confirmed wall thickness dimensions | `auto-dimension` |
| `preview_room_clear_dimensions` | read | Preview the clear size of each Zone in two directions, the walls or columns at both ends, and what is not dimensioned and why | `auto-dimension` |
| `apply_room_clear_dimensions` | **write** | Create the confirmed room dimensions and read back values and ends | `auto-dimension` |
| `check_detectors_by_zone` | read | Report smoke detector counts, estimated coverage, and distances to Zone boundaries and air outlets (pending verification) | `smoke-detector-check` |
| `find_tall_walls` | read | Find walls above a height threshold, with keyword filters, Zone exclusions, and adjacent Zone information | `tall-partition-index` |
| `check_finish_codes` | read | Check finish codes in Zone properties for sequence gaps, usage counts, invalid formats, and missing values | `finish-schedule-governance` |
| `preview_finish_code_remap` | read | Preview finish code remapping using Tapir's `dryRun` | `finish-schedule-governance` |
| `apply_finish_code_remap` | **write** | Apply and read back confirmed finish code changes | `finish-schedule-governance` |
| `get_model_summary` | read | Summarize element counts by type, story, and layer | `qa-review` |
| `check_issue_readiness` | read | Before issuing: zones without a name or number, and views on no layout | `qa-review`, `sheet-management` |
| `get_library_part_usage` | read | List placed library parts and their counts, plus loaded library parts that are unused | `family-inventory-cleanup` |
| `get_unused_attributes` | read | Report total and used counts by attribute type, along with unused attributes | `family-inventory-cleanup` |
| `list_building_materials` | read | List Building Material indexes and IDs, Cut Fills, Surfaces, Intersection Priorities, and Physical Properties | `batch-material` |
| `get_mep_preference_tables` | read | List MEP size preference tables and flag duplicate or invalid rows | `mep-settings-curation` |
| `preview_beam_slab_alignment` | read | Preview existing and proposed elevations for aligning beam tops with the top or underside of structural slabs, with the slab filter result and the beams the user has to decide on | `beam-slab-alignment` |
| `apply_beam_slab_alignment` | **write** | Apply and read back confirmed beam elevation changes | `beam-slab-alignment` |
| `find_ifc_structural_candidates` | read | Map Archicad element tools to structural IFC types and flag candidates modeled using non-native tools | `ifc-structural-sync` |
| `get_grids` | read | Read grid line positions, angles, and lengths | `cad-floor-grid-align` |
| `preview_create_grids` | read | Preview an orthogonal grid from the specified spans | `cad-floor-grid-align` |
| `apply_create_grids` | **write** | Create and read back the confirmed grid lines | `cad-floor-grid-align` |
| `check_green_material_schema` | read | Check whether all 64 `GreenMaterial_*` properties are present | `GM_query`, `GM_inject` |
| `get_green_material_info` | read | Report green building material information on elements, grouped by certificate number with validity dates | `GM_query` |
| `preview_green_material_write` | read | Preview green building material property changes using Tapir's `dryRun` and flag expired labels | `GM_inject` |
| `apply_green_material_write` | **write** | Apply and read back confirmed changes. Expired labels require explicit approval | `GM_inject` |
| `get_curtain_wall_panels` | read | Read curtain wall panel classes and panel grids | `curtain-wall` |
| `preview_curtain_panel_pattern` | read | Preview panel class assignments based on a repeating pattern | `curtain-wall` |
| `apply_curtain_panel_pattern` | **write** | Apply and read back confirmed panel class changes in the curtain wall pattern | `curtain-wall` |
| `preview_facade_panels` | read | Preview an array of facade panels on a wall (needs Tapir 3.2.0 or later) | `facade-generation` |
| `apply_facade_panels` | **write** | Create the confirmed facade panels | `facade-generation` |
| `check_walking_distance` | read | Estimate the walking distance from each Zone to designated exits using the shortest path on a grid, optionally with the repeated walking distance to two stairs (pending verification) | `walking-egress-review` |
| `check_height_ratio` | read | Front-road zones, 3.6 slope lines, road shadow area and the chosen 1.5 rule for a site in Taiwan, for the architect to judge (offline tests only) | `height-ratio-review` |
| `preview_height_ratio_drawings` | read | Preview drawing the height ratio review, a shadow plan and one slope section per road, into a new Worksheet (offline tests only) | `height-ratio-review` |
| `apply_height_ratio_drawings` | **write** | Create the confirmed height ratio Worksheet and read its fills, lines and texts back (offline tests only) | `height-ratio-review` |
| `list_layers` | read | List layers and their hidden, locked, and wireframe states | `view-category-visibility` |
| `preview_layer_visibility` | read | Preview showing or hiding layers by keyword | `view-category-visibility` |
| `apply_layer_visibility` | **write** | Apply and read back confirmed layer visibility changes | `view-category-visibility` |
| `preview_table_worksheet` | read | Preview drawing a table on a new Worksheet | `excel-to-legend` |
| `apply_table_worksheet` | **write** | Create the confirmed Worksheet table | `excel-to-legend` |
| `read_dxf_layers` | read | Read layers, entity counts, and units from a local DXF file | `dwg-column-import`, `dwg-beam-import` |
| `read_dxf_columns` | read | Read column outlines, dimensions, rotations, and IDs from a DXF layer | `dwg-column-import` |
| `read_dxf_beams` | read | Read beam centerlines from a DXF layer; double lines can be paired into centerline and width, and beam marks looked up in a size table | `dwg-beam-import` |
| `preview_create_columns` | read | Preview column creation | `dwg-column-import` |
| `apply_create_columns` | **write** | Create confirmed columns and read back profiles, heights, and positions | `dwg-column-import` |
| `preview_create_beams` | read | Preview beam creation with the size and count of each beam mark | `dwg-beam-import` |
| `apply_create_beams` | **write** | Create confirmed beams and read back profiles and centerlines | `dwg-beam-import` |
| `preview_command_batch` | visual | Execute and undo a batch in Archicad, then report old values, new values, and command responses | `guarded-batch-write` |
| `apply_command_batch` | **write** | Apply and read back a confirmed batch in a single undo step. Deletions require explicit approval | `guarded-batch-write` |
| `get_profile_preview` | read | Retrieve a cross-section preview of a Complex Profile through the official API | `project-standards-review` |
| `get_attribute_folders` | read | Report the project attribute folder tree, empty folders, and unfiled attribute counts through the official API (Archicad 27 or later) | `project-standards-review` |
| `get_classification_tree` | read | List classification system items and paths, and check for duplicate IDs through the official API | `project-standards-review` |
| `get_zone_contents` | read | Count related elements by type for each Zone through the official API, including on Archicad 25 | `zone-contents` |

Write tools require a preview and user confirmation before applying changes. Tools that list elements by story or type require the Floor Plan or 3D window to be active in Archicad. See [version support](docs/version-support.md) (Traditional Chinese) for live test results.

## Archicad terminology

| Archicad English | Traditional Chinese | Usage in this repository |
|---|---|---|
| Zone | 區域 | The Zone element. Workflow descriptions may refer to the room or space it represents. |
| Story | 樓層 | A model level. |
| Project Map | 專案映射 | 專案對應表 in the Chinese README. Contains model viewpoints (視點). |
| View Map | 視圖映射 | 視圖對應表 in the Chinese README. Contains saved views (視圖). |
| Layout Book | 圖冊 | Organizes Layouts, subsets, and Master Layouts. |
| Layout | 佈圖 | A sheet, called 圖紙 in the Chinese README. |
| Master Layout | 樣板佈圖／主佈圖 | 母圖 in the Chinese README. Defines the sheet format and shared content. |
| Drawing | 圖形 | A placed drawing on a Layout, called 圖面 in the Chinese README. |
| Worksheet | 工作圖 | A 2D workspace used by the Worksheet table tools. |
| Property | 屬性 | An element-level value, such as a finish code on a Zone. |
| Attribute | 元素屬性 | A project-level resource, such as a Layer, Fill, Surface, or Building Material. |
| Curtain Wall | 帷幕牆 | Panel Class (面板類別) refers to the class assigned to a panel in the Curtain Wall pattern. |

See Graphisoft's [English Archicad Help](https://help.graphisoft.com/AC/28/INT/index.htm) and [Traditional Chinese Archicad Help](https://help.graphisoft.com/AC/28/TAI/index.htm) for interface terminology. The [project terminology guide](domain/archicad-terminology-map.md) (Traditional Chinese) explains the data model and maps common Revit terms to Archicad.

## Taiwan architecture knowledge bases

This repository's `domain/` directory describes how to carry out workflows in Archicad. These open knowledge bases cover Taiwanese regulations, building permits, and materials in practice.

- [HJPLUS Taiwan Architect Knowledge Base](https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/) ([GitHub](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB)) covers building regulations, permits, green building materials, construction, and consulting practices. The content is licensed under CC BY-SA 4.0 and is referenced here by link.
- [BIM_MCP_study domain guides](https://github.com/shuotao/REVIT_MCP_study/tree/main/domain) describe the Revit workflows that served as the starting point for most workflows in this repository.

Start building code reviews at the [Taiwan building code lookup guide](domain/building-code-lookup-tw.md) (Traditional Chinese). Regulatory content is marked as pending verification. Check the current provisions before using it.

## Knowledge site

The [knowledge site](https://mcp.archwiz.net/en/) (with an English home page and a switch to Traditional Chinese) is built from this repository. `scripts/gen_site.py` generates the pages under `docs/` from domain guides, skills, principles, `docs/*.md` guides, registered server tools, the version matrix, and the changelog. Each source document has its own page, styled after architectural drawings to match archwiz.net.

- After editing site source content, run `python scripts/gen_site.py` to preview the pages locally. The pages are not committed; the publishing workflow regenerates them when changes reach main. CI checks that the site builds completely and that links and images resolve.
- A separate product: [Archwiz Platform introduction](https://mcp.archwiz.net/platform.html) (Traditional Chinese).
- When changes are pushed to `main`, `.github/workflows/pages.yml` rebuilds and publishes the site at [mcp.archwiz.net](https://mcp.archwiz.net/).

## Development

```bash
uv run --with pytest --with pyyaml --with markdown==3.7 pytest -q
uv run --with pyyaml python scripts/validate_okf.py
uv run --with pyyaml --with markdown==3.7 python scripts/gen_site.py --check
python3 scripts/check_public_safety.py
```

See [CLAUDE.md](CLAUDE.md) for project rules for AI contributors, the [skill mapping](docs/skill-mapping.md) (Traditional Chinese) for how the 70 BIM_MCP_study skills map to Archicad workflows and batches, and the [upstream contribution guide](docs/contributing-upstream.md) (Traditional Chinese) for contributing Archicad work back to BIM_MCP_study.

## Acknowledgments

- [BIM_MCP_study](https://github.com/shuotao/REVIT_MCP_study) provided the working methods and the three-layer architecture. Of the 57 domain guides, 53 list the corresponding upstream files in their `sources` field; the other 4 were added by this project.
- The [Tapir Archicad Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation) and [multiconn_archicad](https://github.com/SzamosiMate/multiconn_archicad) are MIT-licensed dependencies for connecting to Archicad. Their source code lives upstream.
- The [HJPLUS Taiwan Architect Knowledge Base](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB) provides further reading on Taiwanese architecture practice under CC BY-SA 4.0.
- [Third-party notices](THIRD_PARTY_NOTICES.md): what comes from upstream and the license each project states.

## Privacy and security

- [Privacy notice](docs/privacy.md#privacy-notice): the server does not collect or send usage data. Model data goes to the AI client and model you choose.
- [Security policy](SECURITY.md): report vulnerabilities privately through GitHub.

## Trademarks

Graphisoft and Archicad are registered trademarks of Graphisoft SE. Other names may be trademarks of their respective owners.

Archwiz Bridge is an independent open-source project for use with Archicad software. It is not affiliated with, authorized, sponsored, endorsed or otherwise approved by Graphisoft SE. Tapir, Revit and the names of AI clients are used only to describe origin and compatibility and do not imply affiliation, sponsorship or endorsement.

## License

[MIT](LICENSE)
