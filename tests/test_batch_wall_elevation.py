"""New walls in a batch: the preview gives the absolute bottom elevation, the apply is bound to the story levels it was
counted from, and the bottom is read back. A story the project does not have is refused before the trial run."""
import math

import pytest
from fake_archicad import FakeArchicad, g

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch
from test_batch_new_element_story import CREATE, cmd, details, elsewhere, made, move, not_previewed, on, preview
from test_batch_new_element_story import model as three_stories
from test_batch_new_element_story import put, written

WALL = g(1)
STORIES = {-1: ("B1F", -3.2), 0: ("1F", 0.0), 1: ("2F", 3.0), 2: ("3F", 6.4)}


def model():
    """A basement and three stories, 2F current, and the walls the fake makes as Tapir does."""
    gw = FakeArchicad()
    for index, (name, level) in STORIES.items():
        gw.add_story(index, name, level)
    gw.shown_story = 1
    gw.add_element(WALL, "Wall", 1, {"bottomOffset": 0.0})
    for name in ("MoveElements", "ElevateElements", "ModifyWalls", "SetDetailsOfElements",
                 "SetClassificationsOfElements"):
        setattr(gw, "_t_" + name, lambda p: {"executionResults": [{"success": True}]})
    gw._t_CreateMorphs = lambda p: {"elements": [put(gw, gw._created("Morph"), d["floorIndex"]) for d in p["morphsData"]]}
    return gw


def wall(story, **extra):
    return {"begCoordinate": {"x": 0.0, "y": 0.0}, "endCoordinate": {"x": 4.0, "y": 0.0}, "floorIndex": story} | extra


def walls(*items):
    return cmd("CreateWalls", *items)


def applied(gw, commands, **kw):
    return batch.apply_command_batch_impl(gw, 1, preview(gw, commands)["plan_token"], **kw)


def refused(gw, token, match):
    with pytest.raises(ArchicadDataError, match=match) as caught:
        batch.apply_command_batch_impl(gw, 1, token)
    assert written(gw) == 0
    with pytest.raises(ArchicadDataError, match="plan_token is used"):  # used up by the refusal
        batch.apply_command_batch_impl(gw, 1, token)
    return str(caught.value)


def story(index, **extra):
    name, level = STORIES[index]
    return {"index": index, "name": name, "level_m": level} | extra


def story_of(gw, index):
    return next(s for s in gw.stories if s["index"] == index)


# -- What the preview says --

def test_the_preview_gives_the_absolute_bottom_elevation_of_every_new_wall():
    commands = [move(), walls(wall(2, id="W-01", zCoordinate=0.5), wall(0, zCoordinate=3))]
    out = preview(model(), commands)
    assert out["wall_elevations"] == {
        "walls": [{"commandIndex": 1, "item": 0, "id": "W-01", "story": story(2), "zCoordinate": 0.5,
                   "bottom_elevation_m": 6.9},
                  {"commandIndex": 1, "item": 1, "story": story(0), "zCoordinate": 3, "bottom_elevation_m": 3.0}],
        "walls_total": 2, "walls_omitted": 0,
        "groups": [{"story": story(2), "bottom_elevation_m": 6.9, "count": 1},
                   {"story": story(0), "bottom_elevation_m": 3.0, "count": 1}]}
    assert "Before asking for confirmation, tell the user the absolute bottom elevation" in out["note"]


@pytest.mark.parametrize("z, bottom", [(0.0, -3.2), (0.2, -3.0), (-0.3, -3.5)])
def test_a_wall_on_a_story_below_zero(z, bottom):
    gw, commands = model(), [walls(wall(-1, zCoordinate=z))]
    row, = preview(gw, commands)["wall_elevations"]["walls"]
    assert row["bottom_elevation_m"] == bottom and row["story"] == story(-1)
    out = applied(gw, commands)
    assert out["success"] and out["wall_elevations_checked"] == 1


@pytest.mark.parametrize("extra", [{}, {"favoriteName": "F"}])
def test_without_zcoordinate_the_wall_stands_on_its_story(extra):
    """Tapir writes 0 over the offset of the tool defaults and of a favorite."""
    row, = preview(model(), [walls(wall(2, **extra))])["wall_elevations"]["walls"]
    assert row["bottom_elevation_m"] == 6.4 and row["zCoordinate"] is None and "Not written" in row["zCoordinate_note"]


@pytest.mark.parametrize("extra, reason", [
    ({"zCoordinate": {"resultOf": {"commandIndex": 0, "path": "elements[0].zCoordinate"}}}, "resultOf reference"),
    ({"zCoordinate": "0.5"}, "no height in metres"),
    ({"zCoordinate": None}, "no height in metres"),
    ({"zCoordinate": True}, "no height in metres"),
    ({"zCoordinate": math.nan}, "no height in metres"),
    ({"zCoordinate": 0.5, "bottomOffset": 1.0}, "bottomOffset"),
    ({"zCoordinate": 0.5, "linkToSettings": {"newCreationMode": True}}, "home story link"),
])
def test_an_elevation_that_is_not_known_is_null_with_a_reason_and_never_checked(extra, reason):
    gw = model()
    real = gw._t_CreateWalls

    def with_height(p):  # what the resultOf reference points to
        out = real(p)
        return {"elements": [row | {"zCoordinate": 0.5} for row in out["elements"]]}

    gw._t_CreateWalls = with_height
    commands = [walls(wall(1, zCoordinate=0.0)), walls(wall(2, **extra))]
    shown = preview(gw, commands)["wall_elevations"]
    known, row = shown["walls"]
    assert known["bottom_elevation_m"] == 3.0
    assert row["bottom_elevation_m"] is None and reason in row["reason"]
    assert shown["groups"][1] == {"story": story(2), "bottom_elevation_m": None, "count": 1, "reason": row["reason"]}
    out = applied(gw, commands)
    assert not out["success"] and out["verification"] == "unverified" and out["wall_elevations_checked"] == 1
    left, = out["wall_elevation_unverified"]
    assert (left["commandIndex"], left["expected_m"]) == (1, None) and row["reason"] in left["reason"]


def test_a_level_that_cannot_be_read_gives_no_elevation_and_cannot_be_applied():
    gw = model()
    story_of(gw, 2)["level"] = None
    out = preview(gw, [walls(wall(2, zCoordinate=0.5))])
    row, = out["wall_elevations"]["walls"]
    assert row["bottom_elevation_m"] is None and "level of the written story could not be read" in row["reason"]
    refused(gw, out["plan_token"], r"3F \(index 2\) was unreadable at preview")


def by_guid(command, key, **extra):
    return cmd(command, {"elementId": made(0)} | extra, key=key)


CHANGES = [by_guid("ElevateElements", "elementsWithElevations", elevation=1.0),
           by_guid("MoveElements", "elementsWithMoveVectors", moveVector={"x": 0, "y": 0, "z": 1.0}),
           by_guid("ModifyWalls", "wallsWithDetails", bottomOffset=1.0), details(made(0), layerIndex=2)]


@pytest.mark.parametrize("change", CHANGES, ids=lambda c: c["command"])
def test_a_wall_another_command_may_move_has_no_elevation_and_is_not_checked(change):
    gw, commands = model(), [walls(wall(1, zCoordinate=0.5), wall(1, zCoordinate=0.5)), change]
    out = preview(gw, commands)
    first, second = out["wall_elevations"]["walls"]
    assert first["bottom_elevation_m"] is None and first["changed_by_command_indexes"] == [1]
    assert f"command 1 ({change['command']})" in first["reason"]
    assert second["bottom_elevation_m"] == 3.5 and "reason" not in second
    out = applied(gw, commands)
    assert not out["success"] and out["verification"] == "unverified" and out["wall_elevations_checked"] == 1
    row, = out["wall_elevation_unverified"]
    assert row["item"] == 0 and row["read_back_m"] == 3.5 and "Changed in the same batch" in row["reason"]
    assert any("bottom elevation not checked" in text for text in out["read_back_errors"])


@pytest.mark.parametrize("other", [
    cmd("SetClassificationsOfElements", {"elementId": made(0)}, key="elementClassifications"), move(), move(g(77))])
def test_a_command_that_leaves_the_wall_alone_keeps_its_elevation(other):
    gw = model()
    gw.add_element(g(77), "Wall", 1)
    out = applied(gw, [walls(wall(1, zCoordinate=0.5)), other])
    assert out["wall_elevations_checked"] == 1 and out["success"]


def test_a_long_list_is_cut_but_the_groups_count_every_wall():
    items = [wall(1, zCoordinate=0.5)] * 110 + [wall(2)] * 20
    out = preview(model(), [walls(*items)])
    shown = out["wall_elevations"]
    assert (len(shown["walls"]), shown["walls_total"], shown["walls_omitted"]) == (batch.SHOWN, 130, 30)
    assert [(row["story"]["index"], row["bottom_elevation_m"], row["count"]) for row in shown["groups"]] == [
        (1, 3.5, 110), (2, 6.4, 20)]
    assert "30 walls are omitted from wall_elevations.walls" in out["note"]
    assert "omitted from wall_elevations" not in preview(model(), [walls(*items[:100])])["note"]


def test_only_new_walls_have_elevations():
    commands = [cmd("CreateSlabs", on("CreateSlabs", 1))]
    out = preview(three_stories(), commands)
    assert "wall_elevations" not in out and "wall_elevations" not in out["note"]
    assert "wall_elevations_checked" not in applied(three_stories(), commands)


# -- The levels the elevations were counted from are bound --

@pytest.mark.parametrize("level, text", [(3.5, "3.5 m"), (3.0001, "3.0001 m"), (None, "unreadable")])
def test_another_level_of_the_written_story_refuses_the_apply(level, text):
    gw = model()
    token = preview(gw, [walls(wall(1, zCoordinate=0.5))])["plan_token"]
    story_of(gw, 1)["level"] = level
    message = refused(gw, token, "preview again")
    assert f"The level of 2F (index 1) was 3.0 m at preview and is {text} now" in message


def test_names_and_the_levels_of_other_stories_do_not_matter():
    gw = model()
    token = preview(gw, [walls(wall(1)), cmd("CreateMorphs", {"floorIndex": 2})])["plan_token"]
    story_of(gw, 1)["name"] = "Level 2"
    for index in (-1, 0, 2):  # 2 holds a new Morph, whose elevation is not in the preview
        story_of(gw, index)["level"] -= 0.1
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]


def at_the_last_check(gw, change):
    """Run change after the checks of the apply and before the batch goes out."""
    real, seen = gw._t_GetProjectInfo, []

    def late(p):
        seen.append(1)
        if len(seen) == 4:  # the read with which the token is claimed
            change()
        return real(p)

    gw._t_GetProjectInfo = late
    return seen


def test_a_level_that_changes_just_before_sending_refuses_the_apply():
    gw = model()
    token = preview(gw, [walls(wall(1))])["plan_token"]
    seen = at_the_last_check(gw, lambda: story_of(gw, 1).update(level=3.5))
    refused(gw, token, r"was 3\.0 m at preview and is 3\.5 m now")
    assert len(seen) == 5  # the project is read once more after the stories


@pytest.mark.parametrize("other", [
    move(), cmd("CreateDoors", {"ownerWallId": {"guid": WALL}}, key="doorsData"),
    {"command": "DeleteElements", "parameters": {"elements": [{"elementId": {"guid": WALL}}]}}])
def test_the_refusal_names_the_level_even_when_existing_walls_moved_with_the_story(other):
    """Tapir gives an existing wall an absolute zCoordinate, so the level changes that wall too. The user hears of the
    level, not of a changed model or host wall, and is not asked to approve a deletion first."""
    gw = model()
    gw._t_CreateDoors = lambda p: {"elements": [put(gw, gw._created("Door"), 1)]}
    gw.elements[WALL]["details"]["zCoordinate"] = 3.0
    token = preview(gw, [walls(wall(1)), other])["plan_token"]
    story_of(gw, 1)["level"] = gw.elements[WALL]["details"]["zCoordinate"] = 3.5
    refused(gw, token, r"The level of 2F \(index 1\) was 3\.0 m at preview and is 3\.5 m now")


def test_the_stories_are_read_last_before_sending():
    gw = model()
    token, calls, real = preview(gw, [walls(wall(1))])["plan_token"], [], gw.tapir
    gw.tapir = lambda port, name, p=None: calls.append(name) or real(port, name, p)
    batch.apply_command_batch_impl(gw, 1, token)
    sent = calls.index("ExecuteCommands")
    assert calls[sent - 2:sent] == ["GetStories", "GetProjectInfo"]


# -- The bottom is read back --

def lifted(gw, by):
    """Archicad puts every new wall higher than the batch asked for."""
    real = gw._t_CreateWalls

    def create(p):
        out = real(p)
        for row, item in zip(out["elements"], p["wallsData"]):
            gw.elements[row["elementId"]["guid"]]["details"]["bottomOffset"] += by(item) if callable(by) else by
        return out

    gw._t_CreateWalls = create
    return gw


def test_a_wall_off_by_the_level_of_its_story_is_a_mismatch():
    """What happens when zCoordinate and an absolute elevation are mixed up: the story is right, the height is not."""
    gw = lifted(model(), lambda item: STORIES[item["floorIndex"]][1])
    out = applied(gw, [move(), walls(wall(0, zCoordinate=0.5), wall(2, zCoordinate=0.5))])
    assert out["stories_checked"] == 2 and out["story_mismatch"] == []
    assert not out["success"] and out["written"] is True and out["verification"] == "mismatch"
    guid = out["answers"][1]["response"]["elements"][1]["elementId"]["guid"]
    assert out["wall_elevation_mismatch"] == [
        {"commandIndex": 1, "item": 1, "guid": guid.lower(), "expected_m": 6.9, "read_back_m": 13.3}]
    assert out["wall_elevations_checked"] == 1 and out["wall_elevation_unverified"] == []


@pytest.mark.parametrize("by, ok", [(0.0, True), (0.001, True), (-0.001, True), (0.0012, False), (-0.0012, False)])
def test_the_tolerance_is_one_millimetre(by, ok):
    out = applied(lifted(model(), by), [walls(wall(2, zCoordinate=0.1))])
    assert out["success"] is ok and bool(out["wall_elevation_mismatch"]) is not ok


def test_a_wall_on_another_story_is_compared_by_its_absolute_elevation():
    out = applied(elsewhere(three_stories(), "CreateWalls", 0), [walls(wall(2, zCoordinate=0.5))])
    row, = out["wall_elevation_mismatch"]
    assert (row["expected_m"], row["read_back_m"]) == (6.5, 0.5) and out["story_mismatch"]


def after_the_write(gw, commands, change):
    token, real = preview(gw, commands)["plan_token"], gw._t_ExecuteCommands

    def execute(p):
        out = real(p)
        change(out)
        return out

    gw._t_ExecuteCommands = execute
    return batch.apply_command_batch_impl(gw, 1, token)


def test_a_level_that_changes_after_the_write_is_a_mismatch():
    gw = model()
    out = after_the_write(gw, [walls(wall(1))], lambda _: story_of(gw, 1).update(level=3.5))
    row, = out["wall_elevation_mismatch"]
    assert (row["expected_m"], row["read_back_m"]) == (3.0, 3.5) and not out["success"]


@pytest.mark.parametrize("value", [None, "0.0", math.nan])
def test_a_bottom_that_cannot_be_read_back_is_unverified(value):
    gw = model()

    def lose(_):
        for element in gw.elements.values():
            element["details"]["bottomOffset"] = value

    out = after_the_write(gw, [walls(wall(1))], lose)
    row, = out["wall_elevation_unverified"]
    assert "no bottom offset" in row["reason"] and row["read_back_m"] is None
    assert not out["success"] and out["verification"] == "unverified" and out["wall_elevations_checked"] == 0


def test_a_level_that_cannot_be_read_back_is_unverified():
    gw = model()
    out = after_the_write(gw, [walls(wall(1))], lambda _: gw.failing.add("GetStories"))
    assert "level of the story" in out["wall_elevation_unverified"][0]["reason"]
    assert not out["success"] and out["verification"] == "unverified"


def test_a_wall_without_a_guid_in_the_answer_is_unverified():
    out = after_the_write(model(), [walls(wall(1), wall(1))], lambda out: out["results"][0]["response"]["elements"].pop())
    assert [row["guid"] for row in out["wall_elevation_unverified"]] == [None, None]
    assert "no GUID" in out["wall_elevation_unverified"][0]["reason"] and not out["success"]


def test_a_wall_the_batch_deletes_again_is_not_judged():
    delete = {"command": "DeleteElements", "parameters": {"elements": [{"elementId": made(0)}]}}
    out = applied(model(), [walls(wall(1)), delete], allow_delete=True)
    assert out["success"] and out["wall_elevations_checked"] == 0 and out["wall_elevation_unverified"] == []


# -- A story the project does not have --

@pytest.mark.parametrize("name", CREATE)
def test_a_story_the_project_does_not_have_is_refused_before_the_trial_run(name):
    key, field, _ = CREATE[name]
    text = not_previewed([move(), cmd(name, on(name, 1), on(name, 7))], "no story of this project")
    named = " ('A')" if name == "CreateZones" else ""
    assert f"Command 1 ({name}), {key}[1]{named}: {field} is 7, which is no story of this project." in text
    assert f"{key}[0]" not in text and "Nothing was run" in text and "preview again" in text
    assert "Stories of the project: 1F (index 0), 2F (index 1), 3F (index 2)." in text


@pytest.mark.parametrize("index", [-2, 3])
def test_the_index_just_outside_the_stories_is_refused_and_the_outermost_are_not(index):
    not_previewed([walls(wall(index))], f"floorIndex is {index}, which is no story", model())
    assert preview(model(), [walls(wall(-1), wall(2))])["plan_token"]


def test_long_lists_in_the_refusal_are_cut():
    gw = FakeArchicad()
    for index in range(35):
        gw.add_story(index, f"S{index}", 3.0 * index)
    text = not_previewed([walls(*[wall(99)] * 12)], "no story", gw)
    assert "wallsData[9]" in text and "wallsData[10]" not in text and "And 2 more." in text
    assert "S29 (index 29), and 5 more." in text and "S30" not in text


@pytest.mark.parametrize("answer", [{}, {"stories": []}, {"stories": None}, {"actStory": 1, "stories": ["x"]}, "raise"])
def test_stories_that_cannot_be_read_refuse_new_elements_only(answer):
    def broken(p):
        if answer == "raise":
            raise RuntimeError("GetStories failed")
        return answer

    gw = model()
    token = preview(gw, [walls(wall(1))])["plan_token"]
    gw._t_GetStories = broken
    refused(gw, token, "Could not read the stories of the project")
    gw.batches = []
    not_previewed([walls(wall(1))], "Could not read the stories of the project", gw)
    assert applied(gw, [move()])["written"]  # no new element: the stories are not needed


def test_a_story_deleted_after_the_preview_refuses_the_apply():
    gw = model()
    token = preview(gw, [cmd("CreateMorphs", {"floorIndex": 2})])["plan_token"]
    gw.stories.remove(story_of(gw, 2))
    refused(gw, token, r"3F \(index 2\) is not in the project any more.*preview again")


def test_an_index_that_went_to_another_story_refuses_the_apply():
    """Archicad numbers the stories anew when one is deleted; Tapir's floorId stays with the story."""
    gw = model()
    token = preview(gw, [cmd("CreateMorphs", {"floorIndex": 1})])["plan_token"]
    gw.stories.remove(story_of(gw, 1))
    story_of(gw, 2)["index"] = 1
    refused(gw, token, r"2F \(index 1\) is another story now: 3F \(index 1\)")


def test_a_story_deleted_just_before_sending_refuses_the_apply():
    gw = model()
    token = preview(gw, [cmd("CreateMorphs", {"floorIndex": 2})])["plan_token"]
    at_the_last_check(gw, lambda: gw.stories.remove(story_of(gw, 2)))
    refused(gw, token, "is not in the project any more")


PROJECT_READS = 8  # four in the preview, four in the apply up to and with the one that claims the token


def test_a_batch_without_new_elements_reads_no_more_than_before():
    """One read of the current story with the elements at each of the three snapshots, none before sending."""
    gw, calls = model(), []
    real = gw.tapir
    gw.tapir = lambda port, name, p=None: calls.append(name) or real(port, name, p)
    assert applied(gw, [move()])["written"]
    sent = calls.index("ExecuteCommands", calls.index("ExecuteCommands") + 1)
    assert calls.count("GetStories") == 3 and calls[sent - 1] == "GetProjectInfo"
    assert calls[:sent].count("GetProjectInfo") == PROJECT_READS


# -- The project is read last before sending --

DOOR = cmd("CreateDoors", {"ownerWallId": {"guid": WALL}}, key="doorsData")
BOUND_OR_NOT = pytest.mark.parametrize("commands, is_bound", [([DOOR], True), ([walls(wall(1))], False)],
                                       ids=["bound to the current story", "not bound"])


def during_the_last_story_read(gw, change):
    """Run change while the stories are read for the last time, after the token is claimed."""
    real, seen = gw._t_GetStories, []

    def late(p):
        seen.append(1)
        if len(seen) == 2:  # the first read belongs to the checks before the token is claimed
            change()
        return real(p)

    gw._t_GetStories = late
    return seen


def model_with_doors():
    gw = model()
    gw._t_CreateDoors = lambda p: {"elements": [put(gw, gw._created("Door"), 1)]}
    return gw


@BOUND_OR_NOT
def test_another_project_opened_during_the_last_story_read_gets_nothing(commands, is_bound):
    """The other project has the same stories, so only the project itself tells them apart."""
    gw = model_with_doors()
    out = preview(gw, commands)
    assert out["new_elements"]["bound_to_current_story"] is is_bound
    seen = during_the_last_story_read(gw, lambda: setattr(gw, "project_location", "Fixtures/Other.pln"))
    text = refused(gw, out["plan_token"], "not the one of the preview any more.*Nothing was written.*preview again")
    assert len(seen) == 2 and len(gw.batches) == 1 and "used up" in text


@pytest.mark.parametrize("change", [lambda gw: gw.failing.add("GetProjectInfo"),
                                    lambda gw: setattr(gw, "_t_GetProjectInfo", lambda p: {}),
                                    lambda gw: setattr(gw, "project_location", "")], ids=["fails", "empty", "untitled"])
@BOUND_OR_NOT
def test_a_project_that_cannot_be_read_before_sending_gets_nothing(commands, is_bound, change):
    gw = model_with_doors()
    token = preview(gw, commands)["plan_token"]
    seen = during_the_last_story_read(gw, lambda: change(gw))
    refused(gw, token, "Could not read which project is open.*Nothing was written.*preview again")
    assert len(seen) == 2 and len(gw.batches) == 1


@BOUND_OR_NOT
def test_with_the_same_project_the_batch_is_sent_right_after_the_project_check(commands, is_bound):
    gw, calls = model_with_doors(), []
    token, real = preview(gw, commands)["plan_token"], gw.tapir
    gw.tapir = lambda port, name, p=None: calls.append(name) or real(port, name, p)
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]
    sent = calls.index("ExecuteCommands")
    assert calls[sent - 3:sent] == ["GetProjectInfo", "GetStories", "GetProjectInfo"]
