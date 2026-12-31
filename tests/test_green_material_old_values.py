"""Green material write: a field that no longer holds the value read at preview is not overwritten."""

import pytest

from archicad_study_mcp.archicad.common import UNDEFINED_TEXT, ArchicadDataError
from archicad_study_mcp.tools import greenmaterial as gm
from fake_archicad import FakeArchicad, g

FLAG, NAME, RATIO = g(20), g(21), g(22)
ARGS = {"certified": True, "slots": {"Mat1": {"Name": "New board"}}, "as_of": "2099-12-21"}
USED = "plan_token is used, unknown"


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F")
    m.add_property(FLAG, "Green Material", "GreenMaterial_Certified", value_type="Boolean")
    m.add_property(NAME, "Green Material", "GreenMaterial_Mat1_Name")
    m.add_property(RATIO, "Green Material", "GreenMaterial_RecycledRatio", value_type="Real")
    for n in (1, 2, 3):
        m.add_element(g(n), "Wall", 0, {}, {FLAG: "False", NAME: "Old board", RATIO: "0.3"})
    return m


def preview(m, elements=(1,), **args):
    return gm.preview_green_material_write_impl(m, 1, [g(n) for n in elements], **(args or ARGS))


def apply(m, token, elements=(1,), allow_expired=False, **args):
    """elements and args repeat those of the preview for the reader. Apply takes the token and the approval only."""
    return gm.apply_green_material_write_impl(m, 1, token, allow_expired=allow_expired)


def refused(m, token, elements=(1,), **args):
    """The error of an apply that has to write nothing and use up the preview."""
    before = {guid: dict(e["props"]) for guid, e in m.elements.items()}
    with pytest.raises(ArchicadDataError) as caught:
        apply(m, token, elements, **args)
    assert not m.writes and before == {guid: e["props"] for guid, e in m.elements.items()}
    text = str(caught.value)
    assert "Nothing was written" in text and "preview again" in text
    with pytest.raises(ArchicadDataError, match=USED):
        apply(m, token, elements, **args)
    assert not m.writes
    return text


@pytest.mark.parametrize("old, new, was, now", [
    ("Old board", "Other board", '"Old board"', '"Other board"'),
    (None, "Other board", "(undefined)", '"Other board"'),
    ("", "Other board", '""', '"Other board"'),
    ("Old board", None, '"Old board"', "(undefined)"),
    ("Old board", "", '"Old board"', '""'),
    (None, "", "(undefined)", '""'),
    ("", None, '""', "(undefined)"),
    (None, UNDEFINED_TEXT, "(undefined)", '"<Undefined>"'),
    (UNDEFINED_TEXT, None, '"<Undefined>"', "(undefined)"),
    ("001", "1", '"001"', '"1"'),
    ("Old board", "New board", '"Old board"', '"New board"'),
], ids=["replaced", "filled", "empty-text-filled", "cleared", "cleared-to-empty-text", "undefined-to-empty-text",
        "empty-text-to-undefined", "undefined-to-literal", "literal-to-undefined", "same-number-other-text",
        "someone-wrote-the-same-value"])
def test_changed_old_value_is_not_overwritten(model, old, new, was, now):
    model.elements[g(1)]["props"][NAME] = old
    token = preview(model)["plan_token"]
    model.elements[g(1)]["props"][NAME] = new
    text = refused(model, token)
    assert f"element {g(1)}, GreenMaterial_Mat1_Name: was {was} at preview, is now {now}" in text
    assert "GreenMaterial_Certified" not in text


def test_one_changed_element_stops_the_whole_batch(model):
    token = preview(model, (1, 2, 3))["plan_token"]
    model.elements[g(2)]["props"][FLAG] = "True"
    text = refused(model, token, (1, 2, 3))
    assert g(2) in text and g(1) not in text and g(3) not in text


def test_many_changes_are_shortened_with_the_total(model):
    ids = range(100, 125)
    for n in ids:
        model.add_element(g(n), "Wall", 0, {}, {FLAG: "False", NAME: "Old board"})
    token = preview(model, ids)["plan_token"]
    for n in ids:
        model.elements[g(n)]["props"][NAME] = "Other board"
    text = refused(model, token, ids)
    assert text.count("at preview, is now") == 10 and "first 10 of 25" in text


def test_a_change_hidden_by_rounding_is_seen(model, monkeypatch):
    """Archicad rounds the displayed number; the typed value is exact."""
    read = model._t_GetPropertyValuesOfElements

    def rounded(p):
        out = read(p)
        for row in out["propertyValuesForElements"]:
            for cell in row["propertyValues"]:
                cell["propertyValue"]["value"] = f"{float(cell['propertyValue']['value']):.2f}"
        return out

    monkeypatch.setattr(model, "_t_GetPropertyValuesOfElements", rounded)
    model.elements[g(1)]["props"][RATIO] = "0.301"
    token = preview(model, recycled_ratio=0.5)["plan_token"]
    model.elements[g(1)]["props"][RATIO] = "0.304"
    text = refused(model, token, recycled_ratio=0.5)
    assert 'was "0.30" (exactly 0.301) at preview, is now "0.30" (exactly 0.304)' in text


@pytest.mark.parametrize("old, new, was, now", [
    ("0.30099999999999999", "0.3010000001", '"0.30099999999999999" (exactly 0.301)', '"0.3010000001"'),
    ("0.3010000001", "0.3010000002", '"0.3010000001"', '"0.3010000002"'),
    ("0", "0.0000000001", '"0" (exactly 0.0)', '"0.0000000001"'),
])
def test_a_typed_value_with_fewer_digits_is_not_called_exact(model, monkeypatch, old, new, was, now):
    """Archicad 28 gives the text in full and rounds the typed number to 9 decimals."""
    typed = model._t_GetTypedPropertyValuesOfElements

    def rounded(p):
        out = typed(p)
        for row in out["propertyValuesForElements"]:
            for cell in row["propertyValues"]:
                cell["propertyValue"]["value"] = round(float(cell["propertyValue"]["value"]), 9)
        return out

    monkeypatch.setattr(model, "_t_GetTypedPropertyValuesOfElements", rounded)
    model.elements[g(1)]["props"][RATIO] = old
    token = preview(model, recycled_ratio=0.5)["plan_token"]
    model.elements[g(1)]["props"][RATIO] = new
    assert f"was {was} at preview, is now {now}. Nothing" in refused(model, token, recycled_ratio=0.5)


@pytest.mark.parametrize("case", ["read error", "not available", "element gone", "status unknown", "no exact number",
                                  "command failed"])
def test_unreadable_old_value_is_refused_with_its_place(model, case, monkeypatch):
    args, field = ARGS, "GreenMaterial_Mat1_Name"
    if case == "status unknown":
        model.elements[g(2)]["props"][NAME] = None
    if case == "no exact number":
        args, field = {"recycled_ratio": 0.5}, "GreenMaterial_RecycledRatio"
    token = preview(model, (1, 2), **args)["plan_token"]
    if case == "read error":
        model.read_errors.add((g(2), NAME))
    elif case == "not available":
        del model.elements[g(2)]["props"][NAME]
    elif case == "status unknown":
        model.typed_unreadable.add(NAME)
    elif case == "no exact number":
        model.typed_unreadable.add(RATIO)
    elif case == "command failed":
        model.failing.add("GetPropertyValuesOfElements")
    else:  # deleted after the list of editable elements was read
        read = model._t_GetPropertyValuesOfElements

        def gone(p):
            model.elements.pop(g(2), None)
            return read(p)

        monkeypatch.setattr(model, "_t_GetPropertyValuesOfElements", gone)
        with pytest.raises(ArchicadDataError) as caught:
            apply(model, token, (1, 2), **args)
        assert not model.writes and f"element {g(2)}, {field}: " in str(caught.value)
        return
    text = refused(model, token, (1, 2), **args)
    reason = "not available for this element" if case == "not available" else "read failed ("
    assert "could not be read" in text and f"element {g(2)}, {field}: {reason}" in text


def test_preview_gives_no_token_when_a_property_is_not_available_or_fails_to_read(model):
    del model.elements[g(1)]["props"][NAME]
    model.read_errors.add((g(2), FLAG))
    p = preview(model, (1, 2, 3))
    assert p["plan_token"] is None and p["unreadable_total"] == 2
    assert [(u["guid"], u["property"], u["reason"]) for u in p["unreadable_fields"]] == [
        (g(1), "GreenMaterial_Mat1_Name", "not_available"), (g(2), "GreenMaterial_Certified", "read_failed")]
    assert "cannot be applied" in p["note"] and "1 not available for the element, 1 failed to read" in p["note"]
    with pytest.raises(ArchicadDataError, match=USED):
        apply(model, p["plan_token"], (1, 2, 3))
    assert not model.writes


def test_many_unreadable_fields_are_shortened_with_the_total(model):
    ids = range(100, 160)
    for n in ids:
        model.add_element(g(n), "Wall", 0, {}, {FLAG: "False", NAME: "Old board"})
    token = preview(model, ids)["plan_token"]
    for n in ids:
        del model.elements[g(n)]["props"][NAME]
    p = preview(model, ids)
    assert p["plan_token"] is None and len(p["unreadable_fields"]) == 50 and p["unreadable_total"] == 60
    text = refused(model, token, ids)
    assert text.count("not available for this element") == 10 and "first 10 of 60" in text


def test_second_preview_is_refused_after_the_first_changed_the_values(model):
    first, same = preview(model)["plan_token"], preview(model)["plan_token"]
    second = preview(model, certified=True)["plan_token"]  # another plan that writes the same field
    assert apply(model, first)["success"]
    model.writes.clear()
    with pytest.raises(ArchicadDataError, match="identical preview has already been applied"):
        apply(model, same)
    assert not model.writes
    assert 'GreenMaterial_Certified: was "False" at preview, is now "True"' in refused(model, second)


def empty_reply(m, monkeypatch, reply):
    """Archicad answers for the name on the second wall with neither a value nor an error."""
    read = m._t_GetPropertyValuesOfElements

    def hollow(p):
        out = read(p)
        column = [x["propertyId"]["guid"] for x in p["properties"]].index(NAME)
        for item, row in zip(p["elements"], out["propertyValuesForElements"]):
            if item["elementId"]["guid"] == g(2):
                row["propertyValues"][column] = dict(reply)
        return out

    monkeypatch.setattr(m, "_t_GetPropertyValuesOfElements", hollow)


EMPTY_REPLIES = pytest.mark.parametrize("reply", [{}, {"propertyValue": {}}, {"propertyValue": {"value": None}},
                                                  {"propertyValue": None, "isAvailable": True}],
                                        ids=["empty", "empty-value", "null", "no-value"])


@EMPTY_REPLIES
def test_reply_without_value_or_error_gives_no_token(model, reply, monkeypatch):
    empty_reply(model, monkeypatch, reply)
    p = preview(model, (1, 2))
    assert p["plan_token"] is None and p["unreadable_total"] == 1
    assert p["unreadable_fields"][0]["guid"] == g(2) and p["unreadable_fields"][0]["reason"] == "read_failed"
    with pytest.raises(ArchicadDataError, match=USED):
        apply(model, p["plan_token"], (1, 2))
    assert not model.writes


@EMPTY_REPLIES
@pytest.mark.parametrize("old", ["Old board", None], ids=["had-a-value", "was-undefined"])
def test_reply_without_value_or_error_is_refused_at_apply(model, reply, old, monkeypatch):
    model.elements[g(2)]["props"][NAME] = old
    token = preview(model, (1, 2))["plan_token"]
    empty_reply(model, monkeypatch, reply)
    assert f"element {g(2)}, GreenMaterial_Mat1_Name: read failed (" in refused(model, token, (1, 2))


def definition(m, guid):
    return next(d for d in m.properties if d["propertyId"]["guid"] == guid)


@pytest.mark.parametrize("kind, old, new", [("Real", "0.301", "0.304"), ("Integer", "1201", "1204")])
def test_text_written_to_a_number_property_is_compared_exactly(model, kind, old, new, monkeypatch):
    definition(model, NAME)["propertyValueType"] = kind
    read = model._t_GetPropertyValuesOfElements

    def rounded(p):
        out = read(p)
        for row in out["propertyValuesForElements"]:
            row["propertyValues"][0]["propertyValue"]["value"] = "0.30" if kind == "Real" else "1200"
        return out

    args = {"slots": {"Mat1": {"Name": "5"}}, "as_of": "2099-12-21"}
    model.elements[g(1)]["props"][NAME] = old
    monkeypatch.setattr(model, "_t_GetPropertyValuesOfElements", rounded)
    token = preview(model, **args)["plan_token"]
    model.elements[g(1)]["props"][NAME] = new
    text = refused(model, token, **args)
    assert f"(exactly {old}) at preview" in text and f"(exactly {new})" in text


@pytest.mark.parametrize("kind", [None, "", "Undefined", "Something new"])
def test_unknown_property_type_counts_as_unreadable(model, kind):
    token = preview(model)["plan_token"]
    definition(model, NAME)["propertyValueType"] = kind
    p = preview(model)
    assert p["plan_token"] is None
    assert [(u["property"], u["reason"]) for u in p["unreadable_fields"]] == [("GreenMaterial_Mat1_Name", "read_failed")]
    assert f"element {g(1)}, GreenMaterial_Mat1_Name: read failed (" in refused(model, token)


@pytest.mark.parametrize("old", ["Old board", None, "", UNDEFINED_TEXT])
def test_unchanged_values_are_written_once(model, old):
    model.elements[g(1)]["props"][NAME] = old
    token = preview(model)["plan_token"]
    model.elements[g(1)]["props"][RATIO] = "0.9"  # a field this preview does not write
    assert apply(model, token)["success"] and len(model.writes) == 2
    with pytest.raises(ArchicadDataError, match=USED):
        apply(model, token)
    assert len(model.writes) == 2


def test_expired_licence_still_needs_approval(model):
    model.add_property(g(23), "Green Material", "GreenMaterial_Mat1_ValidUntil")
    model.elements[g(1)]["props"][g(23)] = None
    args = {"slots": {"Mat1": {"ValidUntil": "2024-01-01"}}, "as_of": "2099-12-21"}
    token = preview(model, **args)["plan_token"]
    with pytest.raises(ArchicadDataError, match="Expired licences"):
        apply(model, token, **args)
    assert not model.writes
    assert apply(model, token, allow_expired=True, **args)["success"]
    token = preview(model, **args)["plan_token"]
    model.writes.clear()
    model.elements[g(1)]["props"][g(23)] = "2030-01-01"
    with pytest.raises(ArchicadDataError, match="was \"2024-01-01\" at preview"):
        apply(model, token, allow_expired=True, **args)
    assert not model.writes
