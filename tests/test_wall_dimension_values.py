"""Wall thickness dimensions: the value each one is expected to show, and the value read back after the write."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import sheets
from fake_archicad import FakeArchicad, g

BASIC, COMPOSITE, PROFILE = g(1), g(2), g(3)
SKINS = g(50)
COMMAND = "CreateWallThicknessDimensions"


def add_wall(gw, guid, name, y=0, **details):
    gw.add_element(guid, "Wall", 0, {
        "geometryType": "Straight", "begCoordinate": {"x": 0, "y": y}, "endCoordinate": {"x": 6, "y": y},
        "begThickness": 0.2, "height": 3} | details, eid=name)


@pytest.fixture
def gw():
    m = FakeArchicad()
    m.add_story(0, "1F")
    m.composites[SKINS] = [("Finish", 0.1), ("Other", 0.05), ("Other", 0.025), ("Core", 0.1), ("Finish", 0.012)]
    add_wall(m, BASIC, "A")
    add_wall(m, COMPOSITE, "B", 2, begThickness=0.287, structureType="Composite", compositeId={"guid": SKINS})
    return m


def preview(gw, *walls):
    return sheets.preview_wall_thickness_dimensions_impl(gw, 1, "1F", list(walls) or None)


def apply(gw, p, *walls):
    return sheets.apply_wall_thickness_dimensions_impl(gw, 1, "1F", p["plan_token"], list(walls) or None)


def sent(gw):
    return [w for w in gw.writes if COMMAND in w]


def answer(gw, monkeypatch, command, change):
    """Let change(reply) edit what Archicad answers to one command."""
    tapir = gw.tapir

    def dispatch(port, name, params=None):
        reply = tapir(port, name, params)
        return change(reply) if name == command else reply

    monkeypatch.setattr(gw, "tapir", dispatch)


# ---- preview --------------------------------------------------------------

def test_preview_gives_the_expected_value_and_marks_composites(gw):
    p = preview(gw)
    a, b = p["plan"]
    assert (a["structure"], a["thickness_m"], a["expected_value_m"], a["expected_basis"]) == (
        "Basic", 0.2, 0.2, "wall_thickness")
    assert "expected_note" not in a
    assert (b["structure"], b["thickness_m"], b["core_thickness_m"], b["expected_value_m"], b["expected_basis"]) == (
        "Composite", 0.287, 0.1, 0.1, "core_thickness")
    assert "core thickness" in b["expected_note"] and "not the total" in b["expected_note"]
    assert p["summary"] == {"walls": 2, "composite_walls": 1, "expected_value_unknown": 0}
    assert "1 composite wall" in p["note"] and "core thickness, not the total" in p["note"]


@pytest.mark.parametrize("skins, reason", [
    (None, "could not be read"),
    ([], "could not be read"),
    ([("Finish", 0.087), ("Other", 0.2)], "no skin is marked as core"),
    ([("Core", 0.1), ("Other", 0.087), ("Core", 0.1)], "not next to each other"),
    ([("Core", 0.1), ("Other", 0.087), ("Core", 0.1)], "tried on only a few walls in Archicad"),
    ([("Finish", 0.037), ("Core", 0.15), ("Core", 0.1)], "several core skins, which was tried on only a few walls in Archicad"),
    ([("Finish", 0.1), ("Core", 0.1)], "do not add up"),
    ([("Finish", 0.187), ("Core", None)], "could not be read"),
], ids=["missing", "empty", "no-core", "split-core", "split-core-untried", "several-cores", "other-total",
        "no-thickness"])
def test_core_thickness_that_cannot_be_computed_is_unknown(gw, skins, reason):
    if skins is None:
        del gw.composites[SKINS]
    else:
        gw.composites[SKINS] = skins
    p = preview(gw)
    row = p["plan"][1]
    assert row["expected_value_m"] is None and row["core_thickness_m"] is None and row["expected_basis"] == "unknown"
    assert row["thickness_m"] == 0.287 and reason in row["expected_note"]
    assert "core thickness" in row["expected_note"] and "read back" in row["expected_note"]
    assert p["summary"] == {"walls": 2, "composite_walls": 1, "expected_value_unknown": 1}
    assert "unknown for 1" in p["note"]
    assert "will show" not in row["expected_note"] and "will show the core" not in p["note"]


def test_only_composites_with_a_known_core_are_said_to_show_it(gw):
    add_wall(gw, PROFILE, "C", 4, begThickness=0.287, structureType="Composite", compositeId={"guid": SKINS},
             profileType="Slanted")
    p = preview(gw)
    known, slanted = p["plan"][1:]
    assert "will show the core thickness" in known["expected_note"]
    assert "will show" not in slanted["expected_note"] and "Slanted" in slanted["expected_note"]
    assert p["summary"]["composite_walls"] == 2 and p["summary"]["expected_value_unknown"] == 1
    assert "1 composite wall(s) with a known core" in p["note"] and "unknown for 1" in p["note"]


def _first(change):
    def edit(reply):
        change(reply["composites"])
        return reply
    return edit


@pytest.mark.parametrize("change", [
    _first(lambda rows: rows[0]["attributeId"].update(guid=g(77))),
    _first(lambda rows: rows.append(dict(rows[0]))),
    _first(lambda rows: rows[0]["skins"][3].update(thickness=10 ** 400)),
    _first(lambda rows: rows[0].update(skins="x")),
], ids=["other-composite", "extra-row", "huge-thickness", "text"])
def test_composite_reply_that_does_not_fit_is_unknown(gw, change, monkeypatch):
    answer(gw, monkeypatch, "GetComposites", change)
    assert [r["expected_basis"] for r in preview(gw)["plan"]] == ["wall_thickness", "unknown"]


def test_failed_composite_read_does_not_stop_the_preview(gw):
    gw.failing.add("GetComposites")
    p = preview(gw)
    assert [r["expected_basis"] for r in p["plan"]] == ["wall_thickness", "unknown"]


@pytest.mark.parametrize("details", [
    {"structureType": "Profile"}, {"structureType": None}, {"profileType": "Slanted"}, {"profileType": "Trapez"},
    {"begThickness": None}, {"begThickness": 0}, {"structureType": "Composite", "compositeId": None},
], ids=str)
def test_wall_kinds_not_covered_live_are_unknown(gw, details):
    add_wall(gw, PROFILE, "C", 4, **details)
    row = preview(gw, PROFILE)["plan"][0]
    assert row["expected_value_m"] is None and row["expected_basis"] == "unknown" and row["expected_note"]


# ---- apply ----------------------------------------------------------------

def test_matching_values_are_checked(gw):
    out = apply(gw, preview(gw))
    assert out["success"] and out["verification"] == "checked"
    assert [(r["wall"], r["expected_value_m"], r["read_value_m"]) for r in out["created"]] == [
        ("A", 0.2, 0.2), ("B", 0.1, 0.1)]
    assert out["values_matched"] == 2 and out["value_mismatch"] == [] and out["value_not_checked"] == []
    assert out["status"] == "2 of 2 dimensions created; all values match" and "NOT" not in out["note"]


@pytest.mark.parametrize("wall, shown, expected", [(BASIC, 0.15, 0.2), (COMPOSITE, 0.287, 0.1), (BASIC, 0.2001, 0.2),
                                                   (BASIC, 0, 0.2)])
def test_other_value_is_no_success(gw, wall, shown, expected):
    gw.dimension_values[wall] = shown
    p = preview(gw)
    before = set(gw.elements)
    out = apply(gw, p)
    assert not out["success"] and out["verification"] == "mismatch" and out["values_matched"] == 1
    row, = out["value_mismatch"]
    assert (row["wall_guid"], row["expected_value_m"], row["read_value_m"]) == (wall, expected, shown)
    assert row["dimension_guid"] in gw.elements and len(set(gw.elements) - before) == 2  # nothing was deleted
    assert "already in the model" in out["note"] and "Undo" in out["note"]
    assert len(sent(gw)) == 1 and out["status"] == "2 of 2 dimensions created; values: 1 match, 1 DIFFER"


def test_number_format_is_no_difference(gw):
    gw.dimension_values[BASIC] = 0.200000001
    assert apply(gw, preview(gw))["verification"] == "checked"


def test_unknown_expected_value_is_listed_as_not_checked(gw):
    add_wall(gw, PROFILE, "C", 4, structureType="Profile", begThickness=0.33)
    out = apply(gw, preview(gw))
    assert out["verification"] == "unverified" and out["values_matched"] == 2 and out["value_mismatch"] == []
    row, = out["value_not_checked"]
    assert (row["wall"], row["expected_value_m"], row["read_value_m"]) == ("C", None, 0.33)
    assert "expected value unknown" in row["reason"] and "'Profile'" in row["reason"]
    assert "NOT all values were checked" in out["note"]
    assert not out["success"] and out["status"] == "3 of 3 dimensions created; values: 2 match, 1 NOT CHECKED"
    assert out["note"].startswith(out["status"])
    for text in ("already in the model", "C: expected value unknown", "check them by hand in Archicad", "Undo"):
        assert text in out["note"]
    assert "fail" not in out["note"].lower() and row["dimension_guid"] in gw.elements


def test_mismatch_outranks_not_checked(gw):
    add_wall(gw, PROFILE, "C", 4, structureType="Profile")
    gw.dimension_values[BASIC] = 0.5
    out = apply(gw, preview(gw))
    assert not out["success"] and out["verification"] == "mismatch" and len(out["value_not_checked"]) == 1
    assert "NOT all values were checked" in out["note"] and len(out["value_mismatch"]) == 1
    assert out["status"] == "3 of 3 dimensions created; values: 1 match, 1 DIFFER, 1 NOT CHECKED"


def test_failed_value_read_is_not_checked(gw):
    gw.failing.add("GetDimensionData")
    out = apply(gw, preview(gw))
    assert len(out["created"]) == 2 and out["verification"] == "unverified" and out["values_matched"] == 0
    assert all("GetDimensionData failed" in r["reason"] and r["read_value_m"] is None for r in out["value_not_checked"])
    assert not out["success"]


def test_nothing_more_is_read_after_a_failed_batch(gw, monkeypatch):
    for i in range(100, 220):
        add_wall(gw, g(i), f"M{i}", i)
    p = preview(gw)
    tapir, calls = gw.tapir, []

    def second_fails(port, name, params=None):
        if name == "GetDimensionData":
            calls.append(len(params["elements"]))
            if len(calls) == 2:
                raise TimeoutError("No reply")
        return tapir(port, name, params)

    monkeypatch.setattr(gw, "tapir", second_fails)
    out = apply(gw, p)
    assert calls == [50, 50]
    assert out["values_matched"] == 50 and out["value_not_checked_total"] == 72 and not out["success"]
    assert all("GetDimensionData failed (TimeoutError" in r["reason"] for r in out["value_not_checked"])
    assert sum(r["read_value_m"] is None for r in out["created"]) == 72
    assert "62 more in value_not_checked" in out["note"]


def test_dimensions_after_a_failed_batch_are_said_to_be_not_read(gw):
    walls = [({"wall_guid": BASIC}, g(i)) for i in range(1000, 1060)]
    gw.failing.add("GetDimensionData")
    reasons = [reason for _, reason in sheets._dimension_values(gw, 1, walls)]
    assert all("GetDimensionData failed" in r for r in reasons[:50])
    assert set(reasons[50:]) == {"not read, because reading an earlier batch did not work"}


def test_same_guid_for_two_walls_is_not_checked(gw, monkeypatch):
    add_wall(gw, PROFILE, "C", 4)
    gw.dimension_values[BASIC] = 0.5  # its dimension is lost behind the GUID of the last one
    p = preview(gw)

    def repeat(reply):
        reply["elements"][0] = {"elementId": {"guid": reply["elements"][2]["elementId"]["guid"].upper()}}
        return reply

    answer(gw, monkeypatch, COMMAND, repeat)
    tapir = gw.tapir
    monkeypatch.setattr(gw, "tapir", lambda port, name, params=None: tapir(port, name, params if name not in (
        "GetDetailsOfElements", "GetDimensionData") else params | {
            "elements": [{"elementId": {"guid": e["elementId"]["guid"].lower()}} for e in params["elements"]]}))
    out = apply(gw, p)
    assert not out["success"] and out["verification"] == "unverified" and out["values_matched"] == 1
    assert [r["wall"] for r in out["value_not_checked"]] == ["A", "C"]
    assert all("same GUID" in r["reason"] for r in out["value_not_checked"])


@pytest.mark.parametrize("change", [
    lambda row: row.update(error="text"),
    lambda row: row["witnessPoints"][1].update(dimensionValue=10 ** 400),
    lambda row: row["elementId"].update(guid=g(77)),  # another dimension of the same wall
], ids=["error-text", "huge", "other-dimension"])
def test_one_unusable_row_keeps_the_other_results(gw, change, monkeypatch):
    p = preview(gw)

    def edit(reply):
        change(reply["dimensionsData"][0])
        return reply

    answer(gw, monkeypatch, "GetDimensionData", edit)
    out = apply(gw, p)
    assert out["values_matched"] == 1 and out["verification"] == "unverified" and not out["success"]
    row, = out["value_not_checked"]
    assert row["wall"] == "A" and row["reason"] and row["read_value_m"] is None


def _points(change):
    def edit(reply):
        for row in reply["dimensionsData"]:
            change(row)
        return reply
    return edit


@pytest.mark.parametrize("change", [
    lambda reply: {},
    lambda reply: None,
    lambda reply: {"dimensionsData": reply["dimensionsData"][:1]},
    lambda reply: {"dimensionsData": [None, None]},
    lambda reply: {"dimensionsData": [{"error": {"code": -1, "message": "x"}}] * 2},
    lambda reply: {"dimensionsData": reply["dimensionsData"][::-1]},
    _points(lambda row: row.pop("witnessPoints")),
    _points(lambda row: row["witnessPoints"].pop()),
    _points(lambda row: row["witnessPoints"].append(dict(row["witnessPoints"][1]))),
    _points(lambda row: row["witnessPoints"][1].pop("dimensionValue")),
    _points(lambda row: row["witnessPoints"][1].update(dimensionValue=float("nan"))),
    _points(lambda row: row["witnessPoints"][1].update(dimensionValue=True)),
    _points(lambda row: row["witnessPoints"][0].update(dimensionValue=0.1)),
    _points(lambda row: row["witnessPoints"][1].update(content="CustomText")),
    _points(lambda row: row["witnessPoints"][0].pop("baseElementId")),
    _points(lambda row: row["witnessPoints"][1].update(baseElementId={"guid": g(77)})),
], ids=["empty", "null", "short", "null-rows", "errors", "reordered", "no-points", "one-point", "three-points",
        "no-value", "nan", "bool", "two-values", "typed-text", "static-point", "other-wall"])
def test_incomplete_value_reply_is_not_checked(gw, change, monkeypatch):
    p = preview(gw)
    answer(gw, monkeypatch, "GetDimensionData", change)
    out = apply(gw, p)
    assert out["verification"] == "unverified" and out["values_matched"] == 0 and out["value_mismatch"] == []
    assert len(out["created"]) == len(out["value_not_checked"]) == 2
    assert all(r["reason"] for r in out["value_not_checked"])


def test_guid_letter_case_is_no_difference(gw, monkeypatch):
    p = preview(gw)

    def upper(row):
        row["elementId"]["guid"] = row["elementId"]["guid"].upper()
        for point in row["witnessPoints"]:
            point["baseElementId"]["guid"] = point["baseElementId"]["guid"].upper()

    answer(gw, monkeypatch, "GetDimensionData", _points(upper))
    assert apply(gw, p)["verification"] == "checked"


def test_missing_dimension_is_still_a_read_back_mismatch(gw):
    gw.silently_drop_writes = True
    out = apply(gw, preview(gw))
    assert not out["success"] and len(out["read_back_mismatch"]) == 2
    assert out["verification"] == "mismatch" and out["value_not_checked"] == []


def test_refused_dimension_is_never_all_checked(gw, monkeypatch):
    p = preview(gw)

    def refuse(reply):
        reply["elements"][0] = {"error": {"code": -1, "message": "refused"}}
        return reply

    answer(gw, monkeypatch, COMMAND, refuse)
    out = apply(gw, p)
    assert not out["success"] and len(out["write_failed"]) == 1 and out["values_matched"] == 1
    assert out["verification"] == "unverified" and out["status"] == "1 of 2 dimensions created; all values match"


AGAIN = "would add a second dimension to the walls that already have one"


def _refuse_first(reply):
    return {"elements": [{"error": {"code": -1, "message": "refused"}}] + reply["elements"][1:]}


def _refuse_all(reply):
    return {"elements": [{"error": {"code": -1, "message": "refused"}}] * len(reply["elements"])}


def _lose_first(reply):
    if set(reply["detailsOfElements"][0]) <= {"type", "floorIndex"}:  # the read-back, not the read of the walls
        reply["detailsOfElements"][0] = {"error": {"code": -1, "message": "gone"}}
    return reply


@pytest.mark.parametrize("command, change, warned", [
    (COMMAND, _refuse_first, True), ("GetDetailsOfElements", _lose_first, True),
    ("GetDimensionData", lambda reply: {}, True), (COMMAND, _refuse_all, False), (COMMAND, lambda reply: reply, False),
], ids=["one-refused", "one-lost", "not-checked", "none-created", "all-match"])
def test_warns_about_applying_again_when_dimensions_were_created(gw, command, change, warned, monkeypatch):
    p = preview(gw)
    answer(gw, monkeypatch, command, change)
    out = apply(gw, p)
    assert (AGAIN in out["note"]) == warned
    assert ("only the walls without a dimension" in out["note"]) == warned


def test_values_stay_with_their_walls_when_one_dimension_is_missing(gw, monkeypatch):
    add_wall(gw, PROFILE, "C", 4, begThickness=0.33)
    p = preview(gw)
    answer(gw, monkeypatch, "GetDetailsOfElements", _lose_first)
    out = apply(gw, p)
    assert [(r["wall"], r["read_value_m"]) for r in out["created"]] == [("A", None), ("B", 0.1), ("C", 0.33)]
    assert [r["wall"] for r in out["read_back_mismatch"]] == ["A"]
    assert out["values_matched"] == 2 and out["value_mismatch"] == [] and out["value_not_checked"] == []


def test_same_guid_in_other_letter_case_is_not_checked(gw, monkeypatch):
    gw._n = 0xABCDEF  # GUIDs with letters
    add_wall(gw, PROFILE, "C", 4)
    p = preview(gw)
    tapir = gw.tapir

    def dispatch(port, name, params=None):
        if name in ("GetDetailsOfElements", "GetDimensionData"):  # Archicad takes a GUID in either letter case
            params = params | {"elements": [{"elementId": {"guid": e["elementId"]["guid"].lower()}}
                                            for e in params["elements"]]}
        reply = tapir(port, name, params)
        if name == COMMAND:
            last = reply["elements"][2]["elementId"]["guid"]
            assert last != last.upper()
            reply["elements"][0] = {"elementId": {"guid": last.upper()}}
        return reply

    monkeypatch.setattr(gw, "tapir", dispatch)
    out = apply(gw, p)
    assert [r["wall"] for r in out["value_not_checked"]] == ["A", "C"] and out["values_matched"] == 1
    assert all("same GUID" in r["reason"] for r in out["value_not_checked"])


def test_long_lists_give_the_total_and_what_was_left_out(gw):
    for i in range(100, 160):
        add_wall(gw, g(i), f"M{i}", i)
        gw.dimension_values[g(i)] = 0.5
        add_wall(gw, g(i + 100), f"P{i}", i, structureType="Profile")
    out = apply(gw, preview(gw))
    for name in ("value_mismatch", "value_not_checked"):
        assert len(out[name]) == 50 and out[f"{name}_total"] == 60 and out[f"{name}_omitted"] == 10
    assert len(out["created"]) == 122 and all(r["read_value_m"] is not None for r in out["created"])


def _basic_walls(gw, count):
    for guid in (BASIC, COMPOSITE):
        del gw.elements[guid]
    for i in range(100, 100 + count):
        add_wall(gw, g(i), f"M{i}", i)


ONE_UNDO = "Writes are not atomic. Undo in Archicad (Ctrl+Z) if the result is not wanted."


@pytest.mark.parametrize("walls, steps", [(1, 1), (50, 1), (51, 2), (100, 2), (101, 3)])
def test_note_says_how_many_undo_steps_the_write_took(gw, walls, steps):
    _basic_walls(gw, walls)
    out = apply(gw, preview(gw))
    assert out["success"] and len(sent(gw)) == steps
    if steps == 1:
        assert out["note"] == f"{out['status']}. {ONE_UNDO}"
    else:
        assert f"Press Undo (Ctrl+Z) {steps} times" in out["note"] and ONE_UNDO not in out["note"]


@pytest.mark.parametrize("walls, differ, unchecked", [
    (50, "can take the write back with Undo.", "Undo takes the write back if it is not wanted."),
    (60, "can take the whole write back with Undo, pressed 2 times.",
     "Undo, pressed 2 times, takes the whole write back if it is not wanted."),
])
def test_every_mention_of_undo_gives_the_same_number(gw, walls, differ, unchecked):
    _basic_walls(gw, walls)
    gw.dimension_values[g(100)] = 0.5
    gw.elements[g(101)]["details"]["structureType"] = "Profile"
    note = apply(gw, preview(gw))["note"]
    assert differ in note and unchecked in note


def _refuse_batch(number):
    calls = []

    def change(reply):
        calls.append(1)
        return _refuse_all(reply) if len(calls) == number else reply
    return change


@pytest.mark.parametrize("refused", [1, 2, 3])
def test_batch_without_a_dimension_is_no_undo_step(gw, refused, monkeypatch):
    """Archicad 28 keeps no undo step for a batch in which every wall failed: counting it would undo earlier work."""
    _basic_walls(gw, 150)
    p = preview(gw)
    answer(gw, monkeypatch, COMMAND, _refuse_batch(refused))
    out = apply(gw, p)
    assert len(out["created"]) == 100 and "Press Undo (Ctrl+Z) 2 times" in out["note"]


def test_partly_refused_batch_is_still_an_undo_step(gw, monkeypatch):
    _basic_walls(gw, 60)
    p = preview(gw)
    answer(gw, monkeypatch, COMMAND, _refuse_first)
    assert "Press Undo (Ctrl+Z) 2 times" in apply(gw, p)["note"]


# ---- the structure is bound to the preview ---------------------------------

def _basic(gw):
    gw.elements[COMPOSITE]["details"]["structureType"] = "Basic"


def _other_composite(gw):
    gw.composites[g(51)] = list(gw.composites[SKINS])
    gw.elements[COMPOSITE]["details"]["compositeId"] = {"guid": g(51)}


def _other_core(gw):  # same total
    gw.composites[SKINS] = [("Finish", 0.05), ("Other", 0.05), ("Other", 0.025), ("Core", 0.15), ("Finish", 0.012)]


def _other_skins(gw):  # same total and core
    gw.composites[SKINS] = [("Finish", 0.05), ("Other", 0.1), ("Other", 0.025), ("Core", 0.1), ("Finish", 0.012)]


def _unreadable(gw):
    gw.failing.add("GetComposites")


def _slanted(gw):
    gw.elements[COMPOSITE]["details"]["profileType"] = "Slanted"


@pytest.mark.parametrize("change", [_basic, _other_composite, _other_core, _other_skins, _unreadable, _slanted])
def test_changed_structure_is_refused_before_writing(gw, change):
    p = preview(gw)
    change(gw)
    for _ in range(2):
        with pytest.raises(ArchicadDataError, match="plan_token.*[Cc]heck the model"):
            apply(gw, p)
    assert not sent(gw)


def test_other_profile_is_refused_before_writing(gw):
    add_wall(gw, PROFILE, "C", 4, structureType="Profile", profileId={"guid": g(60)})
    p = preview(gw)
    gw.elements[PROFILE]["details"]["profileId"] = {"guid": g(61)}
    with pytest.raises(ArchicadDataError, match="plan_token"):
        apply(gw, p)
    assert not sent(gw)


@pytest.mark.parametrize("details, reason", [
    ({"structureType": "Composite", "compositeId": {"guid": SKINS}}, "no skin is marked as core"),
    ({"structureType": "Profile"}, "complex profile"),
    ({"profileType": "Slanted"}, "Slanted"),
    ({"profileType": "Trapez"}, "Trapez"),
], ids=["no-core", "complex-profile", "slanted", "double-slanted"])
def test_wall_kinds_tried_on_a_few_walls_say_so(gw, details, reason):
    gw.composites[SKINS] = [("Finish", 0.1), ("Other", 0.1)]
    add_wall(gw, PROFILE, "C", 4, **details)
    row = preview(gw, PROFILE)["plan"][0]
    assert reason in row["expected_note"] and "tried on only a few walls in Archicad" in row["expected_note"]
    assert row["expected_value_m"] is None and row["expected_basis"] == "unknown"


def test_wall_kind_never_tried_does_not_claim_a_trial(gw):
    add_wall(gw, PROFILE, "C", 4, structureType="Other")
    assert "were not tried in Archicad" in preview(gw, PROFILE)["plan"][0]["expected_note"]


@pytest.mark.parametrize("walls", [3, 60])
def test_note_does_not_ask_to_undo_when_no_dimension_was_created(gw, walls, monkeypatch):
    _basic_walls(gw, walls)
    p = preview(gw)
    answer(gw, monkeypatch, COMMAND, _refuse_all)
    out = apply(gw, p)
    assert not out["created"] and not out["success"]
    assert "Archicad refused every item." in out["note"] and "Nothing was written" not in out["note"]
    assert ONE_UNDO not in out["note"] and "times" not in out["note"]


def test_batch_without_a_clear_answer_makes_the_number_of_undos_uncertain(gw, monkeypatch):
    _basic_walls(gw, 60)
    p, calls = preview(gw), []

    def second_silent(reply):
        calls.append(1)
        return reply | {"elements": [{} for _ in reply["elements"]]} if len(calls) == 2 else reply

    answer(gw, monkeypatch, COMMAND, second_silent)
    out = apply(gw, p)
    assert ONE_UNDO in out["note"] and "The result of 10 item(s) is unknown" in out["note"]
