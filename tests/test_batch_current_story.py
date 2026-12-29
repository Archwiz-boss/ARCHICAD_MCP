"""homeStoryDifference counts from the story that is current in Archicad, so switching stories changes it."""
import pytest
from fake_archicad import FakeArchicad, g
from test_batch_write import MORPH, PROP, ZONE, height, prop

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch

LINK = {"homeStoryDifference": 0, "newCreationMode": False}  # the fake adds home story minus current story
DELETE = {"command": "DeleteElements", "parameters": {"elements": [{"elementId": {"guid": ZONE}}]}}


def model(link=LINK):
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    gw.add_story(1, "2F", 3.0)
    gw.shown_story = 1
    gw.add_element(ZONE, "Zone", 1, details={"height": 3.0, "linkToSettings": dict(link)}, props={PROP: "a"})
    return gw


def preview(gw, commands):
    result = batch.preview_command_batch_impl(gw, 1, commands)
    assert result["success"]
    return result["plan_token"]


def apply(gw, commands, token, **kw):
    """commands repeats the batch of the preview for the reader. Apply takes the token and the approval only."""
    return batch.apply_command_batch_impl(gw, 1, token, **kw)


def refused(gw, commands, token, match="plan_token"):
    with pytest.raises(ArchicadDataError, match=match):
        apply(gw, commands, token)
    assert all(b.get("dryRun") for b in gw.batches)


@pytest.mark.parametrize("window", ["FloorPlan", "3DModel"])
@pytest.mark.parametrize("link", [LINK, {"homeStoryDifference": 0}])  # shells report no newCreationMode
def test_switching_the_current_story_keeps_the_preview_valid_once(window, link):
    gw = model(link)
    commands = [height(ZONE, 3.5), prop("b")]
    token = preview(gw, commands)
    gw.shown_story, gw.window = 0, window
    assert apply(gw, commands, token)["success"]
    refused_again = pytest.raises(ArchicadDataError, match="plan_token")
    with refused_again:
        apply(gw, commands, token)
    assert sum(not b.get("dryRun") for b in gw.batches) == 1


def test_a_link_nested_in_the_details_is_converted_too():
    gw = model()
    real = gw._t_GetDetailsOfElements

    def nested(p):
        out = real(p)
        for row in out["detailsOfElements"]:
            if "details" in row:
                row["details"]["symbol"] = {"linkToSettings": row["details"].pop("linkToSettings")}
        return out

    gw._t_GetDetailsOfElements = nested
    token = preview(gw, [height(ZONE, 3.5)])
    gw.shown_story = 0
    assert apply(gw, [height(ZONE, 3.5)], token)["success"]


@pytest.mark.parametrize("current", [1, 0, 2])  # 2 keeps homeStoryDifference at 0, as in the preview
def test_an_element_moved_to_another_story_is_refused(current):
    gw = model()
    token = preview(gw, [height(ZONE, 3.5)])
    gw.elements[ZONE]["floorIndex"], gw.shown_story = 2, current
    refused(gw, [height(ZONE, 3.5)], token)


@pytest.mark.parametrize("current", [1, 0])
@pytest.mark.parametrize("change", [{"newCreationMode": True}, {"homeStoryDifference": 1}])
def test_a_changed_link_setting_is_refused(current, change):
    gw = model()
    token = preview(gw, [height(ZONE, 3.5)])
    gw.elements[ZONE]["details"]["linkToSettings"].update(change)
    gw.shown_story = current
    refused(gw, [height(ZONE, 3.5)], token)


def test_a_link_that_does_not_fit_the_home_story_is_only_valid_on_the_same_story():
    gw = model({"homeStoryDifference": 1})
    token = preview(gw, [height(ZONE, 3.5)])
    gw.shown_story = 0
    refused(gw, [height(ZONE, 3.5)], token)
    gw.shown_story = 1
    assert apply(gw, [height(ZONE, 3.5)], preview(gw, [height(ZONE, 3.5)]))["success"]


@pytest.mark.parametrize("answer", [None, True, "1", 0.5, float("nan"), "raise", "missing"])
def test_an_unreadable_current_story_is_refused_in_preview_and_apply(answer):
    def broken(p):
        if answer == "raise":
            raise RuntimeError("GetStories failed")
        return {} if answer == "missing" else {"actStory": answer}

    gw = model()
    token = preview(gw, [height(ZONE, 3.5)])
    gw._t_GetStories = broken
    refused(gw, [height(ZONE, 3.5)], token, "current story")
    with pytest.raises(ArchicadDataError, match="current story"):
        preview(gw, [height(ZONE, 3.5)])


def test_elements_without_a_story_link_do_not_need_the_current_story():
    gw = model()
    del gw.elements[ZONE]["details"]["linkToSettings"]
    gw.failing.add("GetStories")
    assert apply(gw, [height(ZONE, 3.5)], preview(gw, [height(ZONE, 3.5)]))["success"]


@pytest.mark.parametrize("after", [False, True])
def test_a_story_switch_while_reading_is_refused(after):
    gw = model()
    real = gw._t_GetDetailsOfElements
    token = preview(gw, [height(ZONE, 3.5)])

    def switching(p):
        if not after:
            gw.shown_story = 0
        out = real(p)
        gw.shown_story = 0
        return out

    gw._t_GetDetailsOfElements = switching
    refused(gw, [height(ZONE, 3.5)], token, "changed while")
    gw.shown_story = 1
    with pytest.raises(ArchicadDataError, match="changed while"):
        preview(gw, [height(ZONE, 3.5)])


# A copy has no story field, so the batch stays bound to the story that was current at preview.
COPY = [height(ZONE, 3.5), {"command": "MoveElements", "parameters": {"elementsWithMoveVectors": [
    {"elementId": {"guid": ZONE}, "moveVector": {"x": 1.0, "y": 0.0}, "copy": True}]}}]
RELATIVE = [{"command": "ModifyZones", "parameters": {"zonesWithDetails": [
    {"elementId": {"guid": ZONE}, "height": 3.5, "linkToSettings": {"homeStoryDifference": 0}}]}}]


@pytest.mark.parametrize("commands", [COPY, RELATIVE])
def test_a_batch_that_can_depend_on_the_current_story_stays_bound_to_it(commands):
    gw = model()
    gw._t_MoveElements = lambda p: {"executionResults": [{"success": True}]}
    token = preview(gw, commands)
    gw.shown_story = 0
    refused(gw, commands, token, "current story")
    gw.shown_story = 1
    assert apply(gw, commands, preview(gw, commands))["written"]


def test_a_new_element_with_a_written_story_does_not_bind_the_batch():
    gw, commands = model(), [height(ZONE, 3.5), MORPH]
    token = preview(gw, commands)
    gw.shown_story = 0
    assert apply(gw, commands, token)["success"]


def test_deletion_still_needs_approval_after_a_story_switch():
    gw = model()
    token = preview(gw, [DELETE])
    gw.shown_story = 0
    refused(gw, [DELETE], token, "approve the deletion")
    assert apply(gw, [DELETE], token, allow_delete=True)["success"]
