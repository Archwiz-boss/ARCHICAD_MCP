"""Text edits on layouts and worksheets the user names: which pages, which texts, and what is checked before and after."""

import copy

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import edits, page_texts
from fake_archicad import FakeArchicad, g, text_details, text_run

A1, A2, WS, MASTER = g(901), g(902), g(903), g(904)  # databases
NAV_A1, NAV_A2, NAV_WS, NAV_MASTER = g(801), g(802), g(803), g(804)  # navigator items

class Model(FakeArchicad):
    def __init__(self):
        super().__init__()
        self.sent = []

    def tapir(self, port, command, parameters=None):
        self.sent.append((command, copy.deepcopy(parameters or {})))
        return super().tapir(port, command, parameters)

    def named(self, command):
        return [p for c, p in self.sent if c == command]

    def add_page(self, map_id, item_type, name, number, nav, database, db_type):
        self.add_nav(map_id, item_type, name, number, guid=nav)
        self.databases[nav] = database
        self.dbs.append({"type": db_type, "databaseId": {"guid": database}, "name": name, "referenceId": number})

    def add_text(self, n, database, text="old note", editable=True, hotlink=None, **changes):
        self.add_element(g(n), "Text", 0, text_details(text, **changes), editable=editable, hotlink=hotlink)
        if database:
            self.elements[g(n)]["database"] = database

    def text(self, n):
        return self.elements[g(n)]["details"]["text"]


@pytest.fixture
def m():
    """Two layouts, a worksheet and a master layout with a text each, and one text in the model."""
    m = Model()
    m.header_only_elsewhere = True
    m.add_story(0, "1F")
    m.dbs = []
    m.add_page("LayoutBook", "LayoutItem", "Plans", "A-101", NAV_A1, A1, "Layout")
    m.add_page("LayoutBook", "LayoutItem", "Sections", "A-102", NAV_A2, A2, "Layout")
    m.add_page("LayoutBook", "MasterLayoutItem", "A3 frame", "", NAV_MASTER, MASTER, "MasterLayout")
    m.add_page("ProjectMap", "WorksheetDrawingItem", "Notes", "W-01", NAV_WS, WS, "Worksheet")
    m.add_nav("ProjectMap", "SectionItem", "Cut", "S-01", guid=g(805))
    for n, database in ((1, None), (11, A1), (12, A1), (21, A2), (31, WS), (41, MASTER)):
        m.add_text(n, database)
    return m


def preview(m, layouts=("A-101",), worksheets=None, search="old", replace="new", **kwargs):
    return edits.preview_text_edits_impl(m, 1, search, replace=replace, layouts=list(layouts) if layouts else layouts,
                                         worksheets=worksheets, **kwargs)


def apply(m, out):
    return edits.apply_text_edits_impl(m, 1, out["plan_token"])


def planned(out):
    return [r["guid"] for r in out["plan"]]


def assert_nothing_written(m):
    assert not m.named("SetDetailsOfElements") and not m.named("ModifyTexts")


# ---------------------------------------------------------------- without layouts and worksheets

@pytest.mark.parametrize("replace", ["new", None], ids=["replace", "move"])
def test_model_reports_unreadable_memos_without_changing_writes(m, replace):
    m.add_text(2, None)
    m.add_text(3, None, "")
    m.elements[g(2)]["text_memo_unreadable"] = True
    out = preview(m, layouts=None, replace=replace, move_dx_m=0.01 if replace is None else 0)
    assert planned(out) == [g(1)]
    for result in (out, apply(m, out)):
        assert result["unreadable_match_unknown"] == 1
        assert result["skipped"] == [{"guid": g(2), "reason": "text unreadable", "match_unknown": True}]
        assert "look at them in Archicad" in result["note"]
    assert [item["elementId"]["guid"] for call in m.named("ModifyTexts") for item in call["textsWithDetails"]] == [g(1)]


def test_without_pages_only_model_texts_and_the_old_command(m):
    real = m._t_GetElementsByType
    m._t_GetElementsByType = lambda p: {"elements": [r for r in real(p)["elements"]
                                                     if not m.elements[r["elementId"]["guid"]].get("database")]}
    out = edits.preview_text_edits_impl(m, 1, "old", replace="new")
    assert set(out) == {"story", "window", "scope", "plan", "skipped", "plan_token", "preview_only", "note"}
    assert planned(out) == [g(1)] and apply(m, out)["success"]
    assert m.named("ModifyTexts") and not m.named("SetDetailsOfElements")
    assert {c for c, _ in m.sent} <= {"GetProjectInfo", "GetCurrentWindowType", "GetElementsByType",
                                      "GetDetailsOfElements", "ModifyTexts"}
    assert [m.text(n) for n in (11, 12, 21, 31, 41)] == ["old note"] * 5


@pytest.mark.parametrize("version", ["3.0.0", "3.1.9", "3.2.0-beta", None])
def test_an_older_tapir_is_refused_for_pages_only(m, version):
    m.tapir_version = version
    with pytest.raises(ArchicadDataError, match="need Tapir 3.2.0 or later"):
        preview(m)
    m.elements = {k: v for k, v in m.elements.items() if not v.get("database")}
    assert planned(edits.preview_text_edits_impl(m, 1, "old", replace="new")) == [g(1)]


# ---------------------------------------------------------------- which pages

@pytest.mark.parametrize("ref", ["A-101", "Plans", "A-101 Plans", NAV_A1, NAV_A1.lower(), A1])
def test_a_layout_is_found_by_number_name_or_guid(m, ref):
    out = preview(m, [ref])
    assert planned(out) == [g(11), g(12)]
    assert [(p["kind"], p["number"], p["name"], p["guid"], p["matched"]) for p in out["pages"]] == [
        ("layout", "A-101", "Plans", NAV_A1, 2)]


def test_one_page_changes_and_nothing_else_does(m):
    before = {n: copy.deepcopy(m.elements[g(n)]) for n in (1, 21, 31, 41)}
    m.window = "Section"  # any window can be in front, and none is switched
    result = apply(m, preview(m))
    assert result["success"] and result["changed_as_planned"] == 2
    assert [m.text(n) for n in (11, 12)] == ["new note"] * 2
    assert {n: m.elements[g(n)] for n in before} == before
    assert m.window == "Section" and not m.named("ChangeWindow") and not m.named("ModifyTexts")


def test_several_pages_are_listed_and_changed_one_by_one(m):
    out = preview(m, ["A-101", "A-102"], ["Notes"])
    assert [(p["label"], p["to_change"]) for p in out["pages"]] == [
        ("layout A-101 Plans", 2), ("layout A-102 Sections", 1), ("worksheet W-01 Notes", 1)]
    assert [r["page"] for r in out["plan"]] == ["layout A-101 Plans"] * 2 + ["layout A-102 Sections", "worksheet W-01 Notes"]
    result = apply(m, out)
    assert result["success"] and [(p["attempted"], p["failed"]) for p in result["pages"]] == [(2, 0), (1, 0), (1, 0)]
    assert m.text(1) == m.text(41) == "old note"


def test_two_layouts_with_one_name_are_not_chosen_between(m):
    m.add_page("LayoutBook", "LayoutItem", "Plans", "A-103", g(806), g(906), "Layout")
    m.add_text(61, g(906))
    with pytest.raises(ArchicadDataError) as error:
        preview(m, ["Plans"])
    assert all(x in str(error.value) for x in ("2 layouts match", "A-101 Plans", "A-103 Plans", NAV_A1, g(806)))
    assert planned(preview(m, [g(806)])) == [g(61)]


def test_a_number_that_is_the_name_of_another_layout_is_ambiguous(m):
    m.add_page("LayoutBook", "LayoutItem", "A-101", "B-1", g(806), g(906), "Layout")
    with pytest.raises(ArchicadDataError, match="2 layouts match"):
        preview(m, ["A-101"])


def test_two_pages_of_one_name_named_by_guid_stay_apart(m):
    m.add_page("LayoutBook", "LayoutItem", "Plans", "A-101", g(806), g(906), "Layout")
    m.add_text(61, g(906))
    out = preview(m, [NAV_A1, g(806)])
    assert len({p["label"] for p in out["pages"]}) == 2
    assert [(p["attempted"], p["failed"]) for p in apply(m, out)["pages"]] == [(2, 0), (1, 0)]


def test_an_unknown_page_lists_the_similar_or_all_pages(m):
    with pytest.raises(ArchicadDataError, match="No layout has .*'plan'.*Similar layouts: 'A-101 Plans'") as error:
        preview(m, ["plan"])
    assert "Sections" not in str(error.value)
    with pytest.raises(ArchicadDataError, match="Available layouts: .*A-101 Plans.*A-102 Sections"):
        preview(m, ["Z-9"])
    with pytest.raises(ArchicadDataError, match="No layout has"):
        preview(m, [g(77)])


def test_a_layout_number_with_different_case_is_refused(m):
    with pytest.raises(ArchicadDataError, match="No layout has .*'a-101'.*Similar layouts: 'A-101 Plans'"):
        preview(m, ["a-101"])
    assert not m.named("GetElementsByType")
    assert_nothing_written(m)


@pytest.mark.parametrize("layouts, worksheets, says", [
    (["Notes"], None, "'Notes' is not a layout: .*worksheet"), (None, ["Plans"], "'Plans' is not a worksheet: .*layout"),
    (None, ["Cut"], "'Cut' is not a worksheet: .*section"), (["A3 frame"], None, "is a master layout.*every layout"),
    ([MASTER], None, "is a master layout"), (None, [NAV_MASTER], "is a master layout"),
    (["A-101", "A3 frame"], None, "is a master layout"), (["A-101", "Plans"], None, "are the same layout"),
])
def test_the_wrong_kind_a_master_layout_and_a_page_named_twice_are_refused(m, layouts, worksheets, says):
    with pytest.raises(ArchicadDataError, match=says):
        preview(m, layouts, worksheets)
    assert not m.named("GetElementsByType")


def test_a_master_layout_that_the_navigator_calls_a_layout_is_refused(m):
    m.dbs[0]["type"] = "MasterLayout"
    with pytest.raises(ArchicadDataError, match="is a master layout"):
        preview(m)
    m.dbs[0]["type"] = "Detail"
    with pytest.raises(ArchicadDataError, match="does not confirm"):
        preview(m)


@pytest.mark.parametrize("layouts", [[], [""], ["A-101", " "]])
def test_there_is_no_way_to_ask_for_all_layouts(m, layouts):
    with pytest.raises(ArchicadDataError, match="no way to ask for all of them"):
        edits.preview_text_edits_impl(m, 1, "old", replace="new", layouts=layouts)


@pytest.mark.parametrize("story", ["1F", 0, ""])
def test_story_together_with_pages_is_refused(m, story):
    with pytest.raises(ArchicadDataError, match="not both"):
        preview(m, story=story)
    assert m.sent == []


def test_a_page_archicad_cannot_open_refuses_the_whole_preview_and_names_it(m):
    m.unopened = {WS}
    with pytest.raises(ArchicadDataError, match="could not read the texts of worksheet W-01 Notes.*open it once"):
        preview(m, ["A-101"], ["Notes"])


def test_a_page_whose_texts_give_only_headers_is_refused(m):
    real = m._t_GetDetailsOfElements
    m._t_GetDetailsOfElements = lambda p: real({k: v for k, v in p.items() if k != "readFromOtherDatabases"})
    with pytest.raises(ArchicadDataError, match="could not read the texts of layout A-101 Plans.*headers"):
        preview(m)


def test_an_answer_that_does_not_confirm_the_page_is_refused(m):
    real = m._t_GetElementsByType
    m._t_GetElementsByType = lambda p: {"elements": real(p)["elements"]}
    with pytest.raises(ArchicadDataError, match="did not confirm the page"):
        preview(m)


def test_a_page_guid_is_only_ever_sent_as_a_database(m):
    apply(m, preview(m, [A1, "A-102"], ["Notes"]))

    def guids(value, key=None):
        if isinstance(value, dict):
            for k, v in value.items():
                yield from guids(v, k if k != "guid" else key)
        elif isinstance(value, list):
            for v in value:
                yield from guids(v, key)
        else:
            yield key, value

    places = {key for _, p in m.sent for key, value in guids(p) if value in (A1, A2, WS)}
    assert places == {"databaseId"}
    assert not any(database in str(preview(m, ["A-102"], search="new")) for database in (A1, A2, WS))


# ---------------------------------------------------------------- which texts

def change_style(d, **changes):
    d["style"] |= changes


CASES = {
    "several_paragraphs": [lambda d: d.update(paragraphCount=2), lambda d: d.update(text="old\nx", rawText="old\nx")],
    "word_wrap": [lambda d: d.update(width=40.0), lambda d: change_style(d, nonBreaking=False)],
    "local_formatting": [lambda d: d.update(runs=[text_run("old "), text_run("note", bold=True)]),
                         lambda d: d.update(runs=[text_run("old note", heightOverride=5.0)]),
                         lambda d: d.update(runs=[text_run("old note", penIndex=9)])],
    "width_or_spacing": [lambda d: change_style(d, widthFactor=0.8), lambda d: change_style(d, charSpaceFactor=1.2)],
    "unreadable": [lambda d: d.pop("runs"), lambda d: d.pop("width"), lambda d: d.pop("style"), lambda d: d.pop("rawText"),
                   lambda d: d.pop("paragraphCount"), lambda d: d["style"].pop("nonBreaking"),
                   lambda d: d["style"].pop("widthFactor"), lambda d: d["style"].pop("charSpaceFactor"),
                   lambda d: d["style"].pop("penIndex"), lambda d: d["runs"][0].pop("bold"), lambda d: d.update(runs=[])],
    "autotext": [lambda d: d.update(rawText="old <PROJECTNAME>"),
                 lambda d: (change_style(d, effectProtected=True), d["runs"][0].update(effectProtected=True))],
}


@pytest.mark.parametrize("reason, change", [(r, c) for r, changes in CASES.items() for c in changes])
def test_a_text_whose_formatting_would_be_lost_is_left_out_but_can_be_moved(m, reason, change):
    change(m.elements[g(11)]["details"])
    before = copy.deepcopy(m.elements[g(11)]["details"])
    out = preview(m, move_dx_m=0.01)
    assert planned(out) == [g(12)]
    assert [(s["guid"], s["reasons"]) for s in out["skipped"]] == [(g(11), [reason])]
    assert out["summary"]["not_changed_by_reason"] == {reason: 1}
    assert apply(m, out)["success"] and m.elements[g(11)]["details"] == before

    moved = preview(m, replace=None, move_dx_m=0.01)
    assert planned(moved) == [g(11)] and moved["skipped"] == []
    assert apply(m, moved)["success"]
    assert m.elements[g(11)]["details"] == before | {"position": {"x": pytest.approx(0.11), "y": 0.2}}


@pytest.mark.parametrize("editable, hotlink, hidden, reason, says", [
    (False, None, False, "not_editable", "locked layer"), (True, g(70), False, "hotlinked", "hotlinked"),
    (False, None, True, "not_editable", "hidden layer"),
])
@pytest.mark.parametrize("replace, dx", [("new", 0.0), (None, 0.01)])
def test_locked_hidden_and_hotlinked_texts_are_left_out(m, editable, hotlink, hidden, reason, says, replace, dx):
    m.elements[g(11)] |= {"editable": editable, "hotlink": hotlink}
    m.hidden = {g(11)} if hidden else set()
    out = preview(m, replace=replace, move_dx_m=dx)
    assert planned(out) == [g(12)] and out["skipped"][0]["reasons"] == [reason] and says in out["skipped"][0]["reason"]


def test_a_text_of_another_page_is_left_out(m):
    real = m._t_GetContainingDatabases
    m._t_GetContainingDatabases = lambda p: {"databases": [
        {"databaseId": {"guid": MASTER}} if i["elementId"]["guid"] == g(11) else r
        for i, r in zip(p["elements"], real(p)["databases"])]}
    out = preview(m)
    assert planned(out) == [g(12)] and out["skipped"][0]["reasons"] == ["other_page"]


def test_a_containing_database_error_prevents_writing(m, monkeypatch):
    out = preview(m)
    real = m._t_GetContainingDatabases

    def with_error(p):
        rows = real(p)
        for index, item in enumerate(p["elements"]):
            if item["elementId"]["guid"] == g(11):
                rows["databases"][index] = {"error": {"code": -1, "message": "Failed to get the containing database"}}
        return rows

    monkeypatch.setattr(m, "_t_GetContainingDatabases", with_error)
    with pytest.raises(ArchicadDataError, match="no longer matches"):
        apply(m, out)
    assert_nothing_written(m)
    retry = preview(m)
    assert planned(retry) == [g(12)]
    skipped, = retry["skipped"]
    assert skipped["guid"] == g(11) and skipped["reasons"] == ["unreadable"]
    assert apply(m, retry)["attempted"] == 1
    assert m.text(11) == "old note"


def test_new_content_that_looks_like_autotext_is_left_out(m):
    out = preview(m, replace="<PROJECTNAME>")
    assert out["plan"] == [] and out["summary"]["not_changed_by_reason"] == {"autotext": 2}


def test_a_line_break_in_replace_is_refused(m):
    with pytest.raises(ArchicadDataError, match="line break"):
        preview(m, replace="a\nb")


def test_the_summary_comes_first_and_counts_what_is_not_done(m):
    m.elements[g(11)]["details"] |= {"paragraphCount": 3, "width": 40.0}
    m.elements[g(21)]["editable"] = False
    m.add_text(22, A2, "nothing here")
    m.elements[g(22)]["details"].pop("text")
    out = preview(m, ["A-101", "A-102"], move_dy_m=0.005)
    assert next(iter(out)) == "read_first"
    assert out["summary"] == {
        "matched": 3, "to_change": 1, "not_changed": 2, "already_as_wanted": 0,
        "not_changed_by_reason": {"several_paragraphs": 1, "word_wrap": 1, "not_editable": 1}, "unreadable_match_unknown": 1}
    text = "\n".join(out["read_first"])
    assert "1 of 3 matching texts will be changed, 2 will NOT be changed" in text
    assert "by hand in Archicad" in text and "not finished after the apply" in text
    assert "1 more texts on these pages could not be read" in text
    assert "it is not known whether any of the 1 texts to change has them. This does not mean that they have none" in text
    assert "the alignment and line spacing of the whole text" in text
    assert "0.001 is 1 mm on the printed sheet" in text and "worksheets in" not in text
    result = apply(m, out)
    assert result["success"] and result["not_changed"] == 2 and "by hand" in result["note"]


@pytest.mark.parametrize("replace", ["new", None], ids=["replace", "move"])
def test_unreadable_text_memo_is_reported_in_preview_and_apply(m, replace):
    m.elements[g(11)]["text_memo_unreadable"] = True
    out = preview(m, replace=replace, move_dx_m=0.01 if replace is None else 0)
    assert out["summary"]["unreadable_match_unknown"] == 1
    assert out["pages"][0]["unreadable_match_unknown"] == 1
    assert planned(out) == [g(12)]
    skipped, = out["skipped"]
    assert skipped["guid"] == g(11) and skipped["match_unknown"]
    assert any("look at them in Archicad" in line for line in out["read_first"])
    result = apply(m, out)
    assert result["unreadable_match_unknown"] == 1
    assert result["skipped"] == [skipped]
    assert result["attempted"] == 1
    assert "look at them in Archicad" in result["note"]


@pytest.mark.parametrize("count", [{}, {"paragraphCount": -1}, {"paragraphCount": True}, {"paragraphCount": "1"}])
def test_empty_text_without_a_positive_numeric_paragraph_count_is_unreadable(m, count):
    d = m.elements[g(11)]["details"]
    d.pop("paragraphCount")
    d.update(text="", **count)
    assert preview(m)["summary"]["unreadable_match_unknown"] == 1


def test_readable_empty_text_does_not_match(m):
    m.add_text(11, A1, "")
    out = preview(m)
    assert out["summary"]["unreadable_match_unknown"] == 0
    assert planned(out) == [g(12)]


def test_a_move_alone_says_nothing_about_indents(m):
    assert "indents" not in "\n".join(preview(m, replace=None, move_dx_m=0.01)["read_first"])
    assert "indents" in "\n".join(preview(m)["read_first"])


# ---------------------------------------------------------------- between preview and apply

def rename(m):
    m.project_item("LayoutBook")["children"][0]["navigatorItem"]["name"] = "Plans 2"


def replace_page(m):
    m.databases[NAV_A1] = A2


def remove_page(m):
    del m.project_item("LayoutBook")["children"][0]


@pytest.mark.parametrize("change", [
    lambda m: m.elements[g(11)]["details"].update(text="old notes", rawText="old notes"),
    lambda m: m.elements[g(11)]["details"].update(position={"x": 0.3, "y": 0.2}),
    lambda m: m.elements[g(11)]["details"].update(width=40.0),
    lambda m: change_style(m.elements[g(11)]["details"], widthFactor=0.9),
    lambda m: change_style(m.elements[g(11)]["details"], penIndex=3),
    lambda m: m.elements[g(11)]["details"]["runs"][0].update(bold=True),
    lambda m: m.elements[g(11)].update(editable=False), lambda m: m.elements[g(11)].update(database=A2),
    lambda m: m.elements.pop(g(11)), lambda m: m.add_text(13, A1), lambda m: m.add_text(13, A1, "other"),
    rename, replace_page, remove_page, lambda m: m.unopened.add(A1), lambda m: setattr(m, "tapir_version", "3.1.0"),
    lambda m: setattr(m, "project_location", "Fixtures/Other.pln"),
])
@pytest.mark.parametrize("replace, dx", [("new", 0.0), (None, 0.01)])
def test_any_change_after_the_preview_refuses_the_apply(m, change, replace, dx):
    out = preview(m, replace=replace, move_dx_m=dx)
    change(m)
    with pytest.raises(ArchicadDataError, match="(?i)preview again"):
        apply(m, out)
    assert_nothing_written(m)
    with pytest.raises(ArchicadDataError):  # the token is gone
        apply(m, out)
    assert_nothing_written(m)


def test_the_token_is_used_once(m):
    out = preview(m)
    assert apply(m, out)["success"]
    with pytest.raises(ArchicadDataError, match="plan_token is used"):
        apply(m, out)
    assert len(m.named("SetDetailsOfElements")) == 1


# ---------------------------------------------------------------- after the write

def test_only_the_planned_fields_are_sent(m):
    apply(m, preview(m, replace=None, move_dx_m=0.01))
    apply(m, preview(m))
    moves, texts = m.named("SetDetailsOfElements")
    assert all(set(i["details"]["typeSpecificDetails"]) == {"position"} for i in moves["elementsWithDetails"])
    assert all(i["details"] == {"typeSpecificDetails": {"text": "new note"}} for i in texts["elementsWithDetails"])


def test_success_without_a_change_is_a_failure(m):
    out = preview(m)
    m.silently_drop_writes = True
    result = apply(m, out)
    assert not result["success"] and result["changed_as_planned"] == 0 and result["write_failed"] == []
    assert {x["reason"] for x in result["read_back_mismatch"]} == {"the text is unchanged, whatever Archicad answered"}
    assert "Check the model" in result["note"]


def test_a_page_that_fails_while_writing_is_reported_text_by_text_and_not_retried(m):
    out = preview(m, ["A-101", "A-102"])
    real = m._t_SetDetailsOfElements

    def closing(p):
        m.unopened = {A2}
        return real(p)

    m._t_SetDetailsOfElements = closing
    result = apply(m, out)
    assert not result["success"] and result["changed_as_planned"] == 2
    assert [(x["guid"], x["page"]) for x in result["write_failed"]] == [(g(21), "layout A-102 Sections")]
    assert [x["fields"] for x in result["read_back_mismatch"]] == [["unreadable"]]
    assert [(p["attempted"], p["failed"]) for p in result["pages"]] == [(2, 0), (1, 1)]
    assert len(m.named("SetDetailsOfElements")) == 1 and m.text(11) == "new note"


@pytest.mark.parametrize("after, field", [
    (lambda e: e["details"].update(text="else", rawText="else"), "text"),
    (lambda e: e["details"].update(rawText="<X>"), "rawText"),
    (lambda e: e["details"].update(position={"x": 0.2, "y": 0.2}), "position.x"),
    (lambda e: e["details"].update(width=30.0), "width"),
    (lambda e: change_style(e["details"], justification="Right"), "style.justification"),
    (lambda e: e["details"]["runs"][0].update(bold=True), "runs[0].bold"),
    (lambda e: e.update(database=A2), "page"),
])
def test_a_text_that_does_not_read_back_as_planned_is_reported(m, after, field):
    out = preview(m)
    real = m._t_SetDetailsOfElements

    def write(p):
        answer = real(p)
        after(m.elements[g(11)])
        return answer

    m._t_SetDetailsOfElements = write
    result = apply(m, out)
    assert not result["success"] and result["changed_as_planned"] == 1
    assert [x["guid"] for x in result["read_back_mismatch"]] == [g(11)]
    assert field in result["read_back_mismatch"][0]["fields"]


def test_a_move_that_changes_the_formatting_is_reported(m):
    m.elements[g(11)]["details"]["width"] = 40.0
    out = preview(m, replace=None, move_dx_m=0.01)
    real = m._t_SetDetailsOfElements

    def write(p):
        answer = real(p)
        m.elements[g(11)]["details"]["width"] = 0.0
        return answer

    m._t_SetDetailsOfElements = write
    assert [x["fields"] for x in apply(m, out)["read_back_mismatch"]] == [["width"]]


def test_autotext_may_show_another_value_after_a_move(m):
    m.elements[g(11)]["details"]["rawText"] = "old <TIME>"
    out = preview(m, replace=None, move_dx_m=0.01)
    real = m._t_SetDetailsOfElements

    def write(p):
        answer = real(p)
        m.elements[g(11)]["details"]["text"] = "old 12:01"
        return answer

    m._t_SetDetailsOfElements = write
    assert apply(m, out)["success"]


def test_the_undo_note_gives_no_number(m):
    note = apply(m, preview(m))["note"]
    assert "is not known" in note and "Do not assume that one Undo" in note
    out = preview(m, ["A-102"])
    m._t_SetDetailsOfElements = lambda p: {"executionResults": [{"success": False, "error": {"code": 1, "message": "no"}}]}
    assert "refused every item" in apply(m, out)["note"]


def test_a_short_answer_says_that_the_result_is_unknown(m):
    out = preview(m)
    m._t_SetDetailsOfElements = lambda p: {"executionResults": [{"success": True}]}
    with pytest.raises(ArchicadDataError, match="Result unknown: batch 1, 2 item"):
        apply(m, out)


def test_more_than_one_batch(m, monkeypatch):
    monkeypatch.setattr(page_texts, "WRITE_BATCH", 2)
    result = apply(m, preview(m, ["A-101", "A-102"], ["Notes"]))
    assert result["success"] and [len(p["elementsWithDetails"]) for p in m.named("SetDetailsOfElements")] == [2, 2]


def test_already_as_wanted_is_not_written(m):
    m.add_text(13, A1, "new")
    out = preview(m, search="new", replace="new")
    assert out["plan"] == [] and out["summary"]["already_as_wanted"] == 1
    assert any("will not be written" in line for line in out["read_first"])
    assert apply(m, out)["attempted"] == 0
    assert_nothing_written(m)


def test_unchanged_content_is_omitted_from_a_combined_write(m):
    m.add_text(11, A1, "NEW note")
    m.add_text(12, A1, "new note")
    out = preview(m, search="new", replace="new", move_dx_m=0.01)
    assert any("will only be moved" in line for line in out["read_first"])
    assert apply(m, out)["success"]
    items = m.named("SetDetailsOfElements")[0]["elementsWithDetails"]
    assert items[0]["details"]["typeSpecificDetails"] == {"text": "new note", "position": {"x": 0.11, "y": 0.2}}
    assert items[1]["details"]["typeSpecificDetails"] == {"position": {"x": 0.11, "y": 0.2}}


def test_unchanged_replacement_keeps_the_existing_skip_checks(m):
    m.elements[g(11)]["details"]["width"] = 40.0
    out = preview(m, replace="old", move_dx_m=0.01)
    assert out["skipped"][0]["guid"] == g(11)
    assert "word_wrap" in out["skipped"][0]["reasons"]
    assert planned(out) == [g(12)]
