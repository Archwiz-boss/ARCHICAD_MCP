"""New elements whose item names no story: the batch is only valid while the story of the preview is current."""
import asyncio

import pytest
from fake_archicad import FakeArchicad, g
from mcp.server.mcpserver.exceptions import ToolError

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools import batch

WALL = g(1)
XY, XYZ = {"x": 1.0, "y": 2.0}, {"x": 1.0, "y": 2.0, "z": 3.2}
# command: (list, story field, an item that names no story) as Tapir 3.0.0 reads them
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
CURRENT = {"CreateArcs", "CreateCircles", "CreateHatches", "CreateHotspots", "CreateLineElements", "CreateMeshes",
           "CreatePolylines", "CreateShells", "CreateSplines", "CreateZones"}
REFERENCE = {"resultOf": {"commandIndex": 0, "path": "elements[0].floorIndex"}}


def cmd(name, *items, key=None):
    return {"command": name, "parameters": {key or CREATE[name][0]: list(items)}}


def item(name, **extra):
    return CREATE[name][2] | extra


def model():
    gw = FakeArchicad()
    for index, name, level in ((0, "1F", 0.0), (1, "2F", 3.0), (2, "3F", 6.0)):
        gw.add_story(index, name, level)
    gw.shown_story = 1
    gw.add_element(WALL, "Wall", 1)
    for name, (key, _, _) in CREATE.items():
        setattr(gw, "_t_" + name, lambda p, key=key, name=name: {
            "elements": [gw._created(name, dict(d) if isinstance(d, dict) else {}) for d in p.get(key) or []]})
    for name in ("CreateDoors", "CreateWindows"):
        setattr(gw, "_t_" + name, lambda p: {"elements": [gw._created("Door") for _ in next(iter(p.values()))]})
    for name in ("MoveElements", "ElevateElements", "RotateElements", "MirrorElements"):
        setattr(gw, "_t_" + name, lambda p: {"executionResults": [{"success": True}]})
    return gw


def preview(gw, commands):
    result = batch.preview_command_batch_impl(gw, 1, commands)
    assert result["success"]
    return result


def written(gw):
    return sum(not b.get("dryRun") for b in gw.batches)


def refused(gw, commands, token, match=r"(?s)2F \(index 1\).*1F \(index 0\).*preview again"):
    with pytest.raises(ArchicadDataError, match=match):
        batch.apply_command_batch_impl(gw, 1, token)
    assert written(gw) == 0


def bound(commands):
    gw = model()
    token = preview(gw, commands)["plan_token"]
    gw.shown_story = 0
    refused(gw, commands, token)
    gw.shown_story = 1
    refused(gw, commands, token, "plan_token")  # used up by the refusal
    assert batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"])["written"]


def free(commands):
    gw = model()
    token = preview(gw, commands)["plan_token"]
    gw.shown_story = 0
    assert batch.apply_command_batch_impl(gw, 1, token)["written"]


def test_every_command_that_creates_elements_is_covered():
    others = {"CreateClassificationItems", "CreateClassificationSystems", "CreateLayers", "CreatePropertyDefinitions",
              "CreatePropertyGroups", "CreateDoors", "CreateWindows"}
    assert {c for c in batch.BATCH_COMMANDS if c.startswith("Create")} == set(CREATE) | others


@pytest.mark.parametrize("name", CREATE)
def test_without_a_story_the_batch_is_bound_to_the_story_of_the_preview(name):
    bound([cmd(name, item(name))])


@pytest.mark.parametrize("name", CREATE)
def test_with_a_story_the_batch_stays_valid_after_a_story_switch(name):
    free([cmd(name, item(name, **{CREATE[name][1]: 2}), item(name, **{CREATE[name][1]: 0}))])


@pytest.mark.parametrize("name", CREATE)
def test_the_story_field_of_another_command_does_not_count(name):
    other = {"floorInd": "floorIndex", "floorIndex": "floorInd"}[CREATE[name][1]]
    bound([cmd(name, item(name, **{other: 2}))])


@pytest.mark.parametrize("commands", [
    [cmd("CreateWalls", item("CreateWalls", floorIndex=1), item("CreateWalls"))],
    [cmd("CreateWalls", item("CreateWalls", floorIndex=1)), cmd("CreateArcs", item("CreateArcs"))],
    [cmd("CreateZones", item("CreateZones", floorIndex=1, linkToSettings={"newCreationMode": True}))],
    [cmd("CreateZones", item("CreateZones", floorIndex=1, linkToSettings={"homeStoryDifference": 0}))],
    *[[cmd("CreateWalls", item("CreateWalls", floorIndex=v))] for v in (None, True, "1", 0.5, [1], {})],
])
def test_one_item_without_a_clear_story_is_enough(commands):
    bound(commands)


@pytest.mark.parametrize("parameters", [
    {"wallsData": [{"floorIndex": REFERENCE}]}, {"wallsData": REFERENCE}, {"wallsData": [REFERENCE]},
    {"wallsData": [{"floorIndex": 1, "linkToSettings": REFERENCE}]}, {"wallsData": [{"floorIndex": 1} | REFERENCE]},
    {"other": [{"floorIndex": 1}]}, {"wallsData": {"floorIndex": 1}}, {"wallsData": ["x"]}, None])
def test_what_cannot_be_judged_counts_as_not_written(parameters):
    assert batch._bound_to_current_story([{"command": "CreateWalls", "parameters": parameters}])


def test_an_unchanged_current_story_passes():
    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls"))]
    assert batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"])["written"]


@pytest.mark.parametrize("name", sorted(set(CREATE) - CURRENT))
def test_relevant_elevation_change_refuses_before_write(name):
    gw = model()
    commands = [cmd(name, item(name, zCoordinate=3.2) if name == "CreateWalls" else item(name))]
    result = preview(gw, commands)
    assert result["new_elements"]["stories"][0]["story"] == {"index": 1, "name": "2F"}
    gw.stories[1]["level"] = 3.5
    refused(gw, commands, result["plan_token"], "preview again")
    assert preview(gw, commands)["new_elements"]["stories"][0]["story"] == {"index": 0, "name": "1F"}


def test_elevation_of_an_unrelated_story_does_not_expire_the_preview():
    gw = model()
    commands = [cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token = preview(gw, commands)["plan_token"]
    gw.stories[2]["level"] = 7.0
    assert batch.apply_command_batch_impl(gw, 1, token)["written"]


def test_non_placement_reference_does_not_bind_unrelated_story_elevation():
    gw = model()
    commands = [
        cmd("CreateWalls", item("CreateWalls", floorIndex=1)),
        cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2,
                                id={"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}})),
    ]
    token = preview(gw, commands)["plan_token"]
    gw.stories[2]["level"] = 7.0
    assert batch.apply_command_batch_impl(gw, 1, token)["written"]


def test_relevant_elevation_is_checked_again_before_dispatch():
    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token, real, calls = preview(gw, commands)["plan_token"], gw._t_GetProjectInfo, []

    def change_level(p):
        calls.append(1)
        if len(calls) == 2:
            gw.stories[1]["level"] = 3.5
        return real(p)

    gw._t_GetProjectInfo = change_level
    refused(gw, commands, token, "preview again")


def test_the_refusal_names_the_story_at_preview_and_now():
    gw = model()
    commands = [cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token = preview(gw, commands)["plan_token"]
    gw.stories[1]["level"] = 3.5
    refused(gw, commands, token, r"(?s)elevations.*2F \(index 1\) at 3 m.*1F \(index 0\) at 0 m.*preview again")


def test_a_story_above_that_drops_below_the_elevation_refuses():
    gw = model()
    commands = [cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token = preview(gw, commands)["plan_token"]
    gw.stories[2]["level"] = 3.1
    refused(gw, commands, token, r"(?s)2F \(index 1\).*3F \(index 2\).*preview again")


def test_renaming_the_target_story_does_not_expire_the_preview():
    gw = model()
    commands = [cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token = preview(gw, commands)["plan_token"]
    gw.stories[1]["name"] = "Level 2"
    assert batch.apply_command_batch_impl(gw, 1, token)["written"]


def test_the_last_check_before_dispatch_names_the_stories():
    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token, real, calls = preview(gw, commands)["plan_token"], gw._t_GetProjectInfo, []

    def change_level(p):
        calls.append(1)
        if len(calls) == 2:
            gw.stories[1]["level"] = 3.5
        return real(p)

    gw._t_GetProjectInfo = change_level
    refused(gw, commands, token, r"(?s)2F \(index 1\) at 3 m.*1F \(index 0\) at 0 m")
    gw.stories[1]["level"] = 3.0
    refused(gw, commands, token, "plan_token")  # used up by the refusal


@pytest.mark.parametrize("name, extra, is_bound", [
    ("CreateZones", {"linkToSettings": {"newCreationMode": False}}, False),
    ("CreateZones", {"favoriteName": "F", "linkToSettings": {"newCreationMode": False}}, False),
    ("CreateZones", {"favoriteName": "F"}, True),  # the favorite may carry a link relative to the current story
    ("CreateZones", {"linkToSettings": {}}, True),
    ("CreateZones", {"linkToSettings": {"newCreationMode": True, "homeStoryDifference": 0}}, True),
    ("CreateWalls", {"linkToSettings": {"newCreationMode": False}}, False),
    ("CreateSlabs", {"linkToSettings": {"newCreationMode": False}}, True),  # not established for slabs
])
def test_only_an_explicit_false_creation_mode_keeps_a_written_story(name, extra, is_bound):
    commands = [cmd(name, item(name, floorIndex=2, **extra))]
    (bound if is_bound else free)(commands)


def test_a_link_beside_the_item_list_still_binds():
    assert batch._bound_to_current_story([{"command": "CreateWalls", "parameters": {
        "wallsData": [{"floorIndex": 1}], "linkToSettings": {"newCreationMode": True}}}])
    assert batch._bound_to_current_story([cmd("CreateZones", item("CreateZones", floorIndex=1, linkToSettings={
        "newCreationMode": REFERENCE}))])


@pytest.mark.parametrize("floor", [2, 2.0])
def test_zone_with_absolute_creation_mode_can_apply_after_story_switch(floor):
    gw = model()
    commands = [cmd("CreateZones", item("CreateZones", floorIndex=floor,
                                       linkToSettings={"newCreationMode": False, "homeStoryDifference": 0}))]
    result = preview(gw, commands)
    assert not result["new_elements"]["bound_to_current_story"]
    assert result["new_elements"]["stories"][0]["story"] == {"index": 2, "name": "3F"}
    gw.shown_story = 0
    assert batch.apply_command_batch_impl(gw, 1, result["plan_token"])["written"]


@pytest.mark.parametrize("name", ["CreateDoors", "CreateWindows"])
def test_doors_and_windows_have_no_story_field(name):
    key = {"CreateDoors": "doorsData", "CreateWindows": "windowsData"}[name]
    bound([cmd(name, {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key=key)])


@pytest.mark.parametrize("name,key", [("CreateDoors", "doorsData"), ("CreateWindows", "windowsData")])
@pytest.mark.parametrize("change", ["geometry", "story", "unreadable"])
def test_opening_previews_the_host_and_refuses_if_the_wall_changed(name, key, change):
    gw = model()
    gw.elements[WALL]["details"]["begCoordinate"] = {"x": 1.0, "y": 0.0}
    commands = [cmd(name, {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key=key)]
    result = preview(gw, commands)
    assert result["elements"][0]["guid"] == WALL
    opening = result["new_elements"]["stories"][0]
    assert opening["owner_wall_guid"] == WALL and opening["story"] == {"index": 1, "name": "2F"}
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
def test_new_host_wall_is_referenced_by_command_without_claiming_readback(owner):
    commands = [
        cmd("CreateWalls", item("CreateWalls", floorIndex=1)),
        cmd("CreateDoors", {"ownerWallId": owner, "centerOffset": 1.0}, key="doorsData"),
    ]
    result = preview(model(), commands)
    opening = result["new_elements"]["stories"][1]
    assert opening["basis"] == "owner_wall_command" and opening["owner_wall_command_index"] == 0
    assert opening["story"] is None and "not checked" in result["note"]
    assert "command 1" in result["note"] and "command 0 (CreateWalls)" in result["note"]


DOOR = cmd("CreateDoors", {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key="doorsData")
WINDOW = cmd("CreateWindows", {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key="windowsData")
TO_1F = {"command": "SetDetailsOfElements", "parameters": {"elementsWithDetails": [
    {"elementId": {"guid": WALL.upper()}, "details": {"floorIndex": 0}}]}}


def move(guid=WALL, **extra):
    return cmd("MoveElements", {"elementId": {"guid": guid}, "moveVector": {"x": 1.0, "y": 0.0}} | extra,
               key="elementsWithMoveVectors")


def host_model():
    gw = model()
    for name in ("SetDetailsOfElements", "ModifyWalls", "SetClassificationsOfElements"):
        setattr(gw, "_t_" + name, lambda p: {"executionResults": [{"success": True}]})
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
    result = preview(host_model(), [TO_1F, cmd("CreateArcs", item("CreateArcs", floorInd=1)), move(), DOOR])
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
    assert row["basis"] == "owner_wall" and row["story"] == {"index": 1, "name": "2F"}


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
    commands = [cmd(name, item(name, **{CREATE[name][1]: 1})), details(made(0))]
    result = preview(host_model(), commands)
    row, = result["new_elements"]["stories"]
    assert row["story"] is None and row["basis"] == "changed_in_batch" and row["changed_by_command_indexes"] == [1]
    assert "decided by command 1 (SetDetailsOfElements) and was not checked" in result["note"]


@pytest.mark.parametrize("change", [
    details(made(0), layerIndex=3),  # what leaves the story alone has not been established live
    cmd("ElevateElements", {"elementId": made(0), "elevation": 1.0}, key="elementsWithElevations"),
    move({"resultOf": {"commandIndex": 0, "path": "elements[0].elementId.guid"}}),
])
@pytest.mark.parametrize("extra", [{"floorIndex": 1}, {}])
def test_any_change_of_a_new_element_gives_no_story(change, extra):
    row, = preview(host_model(), [cmd("CreateWalls", item("CreateWalls", **extra)), change])["new_elements"]["stories"]
    assert row["story"] is None and row["changed_by_command_indexes"] == [1]


def test_only_the_changed_new_element_loses_its_story_and_all_commands_are_named():
    wall = item("CreateWalls", floorIndex=1)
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
    wall = item("CreateWalls", floorIndex=1)
    row, = preview(gw, [cmd("CreateWalls", wall, wall), details(made(0))])["new_elements"]["stories"]
    assert row["count"] == 2 and row["story"] is None


@pytest.mark.parametrize("last", ["door", "change"])
def test_every_command_that_changes_a_new_host_wall_is_named(last):
    door = cmd("CreateDoors", {"ownerWallId": made(0), "centerOffset": 1.0}, key="doorsData")
    rest = [details(made(0)), door] if last == "door" else [door, details(made(0))]
    index = 1 if last == "door" else 2
    result = preview(host_model(), [cmd("CreateWalls", item("CreateWalls", floorIndex=1)), *rest])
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
    rows = preview(host_model(), [cmd("CreateWalls", item("CreateWalls", floorIndex=1)), after])["new_elements"]["stories"]
    assert rows[0]["basis"] == "written" and rows[0]["story"] == {"index": 1, "name": "2F"}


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
    commands = [move(g(2)), DOOR, cmd("CreateWalls", item("CreateWalls", zCoordinate=3.2))]
    token = preview(gw, commands)["plan_token"]
    gw.elements[WALL]["floorIndex"] = gw.elements[g(2)]["floorIndex"] = 0
    gw.stories[1]["level"] = 3.5
    refused(gw, commands, token, rf"(?s)wall {WALL} was on 2F.*Story elevations.*2F \(index 1\) at 3 m")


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


@pytest.mark.parametrize("commands", [[cmd("CreateWalls", item("CreateWalls", floorIndex=1))], [DOOR]])
def test_the_result_says_that_the_story_of_new_elements_is_not_checked(commands):
    assert "actual story of new elements is not included in verification" in applied(commands)["not_checked"]


@pytest.mark.parametrize("name,key", [("CreateDoors", "doorsData"), ("CreateWindows", "windowsData")])
def test_a_host_wall_is_not_reported_as_unchanged(name, key):
    out = applied([cmd(name, {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key=key)])
    assert out["verification"] == "checked" and len(out["created"]) == 1
    assert WALL not in out["no_visible_change"]


def test_a_host_wall_that_is_also_modified_is_still_compared():
    commands = [cmd("CreateDoors", {"ownerWallId": {"guid": WALL}, "centerOffset": 1.0}, key="doorsData"),
                cmd("MoveElements", {"elementId": {"guid": WALL}, "copy": False}, key=EDIT["MoveElements"])]
    assert WALL in applied(commands)["no_visible_change"]


@pytest.mark.parametrize("owner", [{}, {"guid": 5}, {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}])
def test_an_undeterminable_host_is_refused_by_the_preview(owner):
    commands = [cmd("CreateSlabs", item("CreateSlabs", floorIndex=1)),
                cmd("CreateDoors", {"ownerWallId": owner, "centerOffset": 1.0}, key="doorsData")]
    gw = model()
    with pytest.raises(ArchicadDataError, match="host wall"):
        batch.preview_command_batch_impl(gw, 1, commands)
    assert not getattr(gw, "batches", [])


EDIT = {"MoveElements": "elementsWithMoveVectors", "ElevateElements": "elementsWithElevations",
        "RotateElements": "elementsWithRotations", "MirrorElements": "elementsWithMirrorAxes"}


@pytest.mark.parametrize("name", EDIT)
def test_copies_are_bound_and_moves_are_not(name):
    row = {"elementId": {"guid": WALL}}
    free([cmd(name, row, row | {"copy": False}, key=EDIT[name])])
    bound([cmd(name, row, row | {"copy": True}, key=EDIT[name])])
    assert batch._bound_to_current_story([cmd(name, row | {"copy": REFERENCE}, key=EDIT[name])])


@pytest.mark.parametrize("answer", [{}, {"actStory": None}, {"actStory": "1"}, "raise"])
def test_an_unreadable_current_story_is_refused(answer):
    def broken(p):
        if answer == "raise":
            raise RuntimeError("GetStories failed")
        return answer

    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls"))]
    token = preview(gw, commands)["plan_token"]
    gw._t_GetStories = broken
    refused(gw, commands, token, "Could not read the current story")
    with pytest.raises(ArchicadDataError, match="Could not read the current story"):
        preview(gw, commands)
    explicit = [cmd("CreateWalls", item("CreateWalls", floorIndex=1))]
    assert batch.apply_command_batch_impl(gw, 1, preview(gw, explicit)["plan_token"])["written"]


def test_the_story_is_read_last_before_sending():
    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls"))]
    token, calls, real = preview(gw, commands)["plan_token"], [], gw.tapir
    gw.tapir = lambda port, name, p=None: calls.append(name) or real(port, name, p)
    batch.apply_command_batch_impl(gw, 1, token)
    assert calls[calls.index("ExecuteCommands") - 1] == "GetStories"


def test_a_switch_between_the_checks_and_sending_is_refused():
    gw, commands = model(), [cmd("CreateWalls", item("CreateWalls"))]
    token, real, seen = preview(gw, commands)["plan_token"], gw._t_GetProjectInfo, []

    def switching(p):
        seen.append(1)
        if len(seen) == 2:  # the last check before the token is used
            gw.shown_story = 0
        return real(p)

    gw._t_GetProjectInfo = switching
    refused(gw, commands, token)
    gw.shown_story = 1
    refused(gw, commands, token, "plan_token")


def test_a_switch_during_the_trial_run_gives_no_token():
    gw, real = model(), None
    real = gw._t_ExecuteCommands

    def switching(p):
        out = real(p)
        gw.shown_story = 0
        return out

    gw._t_ExecuteCommands = switching
    with pytest.raises(ArchicadDataError, match="current story changed during the trial run"):
        preview(gw, [cmd("CreateWalls", item("CreateWalls"))])


def test_deletion_approval_is_asked_only_on_the_right_story():
    gw = model()
    commands = [cmd("CreateWalls", item("CreateWalls")),
                {"command": "DeleteElements", "parameters": {"elements": [{"elementId": {"guid": WALL}}]}}]
    token = preview(gw, commands)["plan_token"]
    refused(gw, commands, token, "approve the deletion")
    assert batch.apply_command_batch_impl(gw, 1, token, allow_delete=True)["written"]


@pytest.mark.parametrize("name", CREATE)
def test_the_preview_tells_the_story_of_new_elements(name):
    out = preview(model(), [cmd(name, item(name), item(name), item(name, **{CREATE[name][1]: 2}))])["new_elements"]
    basis, story = (("current_story", {"index": 1, "name": "2F"}) if name in CURRENT else
                    ("elevation", {"index": 0, "name": "1F"} if name == "CreateWalls" else {"index": 1, "name": "2F"}))
    assert out == {"current_story": {"index": 1, "name": "2F"}, "bound_to_current_story": True, "stories": [
        {"commandIndex": 0, "command": name, "count": 2, "story": story, "basis": basis},
        {"commandIndex": 0, "command": name, "count": 1, "story": {"index": 2, "name": "3F"}, "basis": "written"}]}


def test_the_preview_note_names_the_current_story():
    note = preview(model(), [cmd("CreateArcs", item("CreateArcs"))])["note"]
    assert "2F (index 1)" in note and "current story" in note
    assert "current story" not in preview(model(), [cmd("CreateArcs", item("CreateArcs", floorInd=1))])["note"]


@pytest.mark.parametrize("z, index", [(-9, 0), (0, 0), (2.99, 0), (3, 1), (99, 2), ("x", None), (None, None)])
def test_the_story_for_an_elevation(z, index):
    out = preview(model(), [cmd("CreateSlabs", {"level": z})])["new_elements"]["stories"][0]
    assert (out["story"] or {"index": None})["index"] == index


def test_the_preview_reports_the_host_wall_without_guessing_the_story_of_copies_or_links():
    gw = model()
    out = preview(gw, [
        cmd("CreateDoors", {"ownerWallId": {"guid": WALL}}, key="doorsData"),
        cmd("MoveElements", {"elementId": {"guid": WALL}, "copy": True}, key="elementsWithMoveVectors"),
        cmd("CreateZones", item("CreateZones", floorIndex=2, linkToSettings={"newCreationMode": True}))])
    assert [(s["basis"], s["story"]) for s in out["new_elements"]["stories"]] == [
        ("owner_wall", {"index": 1, "name": "2F"}), ("copy", None), ("unknown", None)]


def test_no_new_elements_no_field():
    move = cmd("MoveElements", {"elementId": {"guid": WALL}}, key="elementsWithMoveVectors")
    assert "new_elements" not in preview(model(), [move])


def applied(commands):
    gw = model()
    return batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"])


@pytest.mark.parametrize("name", EDIT)
def test_a_requested_copy_is_reported_as_not_listed_and_not_checked(name):
    row = {"elementId": {"guid": WALL}}
    out = applied([cmd(name, row | {"copy": True}, row | {"copy": True}, row, key=EDIT[name])])
    copies = out["copies_not_checked"]
    assert (copies["requested"], copies["sources"]) == (2, [WALL])
    for text in (copies["note"], out["note"]):
        assert "Copies were requested" in text and "could not be listed or checked" in text
    assert "Undo menu" in out["note"]
    assert out["created"] == [] and out["no_visible_change"] == [WALL]  # the judgement stays as it was
    assert out["verification"] == "checked" and out["success"]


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
        cmd("CreateWalls", item("CreateWalls", floorIndex=1)),
        cmd("MoveElements", {"elementId": {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}},
                             "copy": True}, key=EDIT["MoveElements"]),
    ]
    out = applied(commands)
    guid = out["answers"][0]["response"]["elements"][0]["elementId"]["guid"]
    assert out["copies_not_checked"]["sources"] == [guid]
    assert out["copies_not_checked"]["sources_unknown"] == 0


def test_missing_copy_source_in_response_is_explicit():
    gw = model()
    commands = [
        cmd("CreateWalls", item("CreateWalls", floorIndex=1)),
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
    assert "copies_not_checked" not in out and "Copies" not in out["note"]
