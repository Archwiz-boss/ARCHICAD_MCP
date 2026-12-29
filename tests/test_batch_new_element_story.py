"""New elements name their story, or the batch is refused before the trial run. After the write the story of every
new element is read back and compared. Doors, windows and copies have no story field and stay bound to the story of the
preview."""
import asyncio

import pytest
from fake_archicad import FakeArchicad, g
from mcp.server.mcpserver.exceptions import ToolError

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools import batch

WALL = g(1)
XY, XYZ = {"x": 1.0, "y": 2.0}, {"x": 1.0, "y": 2.0, "z": 3.2}
# command: (list, story field, an item that names no story) as Tapir 3.0.0 and 3.2.0 read them
CREATE = {
    "CreateArcs": ("arcsData", "floorInd", {"origin": XY}),
    "CreateBeams": ("beamsData", "floorIndex", {"zCoordinate": 3.2}),
    "CreateCircles": ("circlesData", "floorInd", {"origin": XY}),
    "CreateColumns": ("columnsData", "floorIndex", {"coordinates": XYZ}),
    "CreateHatches": ("hatchesData", "floorInd", {}),
    "CreateHotspots": ("hotspotsData", "floorInd", {}),
    "CreateLamps": ("lampsData", "floorIndex", {"coordinates": XYZ}),
    "CreateLineElements": ("linesData", "floorInd", {}),
    "CreateMeshes": ("meshesData", "floorIndex", {"level": 3.2}),
    "CreateMorphs": ("morphsData", "floorIndex", {"basePoint": XYZ}),
    "CreateObjects": ("objectsData", "floorIndex", {"coordinates": XYZ}),
    "CreatePolylines": ("polylinesData", "floorInd", {}),
    "CreateShells": ("shellsData", "floorIndex", {}),
    "CreateSlabs": ("slabsData", "floorIndex", {"level": 3.2}),
    "CreateSplines": ("splinesData", "floorInd", {}),
    "CreateTexts": ("textsData", "floorIndex", {"coordinate": XYZ}),
    "CreateWalls": ("wallsData", "floorIndex", {"begCoordinate": XY}),
    "CreateZones": ("zonesData", "floorIndex", {"name": "A"}),
}
OPENINGS = {"CreateDoors": "doorsData", "CreateWindows": "windowsData"}
REFERENCE = {"resultOf": {"commandIndex": 0, "path": "elements[0].floorIndex"}}
STORIES = {0: "1F", 1: "2F", 2: "3F"}


def cmd(name, *items, key=None):
    return {"command": name, "parameters": {key or CREATE[name][0]: list(items)}}


def item(name, **extra):
    return CREATE[name][2] | extra


def on(name, story, **extra):
    """An item of this command that names its story in the field Tapir reads."""
    return item(name, **{CREATE[name][1]: story}, **extra)


def label(index):
    return {"index": index, "name": STORIES[index]}


def put(gw, row, story):
    """As Archicad does: the new element is on the story its item names."""
    element = gw.elements.get(row["elementId"]["guid"])
    if element is not None and story is not None:
        element["floorIndex"] = story
    return row


def stored(item):
    """What the fake keeps of a new element. The link is left out: the fake reads one back only in the form Tapir
    reports for an existing element. The bottom offset is what Tapir makes of a wall's zCoordinate."""
    return {key: value for key, value in item.items() if key != "linkToSettings"} | {
        "bottomOffset": item.get("zCoordinate", 0.0)}


def model():
    """A project with three stories, 2F current, and a wall on 2F. New elements land on the story their item names,
    doors and windows on the story their host wall is on at that moment."""
    gw = FakeArchicad()
    for index, name in STORIES.items():
        gw.add_story(index, name, 3.0 * index)
    gw.shown_story = 1
    gw.add_element(WALL, "Wall", 1)
    for name, (key, field, _) in CREATE.items():
        setattr(gw, "_t_" + name, lambda p, key=key, name=name, field=field: {"elements": [
            put(gw, gw._created(name, stored(d)), d.get(field)) for d in p.get(key) or []]})
    for name in OPENINGS:
        setattr(gw, "_t_" + name, lambda p: {"elements": [
            put(gw, gw._created("Door"), gw.elements[d["ownerWallId"]["guid"].lower()]["floorIndex"])
            for d in next(iter(p.values()))]})
    for name in ("MoveElements", "ElevateElements", "RotateElements", "MirrorElements"):
        setattr(gw, "_t_" + name, lambda p: {"executionResults": [{"success": True}]})
    return gw


def preview(gw, commands):
    result = batch.preview_command_batch_impl(gw, 1, commands)
    assert result["success"]
    return result


def written(gw):
    return sum(not b.get("dryRun") for b in getattr(gw, "batches", []))


def refused(gw, commands, token, match=r"(?s)2F \(index 1\).*1F \(index 0\).*preview again"):
    with pytest.raises(ArchicadDataError, match=match):
        batch.apply_command_batch_impl(gw, 1, token)
    assert written(gw) == 0


def bound(commands):
    gw = model()
    result = preview(gw, commands)
    assert result["new_elements"]["bound_to_current_story"]
    gw.shown_story = 0
    refused(gw, commands, result["plan_token"])
    gw.shown_story = 1
    refused(gw, commands, result["plan_token"], "plan_token")  # used up by the refusal
    assert batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"])["written"]


def free(commands):
    gw = model()
    result = preview(gw, commands)
    assert not result["new_elements"]["bound_to_current_story"]
    gw.shown_story = 0
    return batch.apply_command_batch_impl(gw, 1, result["plan_token"])


def applied(commands, gw=None):
    gw = gw or model()
    return batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"])


WALL_Z = "zCoordinate is the height above the written story"


@pytest.mark.parametrize("name", ["CreateWalls", "CreateBeams"])
def test_walls_are_told_what_zcoordinate_counts_from(name):
    """With floorIndex written, Tapir takes a wall's zCoordinate from that story; the story read-back cannot see
    a wrong height, so the refusal that asks for the field and the preview both say it."""
    assert (WALL_Z in not_previewed([cmd(name, item(name))], "no story is written")) == (name == "CreateWalls")
    assert (WALL_Z in preview(model(), [cmd(name, on(name, 1))])["note"]) == (name == "CreateWalls")


def not_previewed(commands, match, gw=None):
    """The preview refuses and nothing reaches Archicad, not even the trial run."""
    gw = gw or model()
    with pytest.raises(ArchicadDataError, match=match) as caught:
        batch.preview_command_batch_impl(gw, 1, commands)
    assert not getattr(gw, "batches", [])
    return str(caught.value)


def test_every_command_that_creates_elements_is_covered():
    others = {"CreateClassificationItems", "CreateClassificationSystems", "CreateLayers", "CreatePropertyDefinitions",
              "CreatePropertyGroups"}
    assert {c for c in batch.BATCH_COMMANDS if c.startswith("Create")} == set(CREATE) | set(OPENINGS) | others
    assert {name: (key, field) for name, (key, field, _) in CREATE.items()} | {
        name: (key, None) for name, key in OPENINGS.items()} == batch._NEW_ELEMENTS


# -- Rule 1: a new element names its story, or the preview refuses before the trial run --

@pytest.mark.parametrize("name", CREATE)
def test_a_new_element_without_a_story_is_refused_before_the_trial_run(name):
    key, field, _ = CREATE[name]
    text = not_previewed([cmd("MoveElements", {"elementId": {"guid": WALL}}, key="elementsWithMoveVectors"),
                          cmd(name, on(name, 1), item(name))], "no story is written")
    named = " ('A')" if name == "CreateZones" else ""  # a Zone item has a name, which the refusal quotes
    assert f"Command 1 ({name}), {key}[1]{named}: no story is written. Add {field} with the story index." in text
    assert f"{key}[0]" not in text and "Command 0" not in text  # only the item that names no story
    assert "Nothing was run" in text and "get_stories" in text and "preview again" in text


@pytest.mark.parametrize("name", CREATE)
def test_with_a_story_the_same_batch_is_previewed_and_applies_after_a_story_switch(name):
    """The counterpart of the refusal: the rule asks for the story field and nothing else."""
    out = free([cmd(name, on(name, 2), on(name, 0))])
    assert out["success"] and out["verification"] == "checked" and out["stories_checked"] == 2


@pytest.mark.parametrize("name", CREATE)
def test_the_story_field_of_another_command_does_not_count(name):
    field = CREATE[name][1]
    other = {"floorInd": "floorIndex", "floorIndex": "floorInd"}[field]
    assert f"Add {field} with the story index" in not_previewed([cmd(name, item(name, **{other: 2}))], "no story")


@pytest.mark.parametrize("value", [True, "1", 0.5, 1.0, [1], {}, REFERENCE])
def test_only_a_whole_number_written_in_the_batch_is_a_story(value):
    text = not_previewed([cmd("CreateWalls", item("CreateWalls", floorIndex=value))], "whole number")
    assert "Command 0 (CreateWalls), wallsData[0]: floorIndex is " in text and "not a reference or a text" in text


def test_an_empty_story_field_is_no_story():
    not_previewed([cmd("CreateWalls", item("CreateWalls", floorIndex=None))], r"wallsData\[0\]: no story is written")


@pytest.mark.parametrize("floor", [2, 2.0])
def test_a_zone_takes_a_whole_number_in_either_form(floor):
    """Tapir declares the floorIndex of a Zone as a number, so 2.0 is the story 2 there and nowhere else."""
    out = applied([cmd("CreateZones", item("CreateZones", floorIndex=floor))])
    assert out["success"] and out["stories_checked"] == 1
    not_previewed([cmd("CreateZones", item("CreateZones", floorIndex=2.5))], "whole number")


@pytest.mark.parametrize("parameters, message", [
    ({"wallsData": REFERENCE}, "wallsData is not a list written in the batch"),
    ({"wallsData": {"floorIndex": 1}}, "wallsData is not a list written in the batch"),
    ({"other": [{"floorIndex": 1}]}, "wallsData is not a list written in the batch"),
    (REFERENCE, "wallsData is not a list written in the batch"),
    (None, "wallsData is not a list written in the batch"),
    ({"wallsData": [REFERENCE]}, r"wallsData\[0\]: the new element is not written out"),
    ({"wallsData": [{"floorIndex": 1} | REFERENCE]}, r"wallsData\[0\]: the new element is not written out"),
    ({"wallsData": ["x"]}, r"wallsData\[0\]: the new element is not written out"),
])
def test_what_cannot_be_read_is_refused(parameters, message):
    text = not_previewed([{"command": "CreateWalls", "parameters": parameters}], message)
    assert "Command 0 (CreateWalls)" in text and "floorIndex" in text


def test_an_empty_list_creates_nothing_and_is_not_refused():
    assert "new_elements" not in preview(model(), [cmd("CreateWalls")])


def test_the_refusal_names_the_element_by_its_id_or_name():
    text = not_previewed([cmd("CreateWalls", item("CreateWalls", id="W-01")),
                          cmd("CreateZones", item("CreateZones"))], "no story")
    assert "Command 0 (CreateWalls), wallsData[0] ('W-01'): no story is written" in text
    assert "Command 1 (CreateZones), zonesData[0] ('A'): no story is written" in text


def test_the_refusal_lists_ten_items_and_counts_the_rest():
    text = not_previewed([cmd("CreateArcs", *[item("CreateArcs")] * 12)], "no story")
    assert "arcsData[9]" in text and "arcsData[10]" not in text and "And 2 more." in text


def test_one_item_without_a_story_refuses_the_whole_batch():
    gw = model()
    not_previewed([cmd("CreateWalls", on("CreateWalls", 1)), cmd("CreateArcs", item("CreateArcs"))],
                  r"Command 1 \(CreateArcs\), arcsData\[0\]", gw)
    assert len(gw.elements) == 1


@pytest.mark.parametrize("tool, extra", [("preview_command_batch", {})])
def test_the_story_is_asked_for_before_the_gateway(tool, extra):
    asked = []
    mcp_server = build_server(lambda: (asked.append(1), model())[1])
    with pytest.raises(ToolError, match="no story is written"):
        asyncio.run(mcp_server.call_tool(tool, {"port": 1, "commands": [cmd("CreateWalls", item("CreateWalls"))]} | extra))
    assert asked == []


def test_without_the_rule_an_unnamed_story_would_reach_archicad(monkeypatch):
    """Nothing else stops such a batch: with the rule switched off, the trial run and the write both happen, and the
    read-back is all that is left to say that no story was written."""
    monkeypatch.setattr(batch, "_refuse_unwritten_stories", lambda commands: None)
    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls"))]
    out = batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"])
    assert written(gw) == 1 and not out["success"] and out["verification"] == "unverified"
    assert out["story_unreadable"][0]["reason"] == "No story was written for this new element."


# -- Rule 2: doors and windows have no story field; the host wall decides and is bound --

@pytest.mark.parametrize("name", OPENINGS)
def test_doors_and_windows_are_bound_to_the_story_of_the_preview(name):
    bound([cmd(name, {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key=OPENINGS[name])])


@pytest.mark.parametrize("name", OPENINGS)
@pytest.mark.parametrize("change", ["geometry", "story", "unreadable"])
def test_opening_previews_the_host_and_refuses_if_the_wall_changed(name, change):
    gw = model()
    gw.elements[WALL]["details"]["begCoordinate"] = {"x": 1.0, "y": 0.0}
    commands = [cmd(name, {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key=OPENINGS[name])]
    result = preview(gw, commands)
    assert result["elements"][0]["guid"] == WALL
    opening = result["new_elements"]["stories"][0]
    assert opening["owner_wall_guid"] == WALL and opening["story"] == label(1) and opening["basis"] == "owner_wall"
    if change == "geometry":
        gw.elements[WALL]["details"]["begCoordinate"]["x"] += 1
    elif change == "story":
        gw.elements[WALL]["floorIndex"] = 0
    else:
        gw.failing.add("GetDetailsOfElements")
    refused(gw, commands, result["plan_token"], "(?i)preview again")


@pytest.mark.parametrize("owner", [
    {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}},
    {"guid": {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}}},
])
def test_new_host_wall_is_referenced_by_command_without_claiming_a_story(owner):
    commands = [
        cmd("CreateWalls", on("CreateWalls", 1)),
        cmd("CreateDoors", {"ownerWallId": owner, "centerOffset": 1.0}, key="doorsData"),
    ]
    result = preview(model(), commands)
    opening = result["new_elements"]["stories"][1]
    assert opening["basis"] == "owner_wall_command" and opening["owner_wall_command_index"] == 0
    assert opening["story"] is None and "not checked" in result["note"]
    assert "command 1" in result["note"] and "command 0 (CreateWalls)" in result["note"]
    assert "read back after the write" in result["note"]


@pytest.mark.parametrize("owner", [{}, {"guid": 5}, {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}},
                                   {"resultOf": {"commandIndex": 0, "path": "elements[0]"}}, None])
def test_an_undeterminable_host_is_refused_by_the_preview(owner):
    commands = [cmd("CreateSlabs", on("CreateSlabs", 1)),
                cmd("CreateDoors", {"ownerWallId": owner, "centerOffset": 1.0}, key="doorsData")]
    not_previewed(commands, "host wall")


@pytest.mark.parametrize("parameters", [{"doorsData": REFERENCE}, {"doorsData": [REFERENCE]}, {"doorsData": ["x"]}, None])
def test_an_opening_that_is_not_written_out_is_refused(parameters):
    not_previewed([{"command": "CreateDoors", "parameters": parameters}], "host wall")


def test_the_host_is_asked_for_before_the_gateway():
    asked = []
    mcp_server = build_server(lambda: (asked.append(1), model())[1])
    with pytest.raises(ToolError, match="host wall"):
        asyncio.run(mcp_server.call_tool("preview_command_batch", {"port": 1, "commands": [
            cmd("CreateDoors", {"centerOffset": 1.0}, key="doorsData")]}))
    assert asked == []


DOOR = cmd("CreateDoors", {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key="doorsData")
WINDOW = cmd("CreateWindows", {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key="windowsData")
TO_1F = {"command": "SetDetailsOfElements", "parameters": {"elementsWithDetails": [
    {"elementId": {"guid": WALL.lower()}, "details": {"floorIndex": 0}}]}}


def move(guid=WALL, **extra):
    return cmd("MoveElements", {"elementId": {"guid": guid}, "moveVector": {"x": 1.0, "y": 0.0}} | extra,
               key="elementsWithMoveVectors")


def host_model():
    gw = model()
    for name in ("SetDetailsOfElements", "ModifyWalls", "SetClassificationsOfElements"):
        setattr(gw, "_t_" + name, lambda p: {"executionResults": [{"success": True}]})
    return gw


def moving_model():
    """SetDetailsOfElements really changes the story here, as a batch that moves a wall to another story does."""
    gw = host_model()

    def set_details(p):
        for row in p["elementsWithDetails"]:
            gw.elements[row["elementId"]["guid"].lower()]["floorIndex"] = row["details"]["floorIndex"]
        return {"executionResults": [{"success": True}]}

    gw._t_SetDetailsOfElements = set_details
    return gw


@pytest.mark.parametrize("opening", [DOOR, WINDOW])
@pytest.mark.parametrize("change", [
    TO_1F, move(), move(copy=False),
    cmd("ElevateElements", {"elementId": {"guid": WALL}, "elevation": 1.0}, key="elementsWithElevations"),
    cmd("ModifyWalls", {"elementId": {"guid": WALL}, "floorIndex": 0}, key="wallsData"),
])
def test_a_host_wall_changed_earlier_in_the_batch_gives_no_story(change, opening):
    result = preview(host_model(), [change, opening])
    row = result["new_elements"]["stories"][0]
    assert row["story"] is None and row["basis"] == "owner_wall_changed"
    assert row["owner_wall_guid"] == WALL and row["owner_wall_changed_by_command_indexes"] == [0]
    assert "owner_wall_command_index" not in row
    assert f"decided by command 0 ({change['command']}) and was not checked" in result["note"]


def test_every_earlier_command_that_changes_the_host_wall_is_named():
    result = preview(host_model(), [TO_1F, cmd("CreateArcs", on("CreateArcs", 1)), move(), DOOR])
    row = result["new_elements"]["stories"][-1]
    assert row["story"] is None and row["owner_wall_changed_by_command_indexes"] == [0, 2]
    assert "decided by command 0 (SetDetailsOfElements) and command 2 (MoveElements) and was not checked" in result["note"]


def test_a_host_wall_changed_through_a_reference_gives_no_story():
    gw = host_model()
    gw._t_SetClassificationsOfElements = lambda p: {"elements": [{"elementId": {"guid": WALL}}]}
    commands = [{"command": "SetClassificationsOfElements", "parameters": {"elementClassifications": []}},
                move({"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}}), DOOR]
    row = preview(gw, commands)["new_elements"]["stories"][0]
    assert row["story"] is None and row["owner_wall_changed_by_command_indexes"] == [1]


@pytest.mark.parametrize("before", [
    cmd("SetClassificationsOfElements", {"elementId": {"guid": WALL}}, key="elementClassifications"),
    move(copy=True),  # the copy is a new wall, the source stays
    move(g(2)),
    WINDOW,
])
def test_a_command_that_leaves_the_host_wall_in_place_keeps_its_story(before):
    gw = host_model()
    gw.add_element(g(2), "Wall", 1)
    result = preview(gw, [before, DOOR])
    row = result["new_elements"]["stories"][-1]
    assert row["basis"] == "owner_wall" and row["story"] == label(1)


def details(guid, **extra):
    return {"command": "SetDetailsOfElements", "parameters": {"elementsWithDetails": [
        {"elementId": guid, "details": extra or {"floorIndex": 2}}]}}


def made(index, n=0):
    return {"resultOf": {"commandIndex": index, "path": f"elements[{n}].elementId"}}


@pytest.mark.parametrize("opening", [DOOR, WINDOW])
@pytest.mark.parametrize("before, after, indexes", [([], [TO_1F], [1]), ([move()], [TO_1F], [0, 2]),
                                                    ([], [TO_1F, move()], [1, 2])])
def test_a_host_wall_changed_by_any_command_of_the_batch_gives_no_story(opening, before, after, indexes):
    result = preview(host_model(), [*before, opening, *after])
    row = result["new_elements"]["stories"][0]
    assert row["story"] is None and row["basis"] == "owner_wall_changed"
    assert row["owner_wall_changed_by_command_indexes"] == indexes
    assert all(f"command {i} (" in result["note"].split("decided by")[1].split("was not checked")[0] for i in indexes)


@pytest.mark.parametrize("name", CREATE)
def test_a_new_element_changed_later_in_the_batch_gives_no_story(name):
    commands = [cmd(name, on(name, 1)), details(made(0))]
    result = preview(host_model(), commands)
    row, = result["new_elements"]["stories"]
    assert row["story"] is None and row["basis"] == "changed_in_batch" and row["changed_by_command_indexes"] == [1]
    assert "decided by command 1 (SetDetailsOfElements) and was not checked" in result["note"]


@pytest.mark.parametrize("change", [
    details(made(0), layerIndex=3),  # what leaves the story alone has not been established for every type
    cmd("ElevateElements", {"elementId": made(0), "elevation": 1.0}, key="elementsWithElevations"),
    move({"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}}),
])
def test_any_change_of_a_new_element_gives_no_story(change):
    row, = preview(host_model(), [cmd("CreateWalls", on("CreateWalls", 1)), change])["new_elements"]["stories"]
    assert row["story"] is None and row["changed_by_command_indexes"] == [1]


def test_only_the_changed_new_element_loses_its_story_and_all_commands_are_named():
    wall = on("CreateWalls", 1)
    commands = [cmd("CreateWalls", wall, wall, wall), details(made(0, 1)), move(g(2)),
                move({"resultOf": {"commandIndex": 0, "path": "elements[1].elementId.guid"}})]
    gw = host_model()
    gw.add_element(g(2), "Wall", 1)
    rows = preview(gw, commands)["new_elements"]["stories"]
    assert [(r["count"], r["basis"], r["story"] and r["story"]["index"], r.get("changed_by_command_indexes"))
            for r in rows] == [(2, "written", 1, None), (1, "changed_in_batch", None, [1, 3])]


def test_answers_that_do_not_match_the_items_give_no_story_to_any_of_them():
    gw = host_model()
    gw._t_CreateWalls = lambda p: {"elements": [gw._created("Wall")]}
    wall = on("CreateWalls", 1)
    row, = preview(gw, [cmd("CreateWalls", wall, wall), details(made(0))])["new_elements"]["stories"]
    assert row["count"] == 2 and row["story"] is None


@pytest.mark.parametrize("last", ["door", "change"])
def test_every_command_that_changes_a_new_host_wall_is_named(last):
    door = cmd("CreateDoors", {"ownerWallId": made(0), "centerOffset": 1.0}, key="doorsData")
    rest = [details(made(0)), door] if last == "door" else [door, details(made(0))]
    index = 1 if last == "door" else 2
    result = preview(host_model(), [cmd("CreateWalls", on("CreateWalls", 1)), *rest])
    wall, opening = result["new_elements"]["stories"]
    assert wall["story"] is None and wall["changed_by_command_indexes"] == [index]
    assert opening["story"] is None and opening["basis"] == "owner_wall_command"
    assert opening["owner_wall_command_index"] == 0 and opening["owner_wall_changed_by_command_indexes"] == [index]
    assert f"decided by command 0 (CreateWalls) and command {index} (SetDetailsOfElements) and was not checked" \
        in result["note"]


def test_a_new_opening_changed_later_gives_no_story():
    row, = preview(host_model(), [DOOR, details(made(0))])["new_elements"]["stories"]
    assert row["story"] is None and row["basis"] == "changed_in_batch"
    assert row["owner_wall_guid"] == WALL and row["changed_by_command_indexes"] == [1]


@pytest.mark.parametrize("after", [
    cmd("SetClassificationsOfElements", {"elementId": made(0)}, key="elementClassifications"),
    move({"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}}, copy=True),
])
def test_a_command_that_leaves_a_new_element_in_place_keeps_its_story(after):
    rows = preview(host_model(), [cmd("CreateWalls", on("CreateWalls", 1)), after])["new_elements"]["stories"]
    assert rows[0]["basis"] == "written" and rows[0]["story"] == label(1)


def test_a_host_wall_changed_in_the_batch_is_still_bound():
    gw = host_model()
    commands = [TO_1F, DOOR]
    token = preview(gw, commands)["plan_token"]
    gw.elements[WALL]["floorIndex"] = 2
    refused(gw, commands, token, "preview again")


@pytest.mark.parametrize("opening", [DOOR, WINDOW])
def test_the_refusal_names_the_host_wall_and_its_stories(opening):
    gw = model()
    token = preview(gw, [opening])["plan_token"]
    gw.elements[WALL]["floorIndex"] = 0
    refused(gw, [opening], token,
            rf"wall {WALL} was on 2F \(index 1\) at preview and is on 1F \(index 0\) now\. .*preview again")
    refused(gw, [opening], token, "plan_token is used")


def test_the_refusal_names_only_the_host_wall_that_moved():
    gw = model()
    gw.add_element(g(2), "Wall", 2)
    commands = [DOOR, cmd("CreateWindows", {"ownerWallId": {"guid": g(2)}, "centerOffset": 1.0}, key="windowsData")]
    token = preview(gw, commands)["plan_token"]
    gw.elements[g(2)]["details"]["begCoordinate"] = {"x": 5.0, "y": 0.0}
    with pytest.raises(ArchicadDataError) as error:
        batch.apply_command_batch_impl(gw, 1, token)
    assert (f"wall {g(2)} was on 3F (index 2) at preview and is on 3F (index 2) now, but was moved or changed"
            in str(error.value))
    assert WALL not in str(error.value) and written(gw) == 0


def test_the_refusal_names_the_host_wall_when_other_things_changed_too():
    gw = model()
    gw.add_element(g(2), "Wall", 1)
    commands = [move(g(2)), DOOR, cmd("CreateWalls", on("CreateWalls", 1))]
    token = preview(gw, commands)["plan_token"]
    gw.elements[WALL]["floorIndex"] = gw.elements[g(2)]["floorIndex"] = 0
    refused(gw, commands, token, rf"wall {WALL} was on 2F")


@pytest.mark.parametrize("other", [WINDOW, move()])
def test_another_batch_is_refused_without_blaming_the_host_wall(other):
    """Apply takes no commands, so another batch cannot be run on this token: the server refuses the call before
    anything is read, and so without a word about the host wall. The token still belongs to its own batch."""
    gw = model()
    token = preview(gw, [DOOR])["plan_token"]
    gw.elements[WALL]["floorIndex"] = 0
    with pytest.raises(ToolError) as caught:
        asyncio.run(build_server(lambda: gw).call_tool(
            "apply_command_batch", {"port": 1, "plan_token": token, "commands": [other]}))
    assert "apply_command_batch does not take commands" in str(caught.value) and "wall" not in str(caught.value)
    assert written(gw) == 0
    refused(gw, [DOOR], token, rf"wall {WALL} was on 2F")


@pytest.mark.parametrize("name", OPENINGS)
def test_a_host_wall_is_not_reported_as_unchanged(name):
    out = applied([cmd(name, {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key=OPENINGS[name])])
    assert out["verification"] == "checked" and len(out["created"]) == 1
    assert WALL not in out["no_visible_change"]


def test_a_host_wall_that_is_also_modified_is_still_compared():
    commands = [cmd("CreateDoors", {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key="doorsData"),
                cmd("MoveElements", {"elementId": {"guid": WALL}, "copy": False}, key=EDIT["MoveElements"])]
    assert WALL in applied(commands)["no_visible_change"]


# -- Rule 3: what stays bound to the current story --

EDIT = {"MoveElements": "elementsWithMoveVectors", "ElevateElements": "elementsWithElevations",
        "RotateElements": "elementsWithRotations", "MirrorElements": "elementsWithMirrorAxes"}


@pytest.mark.parametrize("name", EDIT)
def test_copies_are_bound_and_moves_are_not(name):
    row = {"elementId": {"guid": WALL}}
    gw, commands = model(), [cmd(name, row, row | {"copy": False}, key=EDIT[name])]
    token = preview(gw, commands)["plan_token"]
    gw.shown_story = 0
    assert batch.apply_command_batch_impl(gw, 1, token)["written"]
    bound([cmd(name, row, row | {"copy": True}, key=EDIT[name])])
    assert batch._bound_to_current_story([cmd(name, row | {"copy": REFERENCE}, key=EDIT[name])])


@pytest.mark.parametrize("name, extra, is_bound", [
    ("CreateZones", {"linkToSettings": {"newCreationMode": False}}, False),
    ("CreateZones", {"favoriteName": "F", "linkToSettings": {"newCreationMode": False}}, False),
    ("CreateZones", {"favoriteName": "F"}, True),  # the favorite may carry a link relative to the current story
    ("CreateZones", {"linkToSettings": {}}, True),
    ("CreateZones", {"linkToSettings": {"newCreationMode": True, "homeStoryDifference": 0}}, True),
    ("CreateZones", {"linkToSettings": {"homeStoryDifference": 0}}, True),
    ("CreateWalls", {"linkToSettings": {"newCreationMode": False}}, False),
    ("CreateWalls", {"linkToSettings": {"newCreationMode": True}}, True),
    ("CreateSlabs", {"linkToSettings": {"newCreationMode": False}}, True),  # not established for slabs
])
def test_a_home_story_link_keeps_a_written_story_bound_to_the_current_one(name, extra, is_bound):
    commands = [cmd(name, on(name, 2, **extra))]
    if is_bound:
        bound(commands)
        row, = preview(model(), commands)["new_elements"]["stories"]
        assert row["basis"] == "home_story_link" and row["story"] is None
    else:
        assert free(commands)["success"]


@pytest.mark.parametrize("name, extra, literal", [
    ("CreateWalls", {"linkToSettings": {"newCreationMode": True}, "zCoordinate": REFERENCE},
     {"linkToSettings": {"newCreationMode": True}}),
    ("CreateWalls", {"linkToSettings": REFERENCE}, {"linkToSettings": {}}),
    ("CreateBeams", {"linkToSettings": {"homeStoryDifference": REFERENCE}}, {"linkToSettings": {"homeStoryDifference": 0}}),
    ("CreateZones", {"favoriteName": "F", "id": REFERENCE}, {"favoriteName": "F"}),
])
def test_a_reference_beside_a_relative_link_is_refused(name, extra, literal):
    """Such an item used to bind the whole story list; what a reference brings in cannot be judged before the write."""
    key = CREATE[name][0]
    text = not_previewed([cmd(name, on(name, 1)), cmd(name, on(name, 2, **extra))], "home story link")
    assert f"Command 1 ({name}), {key}[0]" in text and "resultOf" in text and "Command 0" not in text
    assert preview(model(), [cmd(name, on(name, 2, **literal))])["plan_token"]  # the same item without the reference


def test_a_reference_beside_an_absolute_link_is_not_refused():
    made_id = {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}}
    commands = [cmd("CreateWalls", on("CreateWalls", 1)),
                cmd("CreateWalls", on("CreateWalls", 2, id=made_id, linkToSettings={"newCreationMode": False}))]
    result = preview(model(), commands)
    assert result["plan_token"] and not result["new_elements"]["bound_to_current_story"]


def test_a_link_still_needs_a_written_story():
    not_previewed([cmd("CreateZones", item("CreateZones", linkToSettings={"newCreationMode": False}))], "no story")
    not_previewed([cmd("CreateZones", item("CreateZones", favoriteName="F"))], "no story")


def test_a_link_beside_the_item_list_still_binds():
    assert batch._bound_to_current_story([{"command": "CreateWalls", "parameters": {
        "wallsData": [{"floorIndex": 1}], "linkToSettings": {"newCreationMode": True}}}])
    assert batch._bound_to_current_story([cmd("CreateZones", item("CreateZones", floorIndex=1, linkToSettings={
        "newCreationMode": REFERENCE}))])
    assert batch._bound_to_current_story([cmd("CreateZones", item("CreateZones", floorIndex=1, linkToSettings=REFERENCE))])
    assert not batch._bound_to_current_story([cmd("CreateWalls", on("CreateWalls", 1))])


@pytest.mark.parametrize("floor", [2, 2.0])
def test_zone_with_absolute_creation_mode_can_apply_after_story_switch(floor):
    gw = model()
    commands = [cmd("CreateZones", item("CreateZones", floorIndex=floor,
                                       linkToSettings={"newCreationMode": False, "homeStoryDifference": 0}))]
    result = preview(gw, commands)
    assert not result["new_elements"]["bound_to_current_story"]
    assert result["new_elements"]["stories"][0]["story"] == label(2)
    gw.shown_story = 0
    assert batch.apply_command_batch_impl(gw, 1, result["plan_token"])["success"]


@pytest.mark.parametrize("answer", [{}, {"actStory": None}, {"actStory": "1"}, "raise"])
def test_an_unreadable_current_story_is_refused(answer):
    def broken(p):
        if answer == "raise":
            raise RuntimeError("GetStories failed")
        return answer

    gw = model()
    token = preview(gw, [DOOR])["plan_token"]
    gw._t_GetStories = broken
    refused(gw, [DOOR], token, "Could not read the current story")
    with pytest.raises(ArchicadDataError, match="Could not read the current story"):
        preview(gw, [DOOR])
    explicit = [cmd("CreateWalls", on("CreateWalls", 1))]  # needs no current story, but the stories themselves
    with pytest.raises(ArchicadDataError, match="Could not read the stories of the project"):
        preview(gw, explicit)


def test_the_story_is_read_last_before_sending():
    gw = model()
    token, calls, real = preview(gw, [DOOR])["plan_token"], [], gw.tapir
    gw.tapir = lambda port, name, p=None: calls.append(name) or real(port, name, p)
    batch.apply_command_batch_impl(gw, 1, token)
    sent = calls.index("ExecuteCommands")
    assert calls[sent - 2:sent] == ["GetStories", "GetProjectInfo"]


def test_a_switch_between_the_checks_and_sending_is_refused():
    gw = model()
    token, real, seen = preview(gw, [DOOR])["plan_token"], gw._t_GetProjectInfo, []

    def switching(p):
        seen.append(1)
        if len(seen) == 2:  # the last check before the token is used
            gw.shown_story = 0
        return real(p)

    gw._t_GetProjectInfo = switching
    refused(gw, [DOOR], token)
    gw.shown_story = 1
    refused(gw, [DOOR], token, "plan_token")


def test_a_switch_during_the_trial_run_gives_no_token():
    gw = model()
    real = gw._t_ExecuteCommands

    def switching(p):
        out = real(p)
        gw.shown_story = 0
        return out

    gw._t_ExecuteCommands = switching
    with pytest.raises(ArchicadDataError, match="current story changed during the trial run"):
        preview(gw, [DOOR])


def test_deletion_approval_is_asked_only_on_the_right_story():
    gw = model()
    gw.add_element(g(2), "Wall", 1)
    commands = [DOOR, {"command": "DeleteElements", "parameters": {"elements": [{"elementId": {"guid": g(2)}}]}}]
    token = preview(gw, commands)["plan_token"]
    refused(gw, commands, token, "approve the deletion")
    assert batch.apply_command_batch_impl(gw, 1, token, allow_delete=True)["written"]


@pytest.mark.parametrize("name", [name for name in CREATE if name != "CreateWalls"])
def test_story_levels_do_not_bind_a_batch_that_names_its_stories(name):
    """Nothing is placed by elevation any more, so changing a story level after the preview refuses nothing. For walls,
    whose absolute elevation the preview shows, see test_batch_wall_elevation.py."""
    gw, commands = model(), [cmd(name, on(name, 1))]
    token = preview(gw, commands)["plan_token"]
    gw.stories[1]["level"], gw.stories[1]["name"] = 3.5, "Level 2"
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert out["success"] and out["stories_checked"] == 1


# -- What the preview says --

@pytest.mark.parametrize("name", CREATE)
def test_the_preview_tells_the_story_of_new_elements(name):
    out = preview(model(), [cmd(name, on(name, 0), on(name, 0), on(name, 2))])["new_elements"]
    assert out == {"current_story": label(1), "bound_to_current_story": False, "stories": [
        {"commandIndex": 0, "command": name, "count": 2, "story": label(0), "basis": "written"},
        {"commandIndex": 0, "command": name, "count": 1, "story": label(2), "basis": "written"}]}


def test_the_preview_note_names_the_current_story_only_for_a_bound_batch():
    note = preview(model(), [DOOR])["note"]
    assert "2F (index 1)" in note and "current story" in note and "no story field" in note
    note = preview(model(), [cmd("CreateArcs", on("CreateArcs", 1))])["note"]
    assert "current story" not in note and "reads the story of every new element back" in note


def test_the_preview_reports_the_host_wall_without_guessing_the_story_of_copies_or_links():
    gw = model()
    out = preview(gw, [
        cmd("CreateDoors", {"ownerWallId": {"guid": WALL}}, key="doorsData"),
        cmd("MoveElements", {"elementId": {"guid": WALL}, "copy": True}, key="elementsWithMoveVectors"),
        cmd("CreateZones", item("CreateZones", floorIndex=2, linkToSettings={"newCreationMode": True}))])
    assert [(s["basis"], s["story"]) for s in out["new_elements"]["stories"]] == [
        ("owner_wall", label(1)), ("copy", None), ("home_story_link", None)]


def test_no_new_elements_no_field():
    assert "new_elements" not in preview(model(), [move()])


# -- Rule 4: after the write the story of every new element is read back --

def elsewhere(gw, name, story=0):
    """Archicad puts the new elements of this command on another story than their items name."""
    key = CREATE[name][0]
    setattr(gw, "_t_" + name, lambda p: {"elements": [put(gw, gw._created(name, stored(d)), story) for d in p[key]]})
    return gw


@pytest.mark.parametrize("name", CREATE)
def test_a_new_element_on_its_written_story_is_checked(name):
    out = applied([cmd(name, on(name, 2), on(name, 1))])
    assert out["success"] and out["verification"] == "checked"
    assert (out["stories_checked"], out["story_mismatch"], out["story_unreadable"]) == (2, [], [])


@pytest.mark.parametrize("name", CREATE)
def test_a_new_element_on_another_story_is_no_success_and_is_named(name):
    out = applied([move(), cmd(name, on(name, 2))], elsewhere(model(), name))
    assert not out["success"] and out["written"] is True and out["verification"] == "mismatch"
    guid, = out["created"]
    assert out["story_mismatch"] == [{"commandIndex": 1, "command": name, "item": 0, "guid": guid,
                                      "expected": label(2), "read_back": label(0)}]
    assert out["stories_checked"] == 0 and "Undo menu" in out["note"]


def test_only_the_element_on_another_story_is_named():
    gw = model()
    real = gw._t_CreateWalls

    def second_on_1f(p):
        out = real(p)
        gw.elements[out["elements"][1]["elementId"]["guid"]]["floorIndex"] = 0
        return out

    gw._t_CreateWalls = second_on_1f
    wall = on("CreateWalls", 2)
    out = applied([cmd("CreateWalls", wall, wall, wall)], gw)
    row, = out["story_mismatch"]
    assert (row["item"], row["guid"]) == (1, out["answers"][0]["response"]["elements"][1]["elementId"]["guid"])
    assert out["stories_checked"] == 2 and not out["success"]


@pytest.mark.parametrize("floor", [None, "2", 2.5])
def test_a_story_that_cannot_be_read_back_is_no_success(floor):
    gw = model()
    commands = [cmd("CreateWalls", on("CreateWalls", 2))]
    token, real = preview(gw, commands)["plan_token"], gw._t_GetDetailsOfElements

    def without_story(p):
        out = real(p)
        for row in out["detailsOfElements"]:
            if "floorIndex" in row:
                row["floorIndex"] = floor
        return out

    gw._t_GetDetailsOfElements = without_story
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert not out["success"] and out["written"] is True and out["verification"] == "unverified"
    row, = out["story_unreadable"]
    assert (row["commandIndex"], row["command"], row["item"], row["guid"]) == (0, "CreateWalls", 0, out["created"][0])
    assert "Command 0 (CreateWalls), item 0: Archicad returned no story" in out["read_back_errors"][0]
    assert out["story_mismatch"] == [] and "read-back was incomplete" in out["note"]


def test_an_answer_without_the_guid_of_a_new_element_is_no_success():
    gw = model()
    commands = [cmd("CreateWalls", on("CreateWalls", 2), on("CreateWalls", 2))]
    token, real = preview(gw, commands)["plan_token"], gw._t_ExecuteCommands

    def one_answer_short(p):
        out = real(p)
        out["results"][0]["response"]["elements"].pop()
        return out

    gw._t_ExecuteCommands = one_answer_short
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert not out["success"] and out["verification"] == "unverified"
    assert [(row["item"], row["guid"]) for row in out["story_unreadable"]] == [(0, None), (1, None)]
    assert "Tapir returned no GUID" in out["story_unreadable"][0]["reason"]


@pytest.mark.parametrize("opening", [DOOR, WINDOW])
def test_an_opening_on_the_story_of_its_host_wall_is_checked(opening):
    out = applied([opening])
    assert out["success"] and out["stories_checked"] == 1


@pytest.mark.parametrize("opening", [DOOR, WINDOW])
def test_an_opening_on_another_story_than_its_host_wall_is_no_success(opening):
    gw = model()
    setattr(gw, "_t_" + opening["command"], lambda p: {"elements": [put(gw, gw._created("Door"), 0)]})
    out = applied([opening], gw)
    assert not out["success"] and out["verification"] == "mismatch"
    assert out["story_mismatch"] == [{"commandIndex": 0, "command": opening["command"], "item": 0,
                                      "guid": out["created"][0], "expected": label(1), "read_back": label(0),
                                      "owner_wall_guid": WALL}]


@pytest.mark.parametrize("owner", [made(0), {"guid": {"resultOf": {"commandIndex": 0,
                                                                  "path": "elements[0].elementId.guid"}}}])
@pytest.mark.parametrize("door_story, ok", [(2, True), (1, False)])
def test_an_opening_in_a_wall_of_the_same_batch_is_compared_with_that_wall(owner, door_story, ok):
    gw = model()
    gw._t_CreateDoors = lambda p: {"elements": [put(gw, gw._created("Door"), door_story)]}
    out = applied([cmd("CreateWalls", on("CreateWalls", 2)),
                   cmd("CreateDoors", {"ownerWallId": owner, "centerOffset": 1.0}, key="doorsData")], gw)
    wall = out["answers"][0]["response"]["elements"][0]["elementId"]["guid"]
    assert out["success"] is ok and out["stories_checked"] == (2 if ok else 1)
    assert [(row["command"], row["owner_wall_guid"]) for row in out["story_mismatch"]] == (
        [] if ok else [("CreateDoors", wall)])


def test_a_door_left_behind_by_its_wall_is_no_success():
    """Seen on Archicad 28: a batch that puts a door in a wall and then moves the wall to another story leaves the door
    on the old one. The door is compared with the story the wall is on after the write."""
    out = applied([DOOR, TO_1F], moving_model())
    row, = out["story_mismatch"]
    assert not out["success"] and (row["expected"], row["read_back"], row["owner_wall_guid"]) == (label(0), label(1), WALL)
    assert applied([TO_1F, DOOR], moving_model())["success"]  # wall first: the door follows it


def test_a_host_wall_that_cannot_be_read_back_is_no_success():
    gw = model()
    token, real = preview(gw, [DOOR])["plan_token"], gw._t_GetDetailsOfElements
    armed = []

    def wall_without_story(p):
        out = real(p)
        for sent, row in zip(p["elements"], out["detailsOfElements"]):
            if armed and sent["elementId"]["guid"] == WALL:
                row["floorIndex"] = None
        return out

    gw._t_GetDetailsOfElements = wall_without_story
    execute = gw._t_ExecuteCommands
    gw._t_ExecuteCommands = lambda p: (execute(p), armed.append(1))[0]
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert not out["success"] and out["verification"] == "unverified"
    assert out["story_unreadable"][0]["reason"] == f"The story of host wall {WALL} could not be read."


def test_a_new_element_moved_to_another_story_by_the_same_batch_is_no_success():
    """The written story is what the user confirmed. A later command of the batch that puts the element elsewhere is
    reported, not accepted in silence."""
    out = applied([cmd("CreateWalls", on("CreateWalls", 1)), details(made(0))], moving_model())
    row, = out["story_mismatch"]
    assert not out["success"] and (row["expected"], row["read_back"]) == (label(1), label(2))


def test_a_home_story_link_that_wins_over_the_written_story_is_no_success():
    gw = elsewhere(model(), "CreateZones", story=1)  # the link puts the Zone on the current story
    out = applied([cmd("CreateZones", on("CreateZones", 2, linkToSettings={"newCreationMode": True}))], gw)
    row, = out["story_mismatch"]
    assert not out["success"] and (row["expected"], row["read_back"]) == (label(2), label(1))


def test_an_element_created_and_deleted_by_the_batch_is_not_judged():
    delete = {"command": "DeleteElements", "parameters": {"elements": [{"elementId": made(0)}]}}
    gw = elsewhere(model(), "CreateWalls")
    out = batch.apply_command_batch_impl(
        gw, 1, preview(gw, [cmd("CreateWalls", on("CreateWalls", 2)), delete])["plan_token"], allow_delete=True)
    assert out["success"] and (out["stories_checked"], out["story_mismatch"], out["story_unreadable"]) == (0, [], [])


def test_a_new_element_that_is_missing_is_reported_once():
    gw, commands = model(), [cmd("CreateWalls", on("CreateWalls", 2))]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert not out["success"] and len(out["created_but_missing"]) == 1
    assert out["story_mismatch"] == [] and out["story_unreadable"] == [] and out["verification"] == "mismatch"


def test_without_the_read_back_a_wrong_story_would_pass(monkeypatch):
    """What the read-back is for: with it switched off, the same wrong story is reported as success."""
    commands = [cmd("CreateSlabs", on("CreateSlabs", 2))]
    assert not applied(commands, elsewhere(model(), "CreateSlabs"))["success"]
    monkeypatch.setattr(batch, "_story_checks", lambda *a: {
        "stories_checked": 0, "story_mismatch": [], "story_unreadable": []})
    assert applied(commands, elsewhere(model(), "CreateSlabs"))["success"]


def test_the_result_says_what_is_read_back_of_new_elements():
    text = applied([cmd("CreateWalls", on("CreateWalls", 1))])["not_checked"]
    assert "only their existence, their story and the bottom elevation of walls are read back" in text
    assert "copies are not read back" in text


# -- Copies: Tapir returns no GUID, so their story cannot be read back --

@pytest.mark.parametrize("name", EDIT)
def test_a_requested_copy_is_reported_as_not_listed_and_is_no_success(name):
    row = {"elementId": {"guid": WALL}}
    out = applied([cmd(name, row | {"copy": True}, row | {"copy": True}, row, key=EDIT[name])])
    copies = out["copies_not_checked"]
    assert (copies["requested"], copies["sources"]) == (2, [WALL])
    for text in (copies["note"], out["note"]):
        assert "Copies were requested" in text and "could not be listed or checked" in text
    assert "Undo menu" in out["note"]
    assert out["created"] == [] and out["no_visible_change"] == [WALL]
    assert out["written"] is True and not out["success"] and out["verification"] == "unverified"
    assert out["read_back_errors"] == [
        "The story of 2 requested copy item(s) could not be read back: Tapir does not return the GUID of a copy."]


def test_copies_are_reported_when_the_read_back_fails_too():
    gw, commands = model(), [cmd("MoveElements", {"elementId": {"guid": WALL}, "copy": True}, key=EDIT["MoveElements"])]
    token, real = preview(gw, commands)["plan_token"], gw._t_ExecuteCommands

    def then_unreadable(p):
        out = real(p)
        gw.failing.add("GetDetailsOfElements")
        return out

    gw._t_ExecuteCommands = then_unreadable
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert out["verification"] == "unverified" and out["copies_not_checked"]["requested"] == 1
    assert "could not be listed or checked" in out["note"]


def test_copy_source_created_by_the_batch_is_taken_from_the_actual_answer():
    commands = [
        cmd("CreateWalls", on("CreateWalls", 1)),
        cmd("MoveElements", {"elementId": {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}},
                             "copy": True}, key=EDIT["MoveElements"]),
    ]
    out = applied(commands)
    guid = out["answers"][0]["response"]["elements"][0]["elementId"]["guid"]
    assert out["copies_not_checked"]["sources"] == [guid]
    assert out["copies_not_checked"]["sources_unknown"] == 0
    assert out["stories_checked"] == 1  # the new wall itself is read back


def test_missing_copy_source_in_response_is_explicit():
    gw = model()
    commands = [
        cmd("CreateWalls", on("CreateWalls", 1)),
        cmd("MoveElements", {"elementId": {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}},
                             "copy": True}, key=EDIT["MoveElements"]),
    ]
    token, real = preview(gw, commands)["plan_token"], gw._t_ExecuteCommands

    def omit_source(p):
        out = real(p)
        out["results"][0]["response"].pop("elements")
        return out

    gw._t_ExecuteCommands = omit_source
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert out["copies_not_checked"]["sources"] == []
    assert out["copies_not_checked"]["sources_unknown"] == 1
    assert "source is unknown" in out["copies_not_checked"]["note"]


def test_no_copy_no_copy_report():
    out = applied([cmd("MoveElements", {"elementId": {"guid": WALL}, "copy": False}, key=EDIT["MoveElements"])])
    assert "copies_not_checked" not in out and "Copies" not in out["note"] and out["success"]
