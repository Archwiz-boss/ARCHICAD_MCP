"""Write cases: fixed fixture values, hand-computed expectations and the exact requests an approval allows.

Every expected number follows from the fixture dimensions in OPERATING.md and the formula in `oracle`. Nothing here is
taken from the output of the tool under test, except the requests the height ratio drawings may send: some fifty lines and
texts, worked out here without Archicad and approved as they are; what is expected of them is computed by hand. `state` reads the model directly, before and after the write."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from archicad_study_mcp.tools.height_ratio_drawings import _styles, build_drawings

from .reader import MissingFixture, Reader
from .safety import Approval
from .scenarios import STORY, STORY_2, STORY_3, STORY_4, ZONE

UNDO_ONE = "在 Archicad 按一次復原（Ctrl+Z）。"


@dataclass
class Plan:
    """What one case resolved in the open project."""

    inputs: dict
    state: Callable[[], dict]
    writes: list[Approval]
    targets: Callable[[dict], bool]
    dry_runs: list[Approval] = field(default_factory=list)


@dataclass(frozen=True)
class WriteCase:
    tool: str
    target: str
    preconditions: str
    inputs: dict
    oracle: str
    cleanup: str
    expected: dict  # preview, before, after; apply: fields of the apply answer beyond success and write_failed
    prepare: Callable[[Reader], Plan]
    tolerance: float = 0.000001
    stale: bool = False  # a second preview taken before the write must be refused after it
    story: str = ""  # the story that has to be shown before the preview
    min_tapir: tuple = ()
    case_id: str = ""  # for a second case of the same tool

    @property
    def id(self) -> str:
        return self.case_id or self.tool

    @property
    def preview(self) -> str:
        return "preview_" + self.tool.removeprefix("apply_")

    @property
    def tools(self) -> list[str]:
        return [self.preview, self.tool]


def require(condition, message):
    if not condition:
        raise MissingFixture(message)


def guids(preview, *path, key="guid") -> list:
    rows = preview
    for part in path:
        rows = rows.get(part) or []
    return [row.get(key) for row in rows]


def same_ids(found, expected) -> bool:
    """The same identifiers in the same order. A GUID is the same in any letter case: Archicad gives upper case, some
    previews answer in lower case."""
    def folded(ids):
        return [i.lower() if isinstance(i, str) else i for i in ids]
    return folded(found) == folded(expected)


def xy(x, y) -> dict:
    return {"x": x, "y": y}


def element(guid) -> dict:
    return {"elementId": {"guid": guid}}


def switch_story(index) -> Approval:
    return Approval("ChangeWindow", {"windowType": "FloorPlan", "storyIndex": index})


def straight_wall(read: Reader, element_id: str, story: str, start, end) -> str:
    """A basic straight wall 0.2 m thick and 3 m high exactly where the fixture puts it."""
    guid, row = read.one("Wall", element_id)
    d, index = row["details"], read.story(story)[0]
    got = (d["begCoordinate"]["x"], d["begCoordinate"]["y"], d["endCoordinate"]["x"], d["endCoordinate"]["y"],
           d["begThickness"], d["height"], d.get("bottomOffset") or 0.0)
    want = (*start, *end, 0.2, 3.0, 0.0)
    require(row["floorIndex"] == index and d.get("geometryType", "Straight") == "Straight"
            and all(abs(a - b) <= 0.000001 for a, b in zip(got, want, strict=True)),
            f"{element_id} 的樓層、起訖點、厚度、高度或底部偏移和測試模型不同。")
    return guid


# -- zone heights and texts ------------------------------------------------

def prepare_zone_heights(read: Reader) -> Plan:
    guid, row = read.one("Zone", "MCP-LIVE-ZONE-ID")
    require(row["floorIndex"] == read.story(STORY)[0] and not row["details"].get("relativeTopStory"),
            "Zone 101 的樓層或頂部連結不符合測試模型。")
    return Plan(
        {"story": STORY, "rules": [{"keywords": [ZONE], "height_m": 3.25}]},
        lambda: {"height_m": read.detail(guid)["details"]["height"]},
        [Approval("ModifyZones", {"zonesWithDetails": [element(guid) | {"height": 3.25}]})],
        lambda p: same_ids(guids(p, "plan"), [guid]))


def prepare_text_edits(read: Reader) -> Plan:
    guid, _ = read.one_text(STORY, "MCP-LIVE-TEXT-OLD")
    return Plan(
        {"story": STORY, "search": "MCP-LIVE-TEXT-OLD", "replace": "MCP-LIVE-TEXT-NEW", "case_sensitive": True},
        lambda: {"text": read.detail(guid)["details"]["text"]},
        [Approval("ModifyTexts", {"textsWithDetails": [element(guid) | {"text": "MCP-LIVE-TEXT-NEW"}]})],
        lambda p: same_ids(guids(p, "plan"), [guid]))


def prepare_text_edits_all(read: Reader) -> Plan:
    guid, _ = read.one_text(STORY, "MCP-LIVE-TEXT-NEW")
    return Plan(
        {"search": "MCP-LIVE-TEXT-NEW", "replace": "MCP-LIVE-TEXT-ALL", "case_sensitive": True},
        lambda: {"text": read.detail(guid)["details"]["text"]},
        [Approval("ModifyTexts", {"textsWithDetails": [element(guid) | {"text": "MCP-LIVE-TEXT-ALL"}]})],
        lambda p: same_ids(guids(p, "plan"), [guid]))


# -- texts on layouts and worksheets ---------------------------------------

SHEET_A, SHEET_B, NOTES = "LIVE-11 MCP-LIVE-TEXT-A", "LIVE-12 MCP-LIVE-TEXT-B", "LIVE-N1 MCP-LIVE-NOTES"
LAYOUT_A, LAYOUT_B, WORKSHEET = f"layout {SHEET_A}", f"layout {SHEET_B}", f"worksheet {NOTES}"
PAGE_ITEMS = {LAYOUT_A: ("LayoutBook", "LayoutItem", "MCP-LIVE-TEXT-A"),
              LAYOUT_B: ("LayoutBook", "LayoutItem", "MCP-LIVE-TEXT-B"),
              WORKSHEET: ("ProjectMap", "WorksheetDrawingItem", "MCP-LIVE-NOTES")}
UNDO_PAGES = ("復原次數不確定（沒有實測過）。每次按復原前先看「編輯」選單的步驟名稱，退回後核對圖紙與工作圖上的文字；"
              "最穩的做法是不存檔關閉。")


def page_text_case(inputs: dict, targets: dict[str, dict]) -> Callable[[Reader], Plan]:
    """targets: text -> what the request sends for it, in the order of the preview. The state shows those texts by content,
    position and wrap width, and whether every other text of the three pages and of the model reads as before."""
    def prepare(read: Reader) -> Plan:
        databases = [read.database_of(read.nav_item(*item)) for item in PAGE_ITEMS.values()]

        def everything():
            return ({guid: row for database in databases for guid, row in read.page_texts(database).items()},
                    dict(read.elements("Text")))

        pages, model = everything()
        found = {}
        for text in targets:
            hits = [guid for guid, row in pages.items() if row["details"].get("text") == text and not row.get("hotlinkId")]
            require(len(hits) == 1, f"需要測試圖紙與工作圖上唯一、內容完全等於 {text} 的文字。")
            found[text] = hits[0]

        def state():
            now, model_now = everything()
            others = [{g: r for g, r in rows.items() if g not in found.values()} for rows in (pages, now)]
            return {"texts": [{"text": d["text"], "x": d["position"]["x"], "y": d["position"]["y"], "wrap_mm": d["width"]}
                              for d in (now[guid]["details"] for guid in found.values())],
                    "other_page_texts_unchanged": others[0] == others[1], "model_texts_unchanged": model == model_now}

        return Plan(inputs, state,
                    [Approval("SetDetailsOfElements", {"elementsWithDetails": [
                        element(found[text]) | {"details": {"typeSpecificDetails": sent}} for text, sent in targets.items()]})],
                    lambda p: same_ids(guids(p, "plan"), list(found.values())) and all(
                        ("new_text" in row, "new_position" in row) == ("text" in sent, "position" in sent)
                        for row, sent in zip(p["plan"], targets.values())))
    return prepare


def page_state(*texts) -> dict:
    return {"texts": [{"text": t, "x": x, "y": y, "wrap_mm": wrap} for t, x, y, wrap in texts],
            "other_page_texts_unchanged": True, "model_texts_unchanged": True}


def page_summary(matched, to_change, **reasons) -> dict:
    return {"matched": matched, "to_change": to_change, "not_changed": matched - to_change, "already_as_wanted": 0,
            "not_changed_by_reason": reasons, "unreadable_match_unknown": 0}


# -- zone numbers and finish codes -----------------------------------------

STORY_2_ZONES = ("MCP-LIVE-ZA", "MCP-LIVE-ZB", "MCP-LIVE-ZC")


def story_2_zones(read: Reader) -> dict[str, str]:
    index = read.story(STORY_2)[0]
    listed = [(guid, row) for guid, row in read.elements("Zone") if row["floorIndex"] == index]
    by_id = {row.get("id"): guid for guid, row in listed}
    require(len(listed) == 3 and set(by_id) == set(STORY_2_ZONES), "MCP-LIVE-02 應只有 ZA、ZB、ZC 三個 Zone。")
    return {name: by_id[name] for name in STORY_2_ZONES}


def property_write(rows, prop, dry_run) -> Approval:
    return Approval("SetPropertyValuesOfElements", {"elementPropertyValues": [
        element(guid) | {"propertyId": {"guid": prop}, "propertyValue": {"value": value}} for guid, value in rows],
        "dryRun": dry_run})


def prepare_zone_numbering(read: Reader) -> Plan:
    zones = story_2_zones(read)
    prop = read.builtin_property("Zone_ZoneNumber")
    rows = list(zip(zones.values(), ["201", "202", "203"], strict=True))
    return Plan(
        {"story": STORY_2, "start_number": "201"},
        lambda: {name: read.detail(guid)["details"]["numberStr"] for name, guid in zones.items()},
        [property_write(rows, prop, False)],
        lambda p: same_ids(guids(p, "plan"), list(zones.values())),
        [property_write(rows, prop, True)])


def prepare_zone_numbering_property(read: Reader) -> Plan:
    zones = story_2_zones(read)
    prop = read.custom_property("Finish", "MCP-LIVE")
    rows = [(zones["MCP-LIVE-ZA"], "F01"), (zones["MCP-LIVE-ZC"], "F03")]
    return Plan(
        {"story": STORY_2, "start_number": "F01", "number_property": "MCP-LIVE/Finish"},
        lambda: dict(zip(zones, read.property_texts(list(zones.values()), prop))),
        [property_write(rows, prop, False)],
        lambda p: same_ids(guids(p, "plan"), list(zones.values())),
        [property_write(rows, prop, True)])


def prepare_finish_code_remap(read: Reader) -> Plan:
    zones = story_2_zones(read)
    prop = read.custom_property("Finish", "MCP-LIVE")
    changed = {zones["MCP-LIVE-ZA"], zones["MCP-LIVE-ZC"]}
    # The plan follows the order in which Archicad lists the zones.
    rows = [(guid, "F09") for guid, _ in read.elements("Zone", ["floorIndex"]) if guid in changed]
    return Plan(
        {"code_properties": ["MCP-LIVE/Finish"], "mapping": {"F01": "F09"}, "story": STORY_2},
        lambda: dict(zip(zones, read.property_texts(list(zones.values()), prop))),
        [property_write(rows, prop, False)],
        lambda p: same_ids(guids(p, "plan"), [guid for guid, _ in rows]),
        [property_write(rows, prop, True)])


def prepare_finish_code_remap_joined(read: Reader) -> Plan:
    zones = story_2_zones(read)
    prop = read.custom_property("Wall Finish", "MCP-LIVE")
    rows = [(zones["MCP-LIVE-ZA"], "W02+W03")]  # one zone only: the order Archicad lists zones in does not matter
    return Plan(
        {"code_properties": ["MCP-LIVE/Wall Finish"], "mapping": {"W01": "W02", "W02": "W03"}, "story": STORY_2},
        lambda: dict(zip(zones, read.property_texts(list(zones.values()), prop))),
        [property_write(rows, prop, False)],
        lambda p: same_ids(guids(p, "plan"), [zones["MCP-LIVE-ZA"]]),
        [property_write(rows, prop, True)])


# -- command batch ---------------------------------------------------------

BATCH_TEXT = "MCP-LIVE-BATCH-NEW"
BATCH_NAME = "MCP-LIVE batch"


def prepare_command_batch(read: Reader) -> Plan:
    zone = story_2_zones(read)["MCP-LIVE-ZB"]
    index, level = read.story(STORY_2)
    require(index == 1 and abs(level - 3.0) <= 0.000001, "MCP-LIVE-02 應為 index 1、標高 3 m。")
    commands = [
        {"command": "ModifyZones", "parameters": {"zonesWithDetails": [element(zone) | {"height": 3.4}]}},
        {"command": "CreateTexts", "parameters": {"textsData": [
            {"coordinate": {"x": 12.0, "y": 0.0, "z": 3.0}, "text": BATCH_TEXT, "floorIndex": 1}]}},
    ]
    body = {"commands": commands, "undoName": BATCH_NAME}

    def state():
        return {"height_m": read.detail(zone)["details"]["height"],
                "new_texts": [{"floorIndex": row["floorIndex"]} for _, row in read.elements("Text")
                              if row["details"].get("text") == BATCH_TEXT]}

    return Plan({"commands": commands, "undo_name": BATCH_NAME}, state,
                [Approval("ExecuteCommands", body)],
                lambda p: same_ids(guids(p, "elements"), [zone]),
                [Approval("ExecuteCommands", body | {"dryRun": True})])


BATCH_WALL = "MCP-LIVE-BW"
BATCH_WALL_NAME = "MCP-LIVE batch wall"
BATCH_WALL_COMMANDS = [{"command": "CreateWalls", "parameters": {"wallsData": [
    {"id": BATCH_WALL, "begCoordinate": xy(10.0, 12.0), "endCoordinate": xy(14.0, 12.0), "floorIndex": 3,
     "zCoordinate": 0.5, "height": 2.0}]}}]


def prepare_batch_wall(read: Reader) -> Plan:
    creation_story(read)
    body = {"commands": BATCH_WALL_COMMANDS, "undoName": BATCH_WALL_NAME}

    def state():
        """The bottom comes from the 3D box, which knows nothing of stories, offsets or what the tool reads."""
        found = read.named("Wall", BATCH_WALL)
        return {"walls": [{"floorIndex": row["floorIndex"], "bottom_m": box["zMin"]}
                          for (_, row), box in zip(found, read.boxes([guid for guid, _ in found]), strict=True)]}

    return Plan({"commands": BATCH_WALL_COMMANDS, "undo_name": BATCH_WALL_NAME}, state,
                [Approval("ExecuteCommands", body)], lambda p: p.get("elements") == [],
                [Approval("ExecuteCommands", body | {"dryRun": True})])


# -- beam to slab ----------------------------------------------------------

def prepare_beam_slab(beam_id: str, slab_id: str, level: float, settings: dict, named: bool = False):
    """The level the beam has to get, and the settings the user would choose. The other slabs of the fixture, the floor
    finishes among them, stay in the model: the tool has to leave them out by itself."""
    def prepare(read: Reader) -> Plan:
        index = read.story(STORY_2)[0]
        beam, row = read.one("Beam", beam_id)
        slab, slab_row = read.one("Slab", slab_id)
        d = row["details"]
        require(row["floorIndex"] == index and d.get("anchorPoint") == "TopCenter" and not d.get("offset")
                and slab_row["floorIndex"] == read.story("MCP-LIVE-03")[0], "梁或樓板的樓層、梁的錨點或偏移不符合測試模型。")
        require(read.load_bearing([slab]) == [True], f"{slab_id} 的結構功能要設為承重。")

        def state():
            beam_box, slab_box = read.boxes([beam, slab])
            return {"level_m": read.detail(beam)["details"]["level"], "beam_top_m": beam_box["zMax"],
                    "slab_top_m": slab_box["zMax"], "slab_bottom_m": slab_box["zMin"]}

        inputs = {"story": STORY_2, "max_gap_m": 1.0, "beam_guids": [beam]} | settings
        return Plan(inputs | ({"target_slabs": {beam: slab}} if named else {}), state,
                    [Approval("ModifyBeams", {"beamsWithDetails": [element(beam) | {"level": level}]})],
                    lambda p: same_ids(guids(p, "plan"), [beam])
                    and (not named or same_ids(guids(p, "plan", key="slab_guid"), [slab])))
    return prepare


# -- green material --------------------------------------------------------

def prepare_green_material(read: Reader) -> Plan:
    wall = straight_wall(read, "MCP-LIVE-DIM", STORY_4, (0, 24), (6, 24))
    prop = read.custom_property("GreenMaterial_Certified")
    rows = [(wall, "true")]
    return Plan(
        {"element_guids": [wall], "certified": True},
        lambda: {"certified": read.property_texts([wall], prop)[0].lower()},
        [property_write(rows, prop, False)],
        lambda p: p.get("skipped_not_editable") == [],
        [property_write(rows, prop, True)])


GREEN_CERT, GREEN_PAST = "MCP-LIVE-GBM", "民國109年1月1日"
GREEN_REPLACEMENT = "MCP-LIVE-GBM-NEW"


def prepare_green_expired(read: Reader) -> Plan:
    """A licence number without its date, on a wall that holds a date in the past."""
    wall = straight_wall(read, "MCP-LIVE-FW", STORY_4, (0, 28), (4, 28))
    cert, until = (read.custom_property(f"GreenMaterial_Mat1_{f}") for f in ("CertNo", "ValidUntil"))
    rows = [(wall, GREEN_CERT)]
    return Plan(
        {"element_guids": [wall], "slots": {"Mat1": {"CertNo": GREEN_CERT}}},
        lambda: {"cert_no": read.property_texts([wall], cert)[0], "valid_until": read.property_texts([wall], until)[0]},
        [property_write(rows, cert, False)],
        lambda p: p.get("skipped_not_editable") == [],
        [property_write(rows, cert, True)])


def prepare_green_unparsed(read: Reader) -> Plan:
    wall = straight_wall(read, "MCP-LIVE-FW", STORY_4, (0, 28), (4, 28))
    until = read.custom_property("GreenMaterial_Mat1_ValidUntil")
    invalid = "日期待確認"
    rows = [(wall, invalid)]
    return Plan(
        {"element_guids": [wall], "slots": {"Mat1": {"ValidUntil": invalid}}},
        lambda: {"valid_until": read.property_texts([wall], until)[0]},
        [property_write(rows, until, False)],
        lambda p: len(p.get("unparsed_validity", [])) == 1,
        [property_write(rows, until, True)])


def prepare_green_replacement(read: Reader) -> Plan:
    wall = straight_wall(read, "MCP-LIVE-FW", STORY_4, (0, 28), (4, 28))
    cert, until, tvoc = (read.custom_property(f"GreenMaterial_Mat1_{f}") for f in ("CertNo", "ValidUntil", "TVOC"))
    target = element(wall)
    writes = {"elementPropertyValues": [
        target | {"propertyId": {"guid": cert}, "propertyValue": {"value": GREEN_REPLACEMENT}},
        *[target | {"propertyId": {"guid": prop}, "valueStatus": "UserUndefined"} for prop in (until, tvoc)],
    ]}

    def state():
        params = {"elements": [target], "properties": [{"propertyId": {"guid": prop}} for prop in (until, tvoc)]}
        cells = read.tapir("GetTypedPropertyValuesOfElements", params)["propertyValuesForElements"][0]["propertyValues"]
        return {"cert_no": read.property_texts([wall], cert)[0],
                **{name: {"status": cell["propertyValue"]["status"], "value": cell["propertyValue"].get("value"),
                          "is_default": cell["isDefault"]} for name, cell in zip(("until", "tvoc"), cells, strict=True)}}

    transaction = {"undoName": "Replace green material certificates", "commands": [
        {"command": "SetPropertyValuesOfElements", "parameters": writes}]}
    return Plan({"element_guids": [wall], "slots": {"Mat1": {"CertNo": GREEN_REPLACEMENT}}}, state,
                [Approval("ExecuteCommands", transaction)], lambda p: p.get("cleared_total") == 2,
                [Approval("SetPropertyValuesOfElements", writes | {"dryRun": True})])


# -- layer visibility ------------------------------------------------------

def prepare_layer_visibility(read: Reader) -> Plan:
    guid = read.layer("MCP-LIVE-HIDE")[0]
    return Plan(
        {"hide_keywords": ["MCP-LIVE-HIDE"]},
        lambda: {"hidden": read.layer("MCP-LIVE-HIDE")[1]},
        [Approval("ModifyLayers", {"layers": [{"attributeId": {"guid": guid}, "isHidden": True}]})],
        lambda p: same_ids(guids(p, "plan"), [guid]))


# -- table worksheet -------------------------------------------------------

TABLE = {"name": "MCP-LIVE-TABLE", "reference_id": "LIVE-T1", "rows": [["A", "B"], ["1", ""]],
         "col_widths_m": [1.0, 1.0], "row_height_m": 0.5}


def prepare_table(read: Reader) -> Plan:
    def sheets():
        return [d for d in read.databases()
                if d.get("name") == TABLE["name"] or d.get("referenceId") == TABLE["reference_id"]]

    def state():
        found = sheets()
        lines, texts = 0, []
        for sheet in found:
            db = sheet["databaseId"]["guid"]
            lines += len(read.elements("Line", ["type"], db))
            for _, row in read.elements("Text", ["details"], db):
                d = row["details"]
                texts.append({"text": d["text"], "x": d["position"]["x"], "y": d["position"]["y"],
                              "anchor": d["style"]["anchor"], "angle": d["angle"]})
        return {"worksheets": len(found), "lines": lines, "texts": sorted(texts, key=lambda t: t["text"])}

    # Lines at y = 0, -0.5, -1 and x = 0, 1, 2. Text: x = cell left + 0.1, y = cell bottom + 0.1.
    lines = [((0.0, -0.5 * r), (2.0, -0.5 * r)) for r in range(3)] + [((x, 0.0), (x, -1.0)) for x in (0.0, 1.0, 2.0)]
    texts = [("A", 0.1, -0.4), ("B", 1.1, -0.4), ("1", 0.1, -0.9)]

    def in_new_sheet(key, items):
        return lambda answers: {"databaseId": {"guid": answers[0]["databases"][0]["databaseId"]["guid"]}, key: items}

    return Plan(
        dict(TABLE), state,
        [Approval("CreateWorksheets", {"worksheetsData": [{"name": TABLE["name"],
                                                           "referenceId": TABLE["reference_id"]}]}),
         Approval("CreateLineElements", in_new_sheet("linesData", [
             {"begCoordinate": xy(*a), "endCoordinate": xy(*b)} for a, b in lines]), any_window=True),
         Approval("CreateTexts", in_new_sheet("textsData", [
             {"coordinate": {"x": x, "y": y, "z": 0.0}, "text": text, "height": 2.5,
              "style": {"anchor": "LeftBottom", "angle": 0.0}} for text, x, y in texts]),
             any_window=True)],
        lambda p: True)


# -- height ratio drawings -------------------------------------------------

HEIGHT = {"name": "MCP-LIVE-HEIGHT", "reference_id": "LIVE-H1",
          "site": {"points": [[0, 0], [20, 0], [20, 30], [0, 30]]},
          "roads": [{"name": "S", "points": [[-10, -8], [30, -8], [30, 0], [-10, 0]], "legal_width": 8}],
          "parts": [{"name": "A", "points": [[5, 4], [15, 4], [15, 14], [5, 14]], "height_m": 36}],
          "volume_control": True, "method_15": "none", "roads_confirmed": True}
HEIGHT_TEXTS = ("3.6 允許 43.20 差額 7.20", "60.00", "80.00", "A H 36.00", "D 4.00", "Sw 8.00")


def prepare_height_drawings(read: Reader) -> Plan:
    def state():
        found = [d for d in read.databases()
                 if d.get("name") == HEIGHT["name"] or d.get("referenceId") == HEIGHT["reference_id"]]
        spans, texts, fills = [], [], []
        for sheet in found:
            db = sheet["databaseId"]["guid"]
            for _, row in read.elements("Hatch", ["details"], db):
                ring = [(c["x"], c["y"]) for c in row["details"]["coordinates"]]
                fills.append(round(abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2, 3))
            for _, row in read.elements("Line", ["details"], db):
                a, b = row["details"]["begCoordinate"], row["details"]["endCoordinate"]
                spans.append((abs(a["x"] - b["x"]), abs(a["y"] - b["y"])))
            texts += [row["details"]["text"] for _, row in read.elements("Text", ["details"], db)]

        def count(dx, dy):
            return sum(abs(x - dx) < 0.001 and abs(y - dy) < 0.001 for x, y in spans)
        return {"worksheets": len(found), "slope": count(13.8, 49.68), "walls": count(0, 36), "margin": count(0, 7.2),
                "fills": fills, "texts": sorted({t for t in texts if t in HEIGHT_TEXTS})}

    drawn = build_drawings(None, None, {k: v for k, v in HEIGHT.items() if k not in ("name", "reference_id")},
                           200.0, 2.5, 1500)["drawn"]
    styles = _styles(read.gw, read.gw.port, None, None, None)   # the pens, line types and fill of this project

    def in_new_sheet(key, items):
        return lambda answers: {"databaseId": {"guid": answers[0]["databases"][0]["databaseId"]["guid"]}, key: items}

    return Plan(
        dict(HEIGHT), state,
        [Approval("CreateWorksheets", {"worksheetsData": [{"name": HEIGHT["name"], "referenceId": HEIGHT["reference_id"]}]}),
         Approval("CreateHatches", in_new_sheet("hatchesData", [
             {"coordinates": fill["coordinates"], "holes": [{"polygonOutline": ring} for ring in fill["holes"]]}
             | styles["fill"] for fill in drawn["fills"]]), any_window=True),
         Approval("CreateLineElements", in_new_sheet("linesData", [
             {"begCoordinate": line["start"], "endCoordinate": line["end"]} | styles["lines"][line["role"]]
             for line in drawn["lines"]]), any_window=True),
         Approval("CreateTexts", in_new_sheet("textsData", [
             {"coordinate": {"x": t["x"], "y": t["y"], "z": 0.0}, "text": t["text"], "height": 2.5,
              "style": {"anchor": t["anchor"], "angle": 0.0}} for t in drawn["texts"]]), any_window=True)],
        lambda p: p["sections"][0]["road"] == "S")


# -- place views -----------------------------------------------------------

def prepare_place_views(read: Reader) -> Plan:
    layout = read.nav_item("LayoutBook", "LayoutItem", "MCP-LIVE-LAYOUT")
    view = read.nav_item("PublicViewMap", "StoryItem", "MCP-LIVE-PLAN")
    database = read.database_of(layout)

    def state():
        return {"drawings": [{"x_min": row["details"]["bounds"]["xMin"], "y_min": row["details"]["bounds"]["yMin"]}
                             for _, row in read.elements("Drawing", ["details"], database)]}

    return Plan(
        {"layout": "LIVE-01 MCP-LIVE-LAYOUT", "views": ["LIVE MCP-LIVE-PLAN"], "columns": 1, "origin_x_m": 0.02,
         "origin_y_m": 0.02, "cell_width_m": 0.3, "cell_height_m": 0.2},
        state,
        [Approval("CreateDrawings", {"drawingsData": [{"navigatorItemId": {"guid": view},
                                                       "layoutDatabaseId": {"guid": database},
                                                       "position": xy(0.02, 0.02)}]}),
         # Only if Archicad left the layout in front: the tool goes back to the floor plan it came from.
         Approval("ChangeWindow", {"windowType": "FloorPlan", "storyIndex": read.shown_story()},
                  optional=True, any_window=True)],
        lambda p: (same_ids(guids(p, "plan", key="navigator_guid"), [view])
                   and same_ids([p["layout"]["database_guid"]], [database])))


# -- curtain wall ----------------------------------------------------------

def curtain_panels(read: Reader, wall: str) -> list[tuple[str, dict]]:
    """Visible panels by position: rows from the top, then along the reference line (which runs along +x)."""
    result = read.tapir("GetSubelementsOfHierarchicalElements", {"elements": [element(wall)]})
    panels = [p["elementId"]["guid"] for p in result["subelements"][0].get("cWallPanels") or []]
    rows = [(guid, row["details"]) for guid, row in zip(panels, read.details(panels, ["details"]), strict=True)
            if not row["details"].get("isHidden")]
    return sorted(rows, key=lambda r: (-round(r[1]["centroid"]["z"], 1), round(r[1]["centroid"]["x"], 1)))


def prepare_curtain_wall(read: Reader) -> Plan:
    wall, row = read.one("CurtainWall", "MCP-LIVE-CW")
    d = row["details"]
    sizes = [(d.get(key) or {}).get("sizes") for key in ("primaryPattern", "secondaryPattern")]
    require(row["floorIndex"] == read.story(STORY_4)[0]
            and sizes == [[1.0], [1.0]] and len(d.get("referenceLine") or []) == 2
            and {1, 2} <= {c.get("classIndex") for c in d.get("panelClasses") or []},
            "帷幕牆需為單段直線、分格單元 1 × 1 m、含面板類別 1 與 2。")
    return Plan(
        {"cw_guid": wall, "pattern": [["2"]]},
        lambda: {"classes": [panel["classIndex"] for _, panel in curtain_panels(read, wall)]},
        [Approval("ModifyCurtainWalls", {"curtainWallsWithDetails": [
            element(wall) | {"cells": [{"columnIndex": 0, "rowIndex": 0, "panelClassIndex": 2}]}]})],
        lambda p: same_ids(guids(p, "plan"), [guid for guid, _ in curtain_panels(read, wall)]))


# -- sections and dimensions ------------------------------------------------

def prepare_wall_sections(read: Reader) -> Plan:
    wall = straight_wall(read, "MCP-LIVE-SW", STORY_4, (0, 20), (6, 20))
    index, level = read.story(STORY_4)
    require(abs(level - 9.0) <= 0.000001, "MCP-LIVE-04 標高應為 9 m。")
    require(any(same_ids([(row["details"].get("ownerElementId") or {}).get("guid")], [wall])
                for _, row in read.elements("Door")), "MCP-LIVE-SW 上需要一扇門。")

    def state():
        return {"sections": sorted(i["name"] for i in read.navigator("ProjectMap")
                                   if i.get("type") == "SectionItem" and i["name"].startswith("MCP-LIVE-S"))}

    return Plan(
        {"story": STORY_4, "wall_guids": [wall], "name_prefix": "MCP-LIVE-S", "start_number": 1, "mode": "parallel",
         "offset_m": 0.5, "margin_m": 0.3, "height_margin_m": 0.5, "sort_order": "x_then_y", "column_tolerance_m": 0.5},
        state,
        [switch_story(index), Approval("CreateSections", {"sectionsData": [{
            "startCoordinate": xy(-0.3, 19.3), "endCoordinate": xy(6.3, 19.3), "depth": 1.2, "name": "MCP-LIVE-S01",
            "floorIndex": index, "details": {"verticalRange": "Limited", "relativeToStory": False,
                                             "verticalRangeMin": 8.5, "verticalRangeMax": 12.5}}]})],
        lambda p: same_ids(guids(p, "plan", key="wall_guid"), [wall]))


def prepare_wall_dimensions(read: Reader) -> Plan:
    wall = straight_wall(read, "MCP-LIVE-DIM", STORY_4, (0, 24), (6, 24))
    index = read.story(STORY_4)[0]

    def state():
        ids = [guid for guid, _ in read.elements("Dimension", ["type"])]
        rows = read.tapir("GetDimensionData", {"elements": [element(g) for g in ids]})["dimensionsData"] if ids else []
        return {"values": [row["witnessPoints"][1]["dimensionValue"] for row in rows
                           if same_ids([p.get("baseElementId", {}).get("guid") for p in row.get("witnessPoints") or []],
                                       [wall, wall])]}

    return Plan(
        {"story": STORY_4, "wall_guids": [wall], "position_ratio": 0.5}, state,
        [switch_story(index), Approval("CreateWallThicknessDimensions", {"dimensionsData": [
            {"wallId": {"guid": wall}, "referencePoint": xy(3.0, 24.0), "direction": xy(0.0, 1.0)}]})],
        lambda p: same_ids(guids(p, "plan", key="wall_guid"), [wall]))


def room_dimension_state(read: Reader, ids: list[str]):
    """The dimensions attached to exactly these two elements: value, and where the two ends are, west first."""
    def state():
        dims = [guid for guid, _ in read.elements("Dimension", ["type"])]
        rows = read.tapir("GetDimensionData", {"elements": [element(g) for g in dims]})["dimensionsData"] if dims else []
        found = []
        for points in (row.get("witnessPoints") or [] for row in rows):
            if same_ids(sorted(str(p.get("baseElementId", {}).get("guid")).lower() for p in points),
                        sorted(i.lower() for i in ids)):
                found.append({"value_m": points[1]["dimensionValue"],
                              "ends_x": sorted(p["coordinate"]["x"] for p in points)})
        return {"dimensions": found}
    return state


def room_dimension_plan(read: Reader, zone: str, story: str, ends: list[str], reference, witness_points) -> Plan:
    index = read.story(story)[0]
    return Plan(
        {"story": story, "face": "finish", "zone_guids": [zone]}, room_dimension_state(read, ends),
        [switch_story(index), Approval("CreateAssociativeDimensions", {"dimensionsData": [
            {"referencePoint": reference, "direction": xy(1.0, 0.0), "floorIndex": index,
             "witnessPoints": witness_points}]})],
        lambda p: len(p["plan"]) == 1 and same_ids([p["plan"][0][k]["guid"] for k in ("from", "to")], ends))


def prepare_room_dimensions(read: Reader) -> Plan:
    zones = [guid for guid, row in read.elements("Zone") if row["details"].get("name") == "MCP-LIVE-WALK"]
    require(len(zones) == 1, "需要唯一的 Zone MCP-LIVE-WALK。")
    walls = [straight_wall(read, name, STORY_3, (x, 0), (x, 4)) for name, x in (("MCP-LIVE-WW", -0.2),
                                                                                ("MCP-LIVE-WE", 10.2))]
    points = []
    for wall in walls:
        # The reference line is on the far side of the wall, so the room sees the other face: 20 is taken to be the
        # inside, 10 the outside. This assumption is what the case checks.
        where = read.detail(wall)["details"].get("referenceLineLocation")
        require(where in ("Outside", "Inside"), "MCP-LIVE-WW、MCP-LIVE-WE 的參考線要在外側面或內側面上。")
        points.append(element(wall) | {"line": True, "inIndex": 20 if where == "Outside" else 10})
    return room_dimension_plan(read, zones[0], STORY_3, walls, xy(5.0, 1.5), points)


def prepare_room_dimensions_columns(read: Reader) -> Plan:
    zone, _ = read.one("Zone", "MCP-LIVE-ZB")
    columns, points = [], []
    for name, corner in (("MCP-LIVE-RC1", (5.4, 7.3)), ("MCP-LIVE-RC2", (8.6, 7.3))):
        guid, _ = read.one("Column", name)
        snaps = read.tapir("GetSnapPointsOfElements", {"elements": [element(guid)]})["snapPointsOfElements"][0]
        at = [s["inIndex"] for s in snaps.get("snapPoints") or []
              if abs(s["coordinate"]["x"] - corner[0]) <= 0.001 and abs(s["coordinate"]["y"] - corner[1]) <= 0.001]
        require(at, f"{name} 在 {corner} 沒有鎖點，請核對柱的位置與尺寸。")
        columns.append(guid)
        points.append(element(guid) | {"line": False, "inIndex": at[0]})
    return room_dimension_plan(read, zone, STORY_2, columns, xy(7.0, 7.0), points)


# -- creation --------------------------------------------------------------

MATERIAL = "MCP-LIVE-MATERIAL"


def creation_story(read: Reader) -> int:
    index, level = read.story(STORY_4)
    require(index == 3 and abs(level - 9.0) <= 0.000001, "MCP-LIVE-04 應為 index 3、標高 9 m。")
    return index


def prepare_columns(read: Reader) -> Plan:
    index = creation_story(read)
    material = read.attribute("BuildingMaterial", MATERIAL)["guid"]

    def state():
        return {"columns": [{"floorIndex": row["floorIndex"], "x": d["origin"]["x"], "y": d["origin"]["y"],
                             "width_m": d["segments"][0]["width"], "depth_m": d["segments"][0]["depth"],
                             "height_m": d["height"], "section": d["segments"][0]["structureType"],
                             "round": d["segments"][0]["circleBased"]}
                            for _, row in read.named("Column", "MCP-LIVE-C1") for d in [row["details"]]]}

    return Plan(
        {"story": STORY_4, "columns": [{"x": 10.0, "y": 0.0, "width": 0.4, "depth": 0.5, "label": "MCP-LIVE-C1"}],
         "height_m": 3.0, "building_material": MATERIAL},
        state,
        [switch_story(index), Approval("CreateColumns", {"columnsData": [{
            "coordinates": {"x": 10.0, "y": 0.0, "z": 9.0}, "floorIndex": index, "height": 3.0, "width": 0.4,
            "depth": 0.5, "axisRotationAngle": 0.0, "circleBased": False, "id": "MCP-LIVE-C1",
            "buildingMaterialId": {"guid": material}}]})],
        lambda p: same_ids([p["building_material"]["guid"]], [material]))


def prepare_beams(read: Reader) -> Plan:
    index = creation_story(read)
    material = read.attribute("BuildingMaterial", MATERIAL)["guid"]

    def state():
        out = []
        for _, row in read.named("Beam", "MCP-LIVE-NB1"):
            d = row["details"]
            geometry = (d.get("segments") or [{}])[0].get("geometry") or {}
            out.append({"floorIndex": row["floorIndex"], "start": xy(d["begCoordinate"]["x"], d["begCoordinate"]["y"]),
                        "end": xy(d["endCoordinate"]["x"], d["endCoordinate"]["y"]),
                        "width_m": geometry.get("width", d.get("width")),
                        "height_m": geometry.get("height", d.get("height")), "reference_line_m": d["zCoordinate"]})
        return {"beams": out}

    return Plan(
        {"story": STORY_4, "beams": [{"start": xy(10.0, 4.0), "end": xy(16.0, 4.0), "id": "MCP-LIVE-NB1"}],
         "level_m": 3.0, "width_m": 0.3, "height_m": 0.6, "building_material": MATERIAL},
        state,
        [switch_story(index), Approval("CreateBeams", {"beamsData": [{
            "begCoordinate": xy(10.0, 4.0), "endCoordinate": xy(16.0, 4.0), "floorIndex": index, "zCoordinate": 12.0,
            "width": 0.3, "height": 0.6, "id": "MCP-LIVE-NB1", "buildingMaterialId": {"guid": material}}]})],
        lambda p: same_ids([p["building_material"]["guid"]], [material]))


GRID_LINES = [((20.0, -1.0), (20.0, 5.0)), ((25.0, -1.0), (25.0, 5.0)),
              ((19.0, 0.0), (26.0, 0.0)), ((19.0, 4.0), (26.0, 4.0))]


def prepare_grids(read: Reader) -> Plan:
    index = creation_story(read)

    def state():
        rows = read.tapir("GetGridElements", {"includeParameters": False}).get("gridElements") or []
        lines = [{"x": r["pos"]["x"], "y": r["pos"]["y"], "angle_deg": round(r["angle"] * 180 / 3.141592653589793, 4)
                  % 360, "length_m": r["length"]} for r in rows if r.get("floorIndex") == index]
        return {"grids": sorted(lines, key=lambda g: (round(g["angle_deg"]), round(g["x"], 3), round(g["y"], 3)))}

    return Plan(
        {"x_spacings_m": [5.0], "y_spacings_m": [4.0], "origin_x_m": 20.0, "origin_y_m": 0.0, "extension_m": 1.0,
         "story": STORY_4},
        state,
        [switch_story(index), Approval("CreateGridElements", {"gridElements": [
            {"begCoordinate": xy(*a), "endCoordinate": xy(*b), "floorIndex": index} for a, b in GRID_LINES]})],
        lambda p: True)


# Three panels across at 0, 1.5 and 3 m and two up at 9 and 10.5 m, 0.2 m in front of the reference line at y = 28.
PANELS = [(x, z) for z in (9.0, 10.5) for x in (0.0, 1.5, 3.0)]


def prepare_facade(read: Reader) -> Plan:
    wall = straight_wall(read, "MCP-LIVE-FW", STORY_4, (0, 28), (4, 28))
    index = creation_story(read)

    def state():
        ids = [guid for guid, row in read.elements("Morph", ["floorIndex"]) if row["floorIndex"] == index]
        boxes = [{"x_min": b["xMin"], "x_max": b["xMax"], "y_min": b["yMin"], "y_max": b["yMax"],
                  "z_min": b["zMin"], "z_max": b["zMax"]} for b in read.boxes(ids)]
        return {"panels": sorted(boxes, key=lambda b: (round(b["z_min"], 3), round(b["x_min"], 3)))}

    axes = {"xAxis": {"x": 1.0, "y": 0.0, "z": 0.0}, "yAxis": {"x": 0.0, "y": -1.0, "z": 0.0},
            "zAxis": {"x": 0, "y": 0, "z": 1}}
    return Plan(
        {"wall_guid": wall, "panel_width_m": 1.0, "panel_height_m": 1.0, "gap_m": 0.5, "side": "right",
         "face_offset_m": 0.2},
        state,
        [switch_story(index), Approval("CreateMorphs", {"morphsData": [
            {"basePoint": {"x": x, "y": 27.8, "z": z}, "size": {"x": 1.0, "y": 0.05, "z": 1.0}} | axes
            for x, z in PANELS]})],
        lambda p: True)


# -- catalogue ---------------------------------------------------------------

def story_row(index, name):
    return {"index": index, "name": name}


SLAB_COUNTS = {"matched": 6, "excluded": 2, "unreadable": 0}  # the slabs of MCP-LIVE-03

WRITE_CASES = (
    WriteCase(
        "apply_zone_heights", "Zone 101 高度 3 → 3.25 m",
        "Zone 101 在 MCP-LIVE-01，固定高度 3 m、無樓層連結、可編輯。",
        {"story": STORY, "rules": [{"keywords": [ZONE], "height_m": 3.25}]},
        "預覽與原值依模型設定；套用後直接用 Tapir GetDetailsOfElements 讀回高度。", UNDO_ONE,
        {"preview": {"story": story_row(0, STORY), "plan": [{"old_height_m": 3.0, "new_height_m": 3.25}],
                     "skipped": [], "unchanged": 0},
         "before": {"height_m": 3.0}, "after": {"height_m": 3.25}},
        prepare_zone_heights, stale=True),
    WriteCase(
        "apply_text_edits", "文字 MCP-LIVE-TEXT-OLD → NEW",
        "MCP-LIVE-01 只有一個內容完全等於 MCP-LIVE-TEXT-OLD 的純文字，可編輯、不在熱連結內。",
        {"story": STORY, "search": "MCP-LIVE-TEXT-OLD", "replace": "MCP-LIVE-TEXT-NEW", "case_sensitive": True},
        "依人工設定的文字預先寫下替換結果；套用後直接用 Tapir GetDetailsOfElements 讀回。", UNDO_ONE,
        {"preview": {"window": "FloorPlan", "scope": f"model texts on story {STORY} (index 0)",
                     "plan": [{"old_text": "MCP-LIVE-TEXT-OLD", "new_text": "MCP-LIVE-TEXT-NEW"}], "skipped": []},
         "before": {"text": "MCP-LIVE-TEXT-OLD"}, "after": {"text": "MCP-LIVE-TEXT-NEW"}},
        prepare_text_edits, stale=True),
    WriteCase(
        "apply_text_edits", "不給樓層：文字 MCP-LIVE-TEXT-NEW → ALL",
        "接在上一個文字案例之後執行：MCP-LIVE-01 只有一個內容完全等於 MCP-LIVE-TEXT-NEW 的純文字，其他樓層沒有內容"
        "含 MCP-LIVE-TEXT-NEW 的文字。平面圖在最前面。",
        {"search": "MCP-LIVE-TEXT-NEW", "replace": "MCP-LIVE-TEXT-ALL", "case_sensitive": True},
        "不給樓層時範圍是整個專案的模型文字，只有這一個文字符合；預覽要寫明視窗與範圍。讀回同上一個案例。", UNDO_ONE,
        {"preview": {"story": None, "window": "FloorPlan", "scope": "model texts on every story of the project",
                     "plan": [{"old_text": "MCP-LIVE-TEXT-NEW", "new_text": "MCP-LIVE-TEXT-ALL"}], "skipped": []},
         "before": {"text": "MCP-LIVE-TEXT-NEW"}, "after": {"text": "MCP-LIVE-TEXT-ALL"}},
        prepare_text_edits_all, stale=True, case_id="apply_text_edits_all_stories"),
    WriteCase(
        "apply_text_edits", "圖紙一頁：MCP-LIVE-PAGE-OLD → NEW",
        "圖紙 LIVE-11 MCP-LIVE-TEXT-A 在 (0.10, 0.10) 有文字 MCP-LIVE-PAGE-OLD，單一段落、沒有自動換行、單一格式。平面圖在最前面。",
        {"layouts": [SHEET_A], "search": "MCP-LIVE-PAGE-OLD", "replace": "MCP-LIVE-PAGE-NEW", "case_sensitive": True},
        "只有一個文字符合。讀回用 GetDetailsOfElements（readFromOtherDatabases），並比對其他圖紙、工作圖與模型的文字都沒變。",
        UNDO_PAGES,
        {"preview": {"summary": page_summary(1, 1), "pages": [{"label": LAYOUT_A, "matched": 1}], "skipped": [],
                     "plan": [{"page": LAYOUT_A, "old_text": "MCP-LIVE-PAGE-OLD", "new_text": "MCP-LIVE-PAGE-NEW"}]},
         "before": page_state(("MCP-LIVE-PAGE-OLD", 0.1, 0.1, 0.0)),
         "after": page_state(("MCP-LIVE-PAGE-NEW", 0.1, 0.1, 0.0))},
        page_text_case({"layouts": [SHEET_A], "search": "MCP-LIVE-PAGE-OLD", "replace": "MCP-LIVE-PAGE-NEW",
                        "case_sensitive": True}, {"MCP-LIVE-PAGE-OLD": {"text": "MCP-LIVE-PAGE-NEW"}}),
        stale=True, min_tapir=(3, 2, 0), case_id="apply_text_edits_layout"),
    WriteCase(
        "apply_text_edits", "圖紙兩頁：MCP-LIVE-BOTH → PAIR",
        "圖紙 LIVE-11 在 (0.10, 0.12) 有文字 MCP-LIVE-BOTH-1，圖紙 LIVE-12 MCP-LIVE-TEXT-B 在 (0.10, 0.10) 有 MCP-LIVE-BOTH-2；"
        "工作圖 LIVE-N1 上的 MCP-LIVE-BOTH-3 不在範圍內。",
        {"layouts": [SHEET_A, SHEET_B], "search": "MCP-LIVE-BOTH", "replace": "MCP-LIVE-PAIR", "case_sensitive": True},
        "兩頁各一個文字符合；沒有指定的工作圖上內容相近的文字不能變。讀回同上一個案例。", UNDO_PAGES,
        {"preview": {"summary": page_summary(2, 2), "skipped": [],
                     "pages": [{"label": LAYOUT_A, "matched": 1}, {"label": LAYOUT_B, "matched": 1}],
                     "plan": [{"page": LAYOUT_A, "old_text": "MCP-LIVE-BOTH-1", "new_text": "MCP-LIVE-PAIR-1"},
                              {"page": LAYOUT_B, "old_text": "MCP-LIVE-BOTH-2", "new_text": "MCP-LIVE-PAIR-2"}]},
         "before": page_state(("MCP-LIVE-BOTH-1", 0.1, 0.12, 0.0), ("MCP-LIVE-BOTH-2", 0.1, 0.1, 0.0)),
         "after": page_state(("MCP-LIVE-PAIR-1", 0.1, 0.12, 0.0), ("MCP-LIVE-PAIR-2", 0.1, 0.1, 0.0))},
        page_text_case({"layouts": [SHEET_A, SHEET_B], "search": "MCP-LIVE-BOTH", "replace": "MCP-LIVE-PAIR",
                        "case_sensitive": True}, {"MCP-LIVE-BOTH-1": {"text": "MCP-LIVE-PAIR-1"},
                                                  "MCP-LIVE-BOTH-2": {"text": "MCP-LIVE-PAIR-2"}}),
        stale=True, min_tapir=(3, 2, 0), case_id="apply_text_edits_two_layouts"),
    WriteCase(
        "apply_text_edits", "工作圖：MCP-LIVE-NOTE-OLD → NEW",
        "工作圖 LIVE-N1 MCP-LIVE-NOTES 在 (1.0, 1.0) 有文字 MCP-LIVE-NOTE-OLD，單一段落、沒有自動換行、單一格式。",
        {"worksheets": [NOTES], "search": "MCP-LIVE-NOTE-OLD", "replace": "MCP-LIVE-NOTE-NEW", "case_sensitive": True},
        "只有一個文字符合。讀回同圖紙案例。", UNDO_PAGES,
        {"preview": {"summary": page_summary(1, 1), "pages": [{"label": WORKSHEET, "matched": 1}], "skipped": [],
                     "plan": [{"page": WORKSHEET, "old_text": "MCP-LIVE-NOTE-OLD", "new_text": "MCP-LIVE-NOTE-NEW"}]},
         "before": page_state(("MCP-LIVE-NOTE-OLD", 1.0, 1.0, 0.0)),
         "after": page_state(("MCP-LIVE-NOTE-NEW", 1.0, 1.0, 0.0))},
        page_text_case({"worksheets": [NOTES], "search": "MCP-LIVE-NOTE-OLD", "replace": "MCP-LIVE-NOTE-NEW",
                        "case_sensitive": True}, {"MCP-LIVE-NOTE-OLD": {"text": "MCP-LIVE-NOTE-NEW"}}),
        stale=True, min_tapir=(3, 2, 0), case_id="apply_text_edits_worksheet"),
    WriteCase(
        "apply_text_edits", "有自動換行的文字不取代：MCP-LIVE-WRAP → FLAT",
        "圖紙 LIVE-11 在 (0.10, 0.14) 有文字 MCP-LIVE-WRAP-1，開啟自動換行、寬 60 mm；在 (0.10, 0.16) 有 MCP-LIVE-WRAP-2，沒有自動換行。",
        {"layouts": [SHEET_A], "search": "MCP-LIVE-WRAP", "replace": "MCP-LIVE-FLAT", "case_sensitive": True},
        "兩個文字符合，有自動換行的一個列在 skipped，另一個改內容；有自動換行的那個算在「其他文字沒變」裡核對。", UNDO_PAGES,
        {"preview": {"summary": page_summary(2, 1, word_wrap=1), "pages": [{"label": LAYOUT_A, "matched": 2}],
                     "skipped": [{"page": LAYOUT_A, "old_text": "MCP-LIVE-WRAP-1", "reasons": ["word_wrap"]}],
                     "plan": [{"page": LAYOUT_A, "old_text": "MCP-LIVE-WRAP-2", "new_text": "MCP-LIVE-FLAT-2"}]},
         "before": page_state(("MCP-LIVE-WRAP-2", 0.1, 0.16, 0.0)),
         "after": page_state(("MCP-LIVE-FLAT-2", 0.1, 0.16, 0.0))},
        page_text_case({"layouts": [SHEET_A], "search": "MCP-LIVE-WRAP", "replace": "MCP-LIVE-FLAT",
                        "case_sensitive": True}, {"MCP-LIVE-WRAP-2": {"text": "MCP-LIVE-FLAT-2"}}),
        stale=True, min_tapir=(3, 2, 0), case_id="apply_text_edits_layout_wrapped"),
    WriteCase(
        "apply_text_edits", "只平移：圖紙上的 MCP-LIVE-WRAP-1 往右 10 mm",
        "圖紙 LIVE-11 在 (0.10, 0.14) 有文字 MCP-LIVE-WRAP-1，開啟自動換行、寬 60 mm。",
        {"layouts": [SHEET_A], "search": "MCP-LIVE-WRAP-1", "move_dx_m": 0.01, "case_sensitive": True},
        "圖紙座標是紙面公尺：0.10 + 0.01 = 0.11。內容與自動換行的寬度 60 mm 都不變；格式由工具逐欄讀回比對。", UNDO_PAGES,
        {"preview": {"summary": page_summary(1, 1), "pages": [{"label": LAYOUT_A, "matched": 1}], "skipped": [],
                     "plan": [{"page": LAYOUT_A, "old_text": "MCP-LIVE-WRAP-1", "new_position": {"x": 0.11, "y": 0.14}}]},
         "before": page_state(("MCP-LIVE-WRAP-1", 0.1, 0.14, 60.0)),
         "after": page_state(("MCP-LIVE-WRAP-1", 0.11, 0.14, 60.0))},
        page_text_case({"layouts": [SHEET_A], "search": "MCP-LIVE-WRAP-1", "move_dx_m": 0.01, "case_sensitive": True},
                       {"MCP-LIVE-WRAP-1": {"position": xy(0.11, 0.14)}}),
        stale=True, min_tapir=(3, 2, 0), case_id="apply_text_edits_layout_move"),
    WriteCase(
        "apply_zone_numbering", "MCP-LIVE-02 的 ZA、ZB、ZC 改號為 201–203",
        "MCP-LIVE-02 只有三個可編輯 Zone：ZA (0,6)–(4,9) 號碼 901、ZB (5,6)–(9,9) 號碼 902、"
        "ZC (0,0)–(4,3) 號碼 903。其他 Zone 沒有用 201–203。",
        {"story": STORY_2, "start_number": "201"},
        "形心 Y：ZA、ZB 為 7.5，ZC 為 1.5，差 6 m 大於容差 3 m，分兩列；由上而下、由左而右為 ZA、ZB、ZC。"
        "讀回用 GetDetailsOfElements 的 numberStr。", UNDO_ONE,
        {"preview": {"count": 3, "will_change": 3, "unchanged": 0, "range": ["201", "203"],
                     "plan": [{"old_number": "901", "new_number": "201"}, {"old_number": "902", "new_number": "202"},
                              {"old_number": "903", "new_number": "203"}],
                     "skipped": [], "conflicts": [], "dry_run_failures": []},
         "before": {"MCP-LIVE-ZA": "901", "MCP-LIVE-ZB": "902", "MCP-LIVE-ZC": "903"},
         "after": {"MCP-LIVE-ZA": "201", "MCP-LIVE-ZB": "202", "MCP-LIVE-ZC": "203"}},
        prepare_zone_numbering, stale=True),
    WriteCase(
        "apply_finish_code_remap", "MCP-LIVE-02 的裝修代碼 F01 → F09",
        "自訂文字屬性 MCP-LIVE/Finish 可用於 Zone：ZA 為 F01、ZB 為 F02、ZC 為 F01。",
        {"code_properties": ["MCP-LIVE/Finish"], "mapping": {"F01": "F09"}, "story": STORY_2},
        "只有完整代碼等於 F01 的 ZA、ZC 要改，ZB 保持 F02。", UNDO_ONE,
        {"preview": {"plan": [{"old": "F01", "new": "F09"}, {"old": "F01", "new": "F09"}], "skipped": [],
                     "unreadable": [], "dry_run_failures": []},
         "before": {"MCP-LIVE-ZA": "F01", "MCP-LIVE-ZB": "F02", "MCP-LIVE-ZC": "F01"},
         "after": {"MCP-LIVE-ZA": "F09", "MCP-LIVE-ZB": "F02", "MCP-LIVE-ZC": "F09"}},
        prepare_finish_code_remap, stale=True),
    WriteCase(
        "apply_finish_code_remap", "MCP-LIVE-02 的 W01+W02 連續遞補為 W02+W03",
        "自訂文字屬性 MCP-LIVE/Wall Finish 可用於 Zone：ZA 為 W01+W02、ZB 為 W 04、ZC 為 W05。",
        {"code_properties": ["MCP-LIVE/Wall Finish"], "mapping": {"W01": "W02", "W02": "W03"}, "story": STORY_2},
        "對原值只查一次對照表：ZA 的 W01 改 W02、W02 改 W03，+ 保留，得 W02+W03（逐一取代會寫成 W03+W03）；"
        "ZB、ZC 沒有對照表裡的代碼，不變。", UNDO_ONE,
        {"preview": {"plan": [{"old": "W01+W02", "new": "W02+W03"}], "skipped": [], "unreadable": [],
                     "dry_run_failures": []},
         "before": {"MCP-LIVE-ZA": "W01+W02", "MCP-LIVE-ZB": "W 04", "MCP-LIVE-ZC": "W05"},
         "after": {"MCP-LIVE-ZA": "W02+W03", "MCP-LIVE-ZB": "W 04", "MCP-LIVE-ZC": "W05"}},
        prepare_finish_code_remap_joined, stale=True, case_id="apply_finish_code_remap_joined"),
    WriteCase(
        "apply_zone_numbering", "MCP-LIVE-02 的 Zone 用自訂屬性 MCP-LIVE/Finish 編號為 F01–F03",
        "接在裝修代碼案例之後執行：MCP-LIVE/Finish 的 ZA 為 F09、ZB 為 F02、ZC 為 F09。其他樓層的 Zone 沒有用 "
        "F01–F03。單獨執行時原值不同，會略過；要連同 apply_finish_code_remap 一起選。",
        {"story": STORY_2, "start_number": "F01", "number_property": "MCP-LIVE/Finish"},
        "順序和內建號碼案例相同：ZA、ZB、ZC。舊號碼要是 Finish 的值，不是內建號碼 201–203；ZB 已是 F02，"
        "只寫 ZA 與 ZC 兩筆。讀回用 Finish 屬性。", UNDO_ONE,
        {"preview": {"count": 3, "will_change": 2, "unchanged": 1, "range": ["F01", "F03"],
                     "plan": [{"old_number": "F09", "new_number": "F01"}, {"old_number": "F02", "new_number": "F02"},
                              {"old_number": "F09", "new_number": "F03"}],
                     "skipped": [], "conflicts": [], "number_unreadable": [], "dry_run_failures": []},
         "before": {"MCP-LIVE-ZA": "F09", "MCP-LIVE-ZB": "F02", "MCP-LIVE-ZC": "F09"},
         "after": {"MCP-LIVE-ZA": "F01", "MCP-LIVE-ZB": "F02", "MCP-LIVE-ZC": "F03"}},
        prepare_zone_numbering_property, stale=True, case_id="apply_zone_numbering_property"),
    WriteCase(
        "apply_command_batch", "批次：ZB 高度 3 → 3.4 m，並在 MCP-LIVE-02 建一個文字",
        "ZB 固定高度 3 m、無樓層連結；MCP-LIVE-02 為 index 1、標高 3 m，且是畫面上顯示的樓層；"
        "模型沒有內容為 MCP-LIVE-BATCH-NEW 的文字。",
        {"commands": "ModifyZones（ZB 高度 3.4）＋ CreateTexts（(12, 0, 3)、floorIndex 1）", "undo_name": BATCH_NAME},
        "新元件明寫 floorIndex 1，預覽的樓層應為 index 1、basis 為 written。套用後讀回高度，並找出新文字的樓層；"
        "套用結果應核對 1 個新元件的樓層（stories_checked），story_mismatch 與 story_unreadable 都是空的。",
        "在 Archicad 按一次復原（步驟名稱 MCP-LIVE batch）。",
        {"preview": {"success": True, "commands": ["ModifyZones", "CreateTexts"], "property_changes_total": 0,
                     "deletes": [], "new_elements": {
                         "current_story": story_row(1, STORY_2), "bound_to_current_story": False,
                         "stories": [{"commandIndex": 1, "command": "CreateTexts", "count": 1,
                                      "story": story_row(1, STORY_2), "basis": "written"}]}},
         "before": {"height_m": 3.0, "new_texts": []},
         "after": {"height_m": 3.4, "new_texts": [{"floorIndex": 1}]},
         "apply": {"stories_checked": 1, "story_mismatch": [], "story_unreadable": []}},
        prepare_command_batch, stale=True, story=STORY_2),
    WriteCase(
        "apply_beam_slab_alignment", "梁 MCP-LIVE-BEAM 升到樓板 MCP-LIVE-SLAB 底（樓板蓋過梁）",
        "MCP-LIVE-02 的水平梁 MCP-LIVE-BEAM (21,12)–(27,12)，高 0.6 m、錨點上緣、相對樓層高度 2.5 m；"
        "MCP-LIVE-03 的承重樓板 MCP-LIVE-SLAB (20,10)–(28,14)，厚 0.2 m、頂面對齊該樓層標高 6 m；"
        "上面蓋著非承重的完成面樓板 MCP-LIVE-FIN-1，厚 0.05 m、頂 6.05。",
        {"story": STORY_2, "max_gap_m": 1.0, "beam_guids": ["MCP-LIVE-BEAM"], "alignment": "slab_bottom",
         "load_bearing_only": True},
        "梁頂 = 3 + 2.5 = 5.5；板底 = 6 − 0.2 = 5.8；新的相對高度 = 5.8 − 3 = 2.8，位移 0.3 m。沿梁 9 點都在樓板內。"
        "承重樓板 6 片、完成面 2 片。前後都用 Get3DBoundingBoxes 核對梁頂與板底。", UNDO_ONE,
        {"preview": {"plan": [{"old_level_m": 2.5, "new_level_m": 2.8, "shift_m": 0.3, "beam_top_m": 5.5,
                               "slab": "MCP-LIVE-SLAB", "slab_bottom_m": 5.8, "basis": "slab_bottom",
                               "slabs": [{"slab": "MCP-LIVE-SLAB", "points": 9}]}],
                     "slab_filter": SLAB_COUNTS, "needs_decision": [], "skipped": [], "unchanged": 0, "unreadable": 0},
         "before": {"level_m": 2.5, "beam_top_m": 5.5, "slab_top_m": 6.0, "slab_bottom_m": 5.8},
         "after": {"level_m": 2.8, "beam_top_m": 5.8, "slab_top_m": 6.0, "slab_bottom_m": 5.8}},
        prepare_beam_slab("MCP-LIVE-BEAM", "MCP-LIVE-SLAB", 2.8, {"alignment": "slab_bottom", "load_bearing_only": True}),
        tolerance=0.001, stale=True),
    WriteCase(
        "apply_beam_slab_alignment", "梁 MCP-LIVE-BEAM-FLUSH 升到兩側結構樓板頂（樓板貼著梁邊）",
        "MCP-LIVE-02 的梁 MCP-LIVE-BEAM-FLUSH (21,22)–(27,22)，寬 0.3 m、高 0.6 m、錨點上緣置中、相對樓層高度 2.5 m；"
        "MCP-LIVE-03 的承重樓板 MCP-LIVE-SF-N、MCP-LIVE-SF-S 貼著梁的兩側，厚 0.2 m、頂 5.9；"
        "上面蓋著非承重的完成面樓板 MCP-LIVE-FIN-2，厚 0.05 m、頂 5.95。",
        {"story": STORY_2, "max_gap_m": 1.0, "beam_guids": ["MCP-LIVE-BEAM-FLUSH"], "alignment": "slab_top",
         "load_bearing_only": True},
        "梁側 = 22 ± 0.15，取樣在側面外 0.05 m（y = 22.2 與 21.8），兩側各 9 點都在樓板內；梁中線上沒有承重樓板。"
        "新的相對高度 = 5.9 − 3 = 2.9，位移 0.4 m。完成面的頂 5.95 不可被選到。", UNDO_ONE,
        {"preview": {"plan": [{"old_level_m": 2.5, "new_level_m": 2.9, "shift_m": 0.4, "beam_top_m": 5.5,
                               "slab_top_m": 5.9, "basis": "slab_top", "slabs": [{"points": 9}, {"points": 9}]}],
                     "slab_filter": SLAB_COUNTS, "needs_decision": [], "skipped": [], "unchanged": 0, "unreadable": 0},
         "before": {"level_m": 2.5, "beam_top_m": 5.5, "slab_top_m": 5.9, "slab_bottom_m": 5.7},
         "after": {"level_m": 2.9, "beam_top_m": 5.9, "slab_top_m": 5.9, "slab_bottom_m": 5.7}},
        prepare_beam_slab("MCP-LIVE-BEAM-FLUSH", "MCP-LIVE-SF-N", 2.9,
                          {"alignment": "slab_top", "load_bearing_only": True}),
        tolerance=0.001, stale=True, case_id="apply_beam_slab_alignment_flush"),
    WriteCase(
        "apply_beam_slab_alignment", "梁 MCP-LIVE-BEAM-STEP 兩側不同高，指定對齊南側樓板 MCP-LIVE-SS-S",
        "MCP-LIVE-02 的梁 MCP-LIVE-BEAM-STEP (21,32)–(27,32)，尺寸同上、相對樓層高度 2.5 m；"
        "MCP-LIVE-03 的承重樓板 MCP-LIVE-SS-N（頂 5.9）與 MCP-LIVE-SS-S（頂 5.7）貼著梁的兩側，厚 0.2 m。",
        {"story": STORY_2, "max_gap_m": 1.0, "beam_guids": ["MCP-LIVE-BEAM-STEP"], "alignment": "slab_top",
         "load_bearing_only": True, "target_slabs": {"MCP-LIVE-BEAM-STEP": "MCP-LIVE-SS-S"}},
        "使用者指定的樓板頂 5.7；新的相對高度 = 5.7 − 3 = 2.7，位移 0.2 m。", UNDO_ONE,
        {"preview": {"plan": [{"old_level_m": 2.5, "new_level_m": 2.7, "shift_m": 0.2, "beam_top_m": 5.5,
                               "slab": "MCP-LIVE-SS-S", "slab_top_m": 5.7, "basis": "slab_top", "chosen_by": "user"}],
                     "needs_decision": [], "skipped": [], "unchanged": 0, "unreadable": 0},
         "before": {"level_m": 2.5, "beam_top_m": 5.5, "slab_top_m": 5.7, "slab_bottom_m": 5.5},
         "after": {"level_m": 2.7, "beam_top_m": 5.7, "slab_top_m": 5.7, "slab_bottom_m": 5.5}},
        prepare_beam_slab("MCP-LIVE-BEAM-STEP", "MCP-LIVE-SS-S", 2.7,
                          {"alignment": "slab_top", "load_bearing_only": True}, named=True),
        tolerance=0.001, stale=True, case_id="apply_beam_slab_alignment_named_slab"),
    WriteCase(
        "apply_green_material_write", "牆 MCP-LIVE-DIM 的 GreenMaterial_Certified 設為是",
        "自訂是／否屬性 GreenMaterial_Certified 可用於牆，MCP-LIVE-DIM 的值為否。",
        {"element_guids": ["MCP-LIVE-DIM"], "certified": True},
        "一個元件、一個欄位，共寫 1 個值；讀回文字不分大小寫為 true。", UNDO_ONE,
        {"preview": {"elements": 1, "skipped_not_editable": [], "expired_licences": [], "writes": 1,
                     "dry_run_failures": [], "fields": [{"property": "GreenMaterial_Certified", "value": True}]},
         "before": {"certified": "false"}, "after": {"certified": "true"}},
        prepare_green_material, stale=True),
    WriteCase(
        "apply_green_material_write", "牆 MCP-LIVE-FW 換證並清空效期和 TVOC",
        "Mat1 證號為 MCP-LIVE-GBM，效期為民國109年1月1日，數字 TVOC 為 0.05，其他 Mat1 欄位未填。",
        {"slots": {"Mat1": {"CertNo": GREEN_REPLACEMENT}}},
        "證號換成 MCP-LIVE-GBM-NEW；另用 Tapir 有型別的讀值確認效期與 TVOC 均為 userUndefined。",
        "在 Archicad 復原 Replace green material certificates 一次。",
        {"preview": {"cleared_total": 2, "dry_run_failures": []},
         "before": {"cert_no": GREEN_CERT, "until": {"status": "normal", "value": GREEN_PAST, "is_default": False},
                    "tvoc": {"status": "normal", "value": 0.05, "is_default": False}},
         "after": {"cert_no": GREEN_REPLACEMENT,
                   "until": {"status": "userUndefined", "value": None, "is_default": False},
                   "tvoc": {"status": "userUndefined", "value": None, "is_default": False}}},
        prepare_green_replacement, min_tapir=(3, 2, 0), case_id="apply_green_material_replacement"),
    WriteCase(
        "apply_layer_visibility", "隱藏圖層 MCP-LIVE-HIDE",
        "圖層 MCP-LIVE-HIDE 目前顯示、上面沒有元件，其他圖層名稱不含這個字串。",
        {"hide_keywords": ["MCP-LIVE-HIDE"]},
        "只有一個圖層名稱符合關鍵字；讀回用 GetLayers 的 isHidden。",
        "圖層顯示不在復原清單，不要按 Ctrl+Z。在圖層設定把 MCP-LIVE-HIDE 改回顯示。",
        {"preview": {"window": "FloorPlan", "plan": [{"name": "MCP-LIVE-HIDE", "hide": True}], "conflicts": []},
         "before": {"hidden": False}, "after": {"hidden": True}},
        prepare_layer_visibility, stale=True),
    WriteCase(
        "apply_table_worksheet", "新工作圖 MCP-LIVE-TABLE（2 × 2 表格）",
        "沒有名稱 MCP-LIVE-TABLE 或 ID LIVE-T1 的視圖；線與文字工具的預設圖層在新工作圖中看得到。",
        dict(TABLE),
        "水平線 3 條、垂直線 3 條共 6 條；非空格 3 個；總寬 1 + 1 = 2 m，總高 0.5 × 2 = 1 m。"
        "每個文字以左下為錨點、不旋轉，在儲存格左下角往內 0.1 m。"
        "讀回用 GetDatabases 找工作圖，再讀其中的線與文字（含每個文字的座標、錨點、角度）。",
        "按兩次復原退掉線與文字。空的工作圖 MCP-LIVE-TABLE 會留下，要手動刪除。",
        {"preview": {"rows": 2, "lines": 6, "texts": 3, "size_m": [2.0, 1.0], "name_conflicts": [], "layer": None},
         "before": {"worksheets": 0, "lines": 0, "texts": []},
         "after": {"worksheets": 1, "lines": 6, "texts": [
             {"text": text, "x": x, "y": y, "anchor": "LeftBottom", "angle": 0.0}
             for text, x, y in (("1", 0.1, -0.9), ("A", 0.1, -0.4), ("B", 1.1, -0.4))]}},
        prepare_table, tolerance=0.000001, stale=True),
    WriteCase(
        "apply_height_ratio_drawings", "新工作圖 MCP-LIVE-HEIGHT（一條 8 m 道路、一棟 36 m 建築）",
        "沒有名稱 MCP-LIVE-HEIGHT 或 ID LIVE-H1 的視圖；線、文字與填充工具的預設圖層在新工作圖中看得到。基地、道路、建築都用座標，"
        "不需要模型元件。",
        dict(HEIGHT),
        "退縮 D = 4：3.6 × (8 + 4) = 43.2，差額 7.2。圖高 43.2 × 1.15 = 49.68，斜線水平長 49.68 ÷ 3.6 = 13.8。"
        "量體左右兩道牆各高 36。陰影深 36 ÷ 3.6 − 4 = 6，As = 10 × 6 = 60，上限 20 × 8 ÷ 2 = 80。"
        "讀回用 GetDatabases 找工作圖，再讀其中的填充（面積要是 60）、線與文字。把工作圖比例設成 1:200，目視文字有沒有互相壓到、"
        "填充有沒有蓋住線與文字、線的顏色與線型是不是預覽列的那些。",
        "按三次復原退掉文字、線與填充。空的工作圖 MCP-LIVE-HEIGHT 會留下，要手動刪除。",
        {"preview": {"name_conflicts": [], "layer": None, "simplified": None,
                     "review": {"worst_points": [{"D": 4.0, "art164": {"allowed": 43.2, "margin": 7.2}}],
                                "shadow": [{"As": 60.0, "limit": 80.0, "margin": 20.0}]},
                     "shadow_fills": [{"road": "S", "fills": 1, "holes": 0, "area": 60.0, "As": 60.0}]},
         "before": {"worksheets": 0, "slope": 0, "walls": 0, "margin": 0, "fills": [], "texts": []},
         "after": {"worksheets": 1, "slope": 1, "walls": 2, "margin": 1, "fills": [60.0],
                   "texts": sorted(HEIGHT_TEXTS)}},
        prepare_height_drawings, tolerance=0.000001, stale=True),
    WriteCase(
        "apply_place_views", "視圖 MCP-LIVE-PLAN 放到圖紙 MCP-LIVE-LAYOUT",
        "圖紙 MCP-LIVE-LAYOUT 是空的（沒有任何圖面）；視圖 MCP-LIVE-PLAN 存在。",
        {"layout": "LIVE-01 MCP-LIVE-LAYOUT", "views": ["LIVE MCP-LIVE-PLAN"], "columns": 1, "origin_x_m": 0.02,
         "origin_y_m": 0.02, "cell_width_m": 0.3, "cell_height_m": 0.2},
        "1 欄 1 列，左下角就是指定原點 (0.02, 0.02)。圖紙是空的，沒有跳過的格子；有圖時的跳格沒有測到。讀回用該圖紙資料庫內 Drawing 的 bounds。",
        "按一次復原。復原後 Archicad 可能停在圖紙視窗，請切回平面圖。",
        {"preview": {"plan": [{"view": "LIVE MCP-LIVE-PLAN", "cell": [0, 0], "position_m": xy(0.02, 0.02)}],
                     "skipped_cells": [], "unplaced": [], "already_on_layout": [], "drawings_already_on_layout": 0,
                     "scale": None, "grid": {"columns": 1, "rows": 1, "cell_m": [0.3, 0.2],
                                             "gaps_m": {"row": 0.015, "column": 0.01}}},
         "before": {"drawings": []}, "after": {"drawings": [{"x_min": 0.02, "y_min": 0.02}]}},
        prepare_place_views, tolerance=0.0001),
    WriteCase(
        "apply_curtain_panel_pattern", "帷幕牆 MCP-LIVE-CW 的 8 片面板改為類別 2",
        "MCP-LIVE-04 有單段直線帷幕牆 MCP-LIVE-CW (0,32)–(4,32)，高 2 m、分格 1 × 1 m、圖樣從起點開始；"
        "面板類別 1、2 都存在（名稱不要是純數字），8 片目前全是類別 1，沒有合併、刪除或斜框。",
        {"cw_guid": "MCP-LIVE-CW", "pattern": [["2"]]},
        "4 欄 × 2 列 = 8 片，全部由 1 改 2；分格單元是 1 × 1，只改單元內的一格。讀回逐片的 classIndex。", UNDO_ONE,
        {"preview": {"rows": 2, "cols": 4, "plan": [{"row": r, "col": c, "new_class_index": 2}
                                                    for r in range(2) for c in range(4)],
                     "unchanged": 0, "method": "pattern unit", "blocked": None},
         "before": {"classes": [1] * 8}, "after": {"classes": [2] * 8}},
        prepare_curtain_wall, stale=True),
    WriteCase(
        "apply_wall_sections", "牆 MCP-LIVE-SW 建剖面 MCP-LIVE-S01",
        "MCP-LIVE-04（標高 9 m）有直牆 MCP-LIVE-SW (0,20)–(6,20)，厚 0.2、高 3 m，牆上有一扇門；"
        "沒有名稱以 MCP-LIVE-S 開頭的剖面。",
        {"story": STORY_4, "wall_guids": ["MCP-LIVE-SW"], "name_prefix": "MCP-LIVE-S", "start_number": 1,
         "mode": "parallel", "offset_m": 0.5, "margin_m": 0.3, "height_margin_m": 0.5, "sort_order": "x_then_y",
         "column_tolerance_m": 0.5},
        "退距 0.5 + 0.2 = 0.7，線從 (-0.3, 19.3) 到 (6.3, 19.3)；深度 0.7 + 0.2 + 0.3 = 1.2；"
        "範圍 9 − 0.5 = 8.5 到 9 + 3 + 0.5 = 12.5。只有一道牆，中點 (3, 20)，第 1 欄；多道牆的先後次序沒有測到。讀回只核對專案對應表的名稱。",
        "按一次復原；其他附加元件可能多加復原步驟，按之前看「編輯」選單的步驟名稱。",
        {"preview": {"mode": "parallel", "sort_order": "x_then_y", "plan": [{
            "name": "MCP-LIVE-S01", "column": 1, "wall_midpoint": xy(3.0, 20.0), "start": xy(-0.3, 19.3),
                                                   "end": xy(6.3, 19.3), "depth_m": 1.2, "bottom_m": 8.5,
                                                   "top_m": 12.5}],
                     "skipped": [], "name_conflicts": [], "unreadable": 0},
         "before": {"sections": []}, "after": {"sections": ["MCP-LIVE-S01"]}},
        prepare_wall_sections, stale=True),
    WriteCase(
        "apply_wall_thickness_dimensions", "牆 MCP-LIVE-DIM 標一道牆厚",
        "MCP-LIVE-04 有單一材料直立直牆 MCP-LIVE-DIM (0,24)–(6,24)，厚 0.2、高 3 m，牆上還沒有牆厚標註。",
        {"story": STORY_4, "wall_guids": ["MCP-LIVE-DIM"], "position_ratio": 0.5},
        "標註點在參考線中點 (3, 24)，方向垂直牆 (0, 1)；單一材料牆的值等於牆厚 0.2。讀回用 GetDimensionData。",
        UNDO_ONE,
        {"preview": {"plan": [{"reference_point": xy(3.0, 24.0), "direction": xy(0.0, 1.0), "thickness_m": 0.2,
                               "expected_value_m": 0.2, "expected_basis": "wall_thickness"}],
                     "summary": {"walls": 1, "composite_walls": 0, "expected_value_unknown": 0},
                     "skipped": [], "unreadable": 0},
         "before": {"values": []}, "after": {"values": [0.2]}},
        prepare_wall_dimensions, tolerance=0.00001),
    WriteCase(
        "apply_room_clear_dimensions", "Zone 301 在兩道牆的內面之間標一道淨寬",
        "MCP-LIVE-03 有 Zone 301 (0,0)–(10,4) 與牆 MCP-LIVE-WW、MCP-LIVE-WE，都是單一材料直立直牆，厚 0.2、高 3 m，"
        "參考線在 x = -0.2 與 10.2 的那一面；兩道牆之間還沒有標註，南北兩側沒有牆。",
        {"story": STORY_3, "face": "finish", "zone_guids": ["MCP-LIVE-WALK"]},
        "Zone 中心 (5, 2)，標註線在旁邊 0.5 m，經過 (5, 1.5)。兩道牆的內面在 x = -0.2 + 0.2 = 0 與 10.2 - 0.2 = 10，"
        "淨寬 10.0。若面的編號 10、20 對調，會量到 10.4；若接到核心，單一材料牆讀回一樣，這個案例分不出來。"
        "南北沒有牆，另一個方向略過。讀回用 GetDimensionData 的值與兩端座標。",
        UNDO_ONE,
        {"preview": {"face": "finish", "plan": [{"direction_name": "X", "clear_m": 10.0, "zone_m": 10.0,
                                                 "reference_point": xy(5.0, 1.5), "direction": xy(1.0, 0.0)}],
                     "summary": {"zones": 1, "dimensions": 1, "zones_partly": 1}, "skipped": [{"direction": "Y"}]},
         "before": {"dimensions": []}, "after": {"dimensions": [{"value_m": 10.0, "ends_x": [0.0, 10.0]}]}},
        prepare_room_dimensions, tolerance=0.00001, stale=True),
    WriteCase(
        "apply_room_clear_dimensions", "Zone ZB 在兩支柱的面之間標一道淨寬",
        "MCP-LIVE-02 的 Zone ZB (5,6)–(9,9) 內有矩形柱 MCP-LIVE-RC1 中心 (5.2, 7.5)、MCP-LIVE-RC2 中心 (8.8, 7.5)，"
        "都是 0.4 × 0.4、高 3 m、不旋轉、沒有飾面；兩支柱之間還沒有標註。",
        {"story": STORY_2, "face": "finish", "zone_guids": ["MCP-LIVE-ZB"]},
        "Zone 中心 (7, 7.5)，標註線經過 (7, 7)。柱面在 x = 5.2 + 0.2 = 5.4 與 8.8 - 0.2 = 8.6，淨寬 3.2；Zone 本身寬 4。"
        "接在兩支柱靠標註線的角 (5.4, 7.3)、(8.6, 7.3) 的鎖點。這是標註能不能接上柱角的確認。",
        UNDO_ONE,
        {"preview": {"plan": [{"direction_name": "X", "clear_m": 3.2, "zone_m": 4.0, "reference_point": xy(7.0, 7.0),
                               "direction": xy(1.0, 0.0)}], "skipped": [{"direction": "Y"}]},
         "before": {"dimensions": []}, "after": {"dimensions": [{"value_m": 3.2, "ends_x": [5.4, 8.6]}]}},
        prepare_room_dimensions_columns, tolerance=0.00001, stale=True, case_id="apply_room_clear_dimensions_columns"),
    WriteCase(
        "apply_create_columns", "MCP-LIVE-04 建一支柱 MCP-LIVE-C1",
        "MCP-LIVE-04 為 index 3、標高 9 m；建材 MCP-LIVE-MATERIAL 存在；沒有 Element ID 為 MCP-LIVE-C1 的柱，"
        "MCP-LIVE-04 的 (10, 0) 50 mm 以內也沒有別的柱（上次執行後沒復原就會有，預覽會列為重複而不建）。",
        {"story": STORY_4, "columns": [{"x": 10.0, "y": 0.0, "width": 0.4, "depth": 0.5, "label": "MCP-LIVE-C1"}],
         "height_m": 3.0, "building_material": MATERIAL},
        "柱立在樓層標高 9 m、位置 (10, 0)、斷面 0.4 × 0.5、高 3 m、矩形。讀回用 GetDetailsOfElements。", UNDO_ONE,
        {"preview": {"story": {"index": 3, "name": STORY_4, "level_m": 9.0}, "count": 1, "height_m": 3.0,
                     "building_material": {"name": MATERIAL},
                     "plan_total": 1, "plan_listed": 1, "plan_omitted": 0, "to_create": 1, "not_created": 0,
                     "duplicates": [],
                     "sizes": [{"shape": "rectangular", "width_m": 0.4, "depth_m": 0.5, "height_m": 3.0, "count": 1}],
                     "plan": [{"x": 10.0, "y": 0.0, "width": 0.4, "depth": 0.5, "angle": 0.0, "round": False,
                               "id": "MCP-LIVE-C1"}]},
         "before": {"columns": []},
         "after": {"columns": [{"floorIndex": 3, "x": 10.0, "y": 0.0, "width_m": 0.4, "depth_m": 0.5,
                                "height_m": 3.0, "section": "Basic", "round": False}]}},
        prepare_columns, tolerance=0.0001),
    WriteCase(
        "apply_create_beams", "MCP-LIVE-04 建一支梁 MCP-LIVE-NB1",
        "MCP-LIVE-04 為 index 3、標高 9 m；建材 MCP-LIVE-MATERIAL 存在；沒有 Element ID 為 MCP-LIVE-NB1 的梁，"
        "MCP-LIVE-04 的 (10, 4)–(16, 4) 也沒有別的梁（上次執行後沒復原就會有，預覽會列為重複而不建）。",
        {"story": STORY_4, "beams": [{"start": xy(10.0, 4.0), "end": xy(16.0, 4.0), "id": "MCP-LIVE-NB1"}],
         "level_m": 3.0, "width_m": 0.3, "height_m": 0.6, "building_material": MATERIAL},
        "參考線高程 = 9 + 3 = 12 m，軸線 (10, 4)–(16, 4)，斷面 0.3 × 0.6。讀回用 GetDetailsOfElements。", UNDO_ONE,
        {"preview": {"count": 1, "reference_line_m": 12.0, "building_material": {"name": MATERIAL},
                     "plan_total": 1, "plan_listed": 1, "plan_omitted": 0, "to_create": 1, "not_created": 0,
                     "duplicates": [], "overlaps": [],
                     "sizes": [{"width_m": 0.3, "height_m": 0.6, "count": 1}],
                     "plan": [{"start": xy(10.0, 4.0), "end": xy(16.0, 4.0), "width": 0.3, "height": 0.6,
                               "id": "MCP-LIVE-NB1"}]},
         "before": {"beams": []},
         "after": {"beams": [{"floorIndex": 3, "start": xy(10.0, 4.0), "end": xy(16.0, 4.0), "width_m": 0.3,
                              "height_m": 0.6, "reference_line_m": 12.0}]}},
        prepare_beams, tolerance=0.0001),
    WriteCase(
        "apply_create_grids", "MCP-LIVE-04 建 4 條軸線",
        "MCP-LIVE-04 為 index 3 且沒有軸線；整個模型只有測試模型那 1 條軸線。",
        {"x_spacings_m": [5.0], "y_spacings_m": [4.0], "origin_x_m": 20.0, "origin_y_m": 0.0, "extension_m": 1.0,
         "story": STORY_4},
        "X 位置 20、25，Y 位置 0、4，兩端各延伸 1 m：水平線長 7 m、垂直線長 6 m。讀回用 GetGridElements。",
        UNDO_ONE,
        {"preview": {"story_index": 3, "to_create": 4, "not_created": 0, "existing_grid_elements": 1, "x_positions_m": [20.0, 25.0],
                     "y_positions_m": [0.0, 4.0],
                     "plan": [{"label": label, "start": xy(*a), "end": xy(*b)}
                              for label, (a, b) in zip(["1", "2", "A", "B"], GRID_LINES)]},
         "before": {"grids": []},
         "after": {"grids": [{"x": 19.0, "y": 0.0, "angle_deg": 0.0, "length_m": 7.0},
                             {"x": 19.0, "y": 4.0, "angle_deg": 0.0, "length_m": 7.0},
                             {"x": 20.0, "y": -1.0, "angle_deg": 90.0, "length_m": 6.0},
                             {"x": 25.0, "y": -1.0, "angle_deg": 90.0, "length_m": 6.0}]}},
        prepare_grids, tolerance=0.0001),
    WriteCase(
        "apply_facade_panels", "牆 MCP-LIVE-FW 右側建 6 片立面板",
        "Tapir 3.2.0 以上。MCP-LIVE-04 有直牆 MCP-LIVE-FW (0,28)–(4,28)，厚 0.2、高 3 m；該樓層沒有 Morph。",
        {"wall_guid": "MCP-LIVE-FW", "panel_width_m": 1.0, "panel_height_m": 1.0, "gap_m": 0.5, "side": "right",
         "face_offset_m": 0.2},
        "欄數 floor((4 + 0.5) / 1.5) = 3，列數 floor((3 + 0.5) / 1.5) = 2；左右餘量 0。右側即 −Y，"
        "板在 y 27.75–27.8、x 起點 0、1.5、3、z 起點 9、10.5。讀回用 Get3DBoundingBoxes。", UNDO_ONE,
        {"preview": {"grid": {"rows": 2, "cols": 3}, "side": "right", "face_offset_m": 0.2, "story_index": 3,
                     "warning": None, "to_create": 6, "not_created": 0, "panel_count": 6, "plan_total": 6, "plan_listed": 6, "plan_omitted": 0,
                     "sizes": [{"width_m": 1.0, "height_m": 1.0, "depth_m": 0.05, "count": 6}],
                     "plan": [{"row": r, "col": c, "depth_m": 0.05,
                               "base": {"x": 1.5 * c, "y": 27.8, "z": 9.0 + 1.5 * r},
                               "size": {"x": 1.0, "y": 0.05, "z": 1.0}} for r in range(2) for c in range(3)]},
         "before": {"panels": []},
         "after": {"panels": [{"x_min": x, "x_max": x + 1.0, "y_min": 27.75, "y_max": 27.8, "z_min": z,
                               "z_max": z + 1.0} for x, z in PANELS]}},
        prepare_facade, tolerance=0.001, min_tapir=(3, 2, 0)),
    # Last: the cases before it leave MCP-LIVE-04 in front, and none of them has to work with one more wall.
    WriteCase(
        "apply_command_batch", "批次：在 MCP-LIVE-04 建一道牆 MCP-LIVE-BW，牆底在樓層上方 0.5 m",
        "MCP-LIVE-04 為 index 3、標高 9 m，且是畫面上顯示的樓層；沒有 Element ID 為 MCP-LIVE-BW 的牆；"
        "牆工具的預設圖層看得到、沒有鎖定。",
        {"commands": "CreateWalls（(10, 12)–(14, 12)、floorIndex 3、zCoordinate 0.5、高 2 m）",
         "undo_name": BATCH_WALL_NAME},
        "寫了樓層時 zCoordinate 是相對該樓層的高度：牆底 = 9 + 0.5 = 9.5 m。若被當成絕對高程，牆底會在 0.5 m；"
        "若多加一次樓層標高，會在 18.5 m。套用後用 Get3DBoundingBoxes 的 zMin 讀牆底，不用工具自己的讀法。",
        "在 Archicad 按一次復原（步驟名稱 MCP-LIVE batch wall）。",
        {"preview": {"success": True, "commands": ["CreateWalls"], "deletes": [], "new_elements": {
            "current_story": story_row(3, STORY_4), "bound_to_current_story": False,
            "stories": [{"commandIndex": 0, "command": "CreateWalls", "count": 1, "story": story_row(3, STORY_4),
                         "basis": "written"}]},
                     "wall_elevations": {
                         "walls": [{"commandIndex": 0, "item": 0, "id": BATCH_WALL, "zCoordinate": 0.5,
                                    "story": story_row(3, STORY_4) | {"level_m": 9.0}, "bottom_elevation_m": 9.5}],
                         "walls_total": 1, "walls_omitted": 0,
                         "groups": [{"story": story_row(3, STORY_4) | {"level_m": 9.0}, "bottom_elevation_m": 9.5,
                                     "count": 1}]}},
         "before": {"walls": []}, "after": {"walls": [{"floorIndex": 3, "bottom_m": 9.5}]},
         "apply": {"stories_checked": 1, "story_mismatch": [], "story_unreadable": [], "wall_elevations_checked": 1,
                   "wall_elevation_mismatch": [], "wall_elevation_unverified": []}},
        prepare_batch_wall, tolerance=0.001, story=STORY_4, case_id="apply_command_batch_wall"),
)

# Not a write case: its apply has to be refused, see REJECTIONS.
GREEN_EXPIRED = WriteCase(
    "apply_green_material_write", "牆 MCP-LIVE-FW 重填同一張標章證號，不給效期",
    "自訂文字屬性 GreenMaterial_Mat1_CertNo、GreenMaterial_Mat1_ValidUntil 可用於牆；MCP-LIVE-FW 的證號為 "
    "MCP-LIVE-GBM、效期為民國109年1月1日。",
    {"element_guids": ["MCP-LIVE-FW"], "slots": {"Mat1": {"CertNo": GREEN_CERT}}},
    "沒給效期時沿用牆上既有的民國 109 年 1 月 1 日，已過期。", UNDO_ONE,
    {"preview": {}, "before": {"cert_no": "MCP-LIVE-GBM", "valid_until": GREEN_PAST}, "after": {}},
    prepare_green_expired)

GREEN_UNPARSED = WriteCase(
    "apply_green_material_write", "牆 MCP-LIVE-FW 預覽填入無法解析的效期",
    "自訂文字屬性 GreenMaterial_Mat1_ValidUntil 可用於牆，原效期為民國109年1月1日。",
    {"element_guids": ["MCP-LIVE-FW"], "slots": {"Mat1": {"ValidUntil": "日期待確認"}}},
    "預覽列一筆讀不懂的效期，未逐筆核准時套用拒絕。", UNDO_ONE,
    {"preview": {}, "before": {"valid_until": GREEN_PAST}, "after": {}},
    prepare_green_unparsed)

BY_TOOL = {case.tool: case for case in reversed(WRITE_CASES)}  # the first case of a tool stands for it


@dataclass(frozen=True)
class Rejection:
    """An apply that has to be refused without writing."""

    id: str
    preview_of: str  # the write case whose preview gives the token
    apply: str
    oracle: str
    extra_settings: bool = False
    expect: str = "no longer matches"
    own_case: WriteCase | None = None  # instead of the first write case of preview_of

    @property
    def source(self) -> WriteCase:
        return self.own_case or BY_TOOL[self.preview_of]

    @property
    def tools(self) -> list[str]:
        return [self.source.preview, self.apply]

    @property
    def preconditions(self) -> str:
        return self.source.preconditions + "（在寫入案例之前執行）"


@dataclass(frozen=True)
class PreviewRejection:
    """A preview that has to refuse before anything is sent, a trial run included."""

    id: str
    preview: str
    inputs: dict
    absent_story: int | None  # the index the project must not have
    preconditions: str
    oracle: str
    expect: str

    @property
    def tools(self) -> list[str]:
        return [self.preview]


REJECTIONS = (
    Rejection("reject_extra_settings", "apply_zone_heights", "apply_zone_heights",
              "經 MCP server 呼叫套用時多給 story 與 rules：應在詢問 Archicad 之前就拒絕。",
              extra_settings=True, expect="does not take"),
    Rejection("reject_other_tool_token", "apply_text_edits", "apply_zone_heights",
              "把文字修改預覽的憑證交給 Zone 高度套用：應拒絕，文字與高度都不變。"),
    Rejection("reject_batch_token", "apply_zone_heights", "apply_command_batch",
              "把 Zone 高度預覽的憑證交給批次套用：應拒絕，高度不變。"),
    PreviewRejection(
        "reject_batch_unknown_story", "preview_command_batch",
        {"commands": [{"command": "CreateWalls", "parameters": {"wallsData": [
            {"begCoordinate": xy(10.0, 12.0), "endCoordinate": xy(14.0, 12.0), "floorIndex": 99}]}}]},
        99, "專案沒有 index 99 的樓層。（在寫入案例之前執行）",
        "批次建牆寫了不存在的樓層 index 99：預覽應在試跑前拒絕，不送出試跑或寫入，牆的數量不變。",
        "floorIndex is 99, which is no story of this project"),
    PreviewRejection(
        "reject_green_past_as_of", "preview_green_material_write",
        {"element_guids": ["MCP-LIVE-DIM"], "certified": True, "as_of": "2020-01-01"},
        None, "無，不讀任何元件。（在寫入案例之前執行）",
        "寫入用的 as_of 早於今天：預覽應在讀取元件與試跑之前拒絕。", "is before today"),
    Rejection("reject_green_existing_expired", "apply_green_material_write", "apply_green_material_write",
              "重填同一證號、沒給效期，牆上既有效期已過期。未核准就套用應拒絕，證號與效期都不變。",
              expect="Expired licences", own_case=GREEN_EXPIRED),
    Rejection("reject_green_unparsed", "apply_green_material_write", "apply_green_material_write",
              "無法解析的效期沒有逐筆核准，套用應拒絕，牆上效期不變。",
              expect="Unparsed validity", own_case=GREEN_UNPARSED),
)
