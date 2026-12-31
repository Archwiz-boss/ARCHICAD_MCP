"""Text edits cover the texts of the model, on one story or on all of them, and say so."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import edits
from fake_archicad import FakeArchicad, g

LAYOUT = g(900)


@pytest.fixture
def model(monkeypatch):
    """A text on each of two stories and one on a layout, which Archicad lists only while the layout is in front."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.0)
    for n, floor in ((1, 0), (2, 1), (3, 0)):
        m.add_element(g(n), "Text", floor, {"text": "old note", "position": {"x": 0.0, "y": float(n)}})
    m.elements[g(3)]["database"] = LAYOUT
    real = m._t_GetElementsByType

    def by_window(p):
        want = None if m.window in ("FloorPlan", "3DModel") else LAYOUT
        front, m.window = m.window, "FloorPlan"
        rows = real(p)["elements"]
        m.window = front
        return {"elements": [r for r in rows if m.elements[r["elementId"]["guid"]].get("database") == want]}

    monkeypatch.setattr(m, "_t_GetElementsByType", by_window)
    return m


def preview(m, story=None):
    return edits.preview_text_edits_impl(m, 1, "old", replace="new", story=story)


@pytest.mark.parametrize("window", ["Layout", "MasterLayout", "Worksheet", "Section", "Detail", "Unknown"])
@pytest.mark.parametrize("story", [None, "1F"])
def test_another_window_in_front_is_refused(model, window, story):
    model.window = window
    with pytest.raises(ArchicadDataError, match=f"in front in Archicad is {window}"):
        preview(model, story)
    assert model.elements[g(3)]["details"]["text"] == "old note"


@pytest.mark.parametrize("window", ["FloorPlan", "3DModel"])
def test_without_a_story_every_story_is_covered_and_no_layout(model, window):
    model.window = window
    out = preview(model)
    assert [r["guid"] for r in out["plan"]] == [g(1), g(2)]
    assert out["window"] == window and out["scope"] == "model texts on every story of the project"
    assert out["scope"] in out["note"] and window in out["note"]
    assert edits.apply_text_edits_impl(model, 1, out["plan_token"])["success"]
    assert model.elements[g(3)]["details"]["text"] == "old note"


def test_with_a_story_the_preview_names_it(model):
    out = preview(model, "2F")
    assert [r["guid"] for r in out["plan"]] == [g(2)]
    assert out["scope"] == "model texts on story 2F (index 1)" and out["scope"] in out["note"]


def test_a_window_changed_after_the_preview_is_refused(model):
    token = preview(model)["plan_token"]
    model.window = "Layout"
    with pytest.raises(ArchicadDataError):
        edits.apply_text_edits_impl(model, 1, token)
    assert model.elements[g(1)]["details"]["text"] == "old note"


def answer_for(model, monkeypatch, guid, change):
    real = model._t_GetDetailsOfElements

    def changed(p):
        rows = real(p)["detailsOfElements"]
        return {"detailsOfElements": [change(r) if i["elementId"]["guid"] == guid else r
                                      for i, r in zip(p["elements"], rows)]}

    monkeypatch.setattr(model, "_t_GetDetailsOfElements", changed)


@pytest.mark.parametrize("story", [None, "1F"])
@pytest.mark.parametrize("change, reason", [
    (lambda r: {"error": {"code": -5, "message": "broken"}}, "details unreadable: -5: broken"),
    (lambda r: {k: v for k, v in r.items() if k != "details"}, "text unreadable"),
    (lambda r: r | {"details": {"position": {"x": 0.0, "y": 0.0}}}, "text unreadable"),
])
def test_a_text_that_cannot_be_read_is_listed_as_skipped(model, monkeypatch, story, change, reason):
    answer_for(model, monkeypatch, g(1), change)
    out = preview(model, story)
    assert [(s["guid"], s["reason"]) for s in out["skipped"]] == [(g(1), reason)]
    assert g(1) not in [r["guid"] for r in out["plan"]]


def test_a_text_without_a_story_is_listed_when_a_story_was_asked_for(model, monkeypatch):
    answer_for(model, monkeypatch, g(2), lambda r: {k: v for k, v in r.items() if k != "floorIndex"})
    assert [(s["guid"], s["reason"]) for s in preview(model, "1F")["skipped"]] == [(g(2), "story unreadable")]
    assert g(2) in [r["guid"] for r in preview(model)["plan"]]  # the story does not matter here


def test_an_empty_text_is_no_failed_read(model):
    model.elements[g(1)]["details"]["text"] = ""
    assert preview(model)["skipped"] == []


def test_a_text_that_becomes_unreadable_after_the_preview_is_refused(model, monkeypatch):
    token = preview(model)["plan_token"]
    answer_for(model, monkeypatch, g(1), lambda r: {"error": {"code": -5, "message": "broken"}})
    with pytest.raises(ArchicadDataError):
        edits.apply_text_edits_impl(model, 1, token)
    assert model.elements[g(2)]["details"]["text"] == "old note"


def test_replacing_says_what_happens_to_the_formatting(model):
    model.elements[g(1)]["details"]["paragraphCount"] = 3
    model.elements[g(2)]["details"]["paragraphCount"] = 1
    note = preview(model)["note"]
    assert "indents and tab stops are cleared" in note and "not yet checked on a live Archicad" in note
    assert "1 of the 2 texts to change have several paragraphs." in note
    del model.elements[g(2)]["details"]["paragraphCount"]
    assert "several paragraphs; the number of paragraphs of 1 could not be read." in preview(model)["note"]


def test_a_move_alone_says_nothing_about_formatting(model):
    out = edits.preview_text_edits_impl(model, 1, "old", move_dx_m=1.0)
    assert len(out["plan"]) == 2 and "indents" not in out["note"]


def test_the_paragraph_count_is_not_part_of_the_checked_plan(model):
    out = preview(model)
    assert "paragraph" not in str({k: v for k, v in out.items() if k != "note"})
    model.elements[g(1)]["details"]["paragraphCount"] = 5
    assert edits.apply_text_edits_impl(model, 1, out["plan_token"])["success"]
