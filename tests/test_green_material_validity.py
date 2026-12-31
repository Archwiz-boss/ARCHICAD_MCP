"""An expired licence is not written without approval, also when the write itself does not carry the date."""

import datetime as dt

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import greenmaterial as gm
from fake_archicad import FakeArchicad, g

CERT, NAME, UNTIL, FLAG, CERT2, UNTIL2 = (g(20 + n) for n in range(6))
TODAY = dt.date.today()
PAST, FUTURE = "2020-01-01", (TODAY + dt.timedelta(days=366)).isoformat()


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F")
    m.add_property(FLAG, "Green Material", "GreenMaterial_Certified", value_type="Boolean")
    for guid, name in ((CERT, "Mat1_CertNo"), (NAME, "Mat1_Name"), (UNTIL, "Mat1_ValidUntil"),
                       (CERT2, "Mat2_CertNo"), (UNTIL2, "Mat2_ValidUntil")):
        m.add_property(guid, "Green Material", f"GreenMaterial_{name}")
    for n in (1, 2):
        m.add_element(g(n), "Wall", 0, {}, {FLAG: "False", CERT: "GBM-OLD", NAME: "Board", UNTIL: PAST, CERT2: None,
                                            UNTIL2: None})
    return m


def preview(m, slots=None, elements=(1,), **args):
    return gm.preview_green_material_write_impl(m, 1, [g(n) for n in elements], slots=slots, **args)


def apply(m, out, **args):
    return gm.apply_green_material_write_impl(m, 1, out["plan_token"], **args)


NEW = {"Mat1": {"CertNo": "GBM-NEW", "Name": "New board"}}


def test_the_existing_date_is_judged_when_the_write_has_none(model):
    out = preview(model, {"Mat1": {"CertNo": "GBM-OLD", "Name": "Board"}})
    assert out["expired_licences"] == [{"slot": "Mat1", "cert_no": "GBM-OLD", "valid_until": PAST, "source": "element",
                                        "elements": 1, "guids": [g(1)]}]
    with pytest.raises(ArchicadDataError, match="Expired"):
        apply(model, out)
    assert not model.writes
    done = apply(model, out, allow_expired=True)
    assert done["success"] and done["written_with_expired_licence"] == out["expired_licences"]


@pytest.mark.parametrize("data", [{"Name": "Only the name"}, {"CertNo": "GBM-OLD", "ValidUntil": None},
                                  {"CertNo": "GBM-OLD", "ValidUntil": " "}])
def test_any_licence_data_without_a_date_is_judged(model, data):
    out = preview(model, {"Mat1": data})
    assert [e["valid_until"] for e in out["expired_licences"]] == [PAST]


def test_the_certificate_on_the_element_is_named_when_the_write_has_none(model):
    assert preview(model, {"Mat1": {"Name": "Only the name"}})["expired_licences"][0]["cert_no"] == "GBM-OLD"


def test_a_lower_case_slot_is_judged_too(model):
    assert preview(model, {"mat1": {"CertNo": "GBM-OLD"}})["expired_licences"][0]["slot"] == "Mat1"


def test_one_slot_in_two_spellings_is_judged_as_it_is_written(model):
    """The later spelling wins field by field, so a date in the first one does not vouch for the second."""
    out = preview(model, {"Mat1": {"CertNo": "A", "ValidUntil": FUTURE}, "mat1": {"CertNo": "B", "ValidUntil": PAST}})
    assert [(e["cert_no"], e["valid_until"]) for e in out["expired_licences"]] == [("B", PAST)]


def test_a_date_in_the_write_replaces_the_existing_one(model):
    out = preview(model, {"Mat1": {"CertNo": "GBM-NEW", "ValidUntil": FUTURE}})
    assert out["expired_licences"] == [] and out["unknown_validity"] == []
    assert apply(model, out)["success"]


def test_a_valid_existing_date_passes(model):
    """The date belongs to the certificate that is written: the same number, or none given."""
    model.elements[g(1)]["props"][UNTIL] = FUTURE
    for data in ({"CertNo": "GBM-OLD", "Name": "New board"}, {"CertNo": " GBM-OLD "}, {"Name": "New board"}):
        out = preview(model, {"Mat1": data})
        assert out["expired_licences"] == out["unknown_validity"] == out["unparsed_validity"] == []
        assert "validity" not in out["note"]
    assert apply(model, out)["success"]


def test_elements_are_grouped_by_their_own_date(model):
    model.add_element(g(3), "Wall", 0, {}, {CERT: "GBM-NEW", NAME: "", UNTIL: FUTURE})
    model.add_element(g(4), "Wall", 0, {}, {CERT: "GBM-NEW", NAME: "", UNTIL: "someday"})
    model.add_element(g(5), "Wall", 0, {}, {CERT: "X", NAME: "", UNTIL: ""})
    model.add_element(g(6), "Wall", 0, {}, {CERT: "X", NAME: "", UNTIL: PAST}, editable=False)  # not written
    out = preview(model, NEW, (1, 2, 3, 4, 5, 6))
    assert out["expired_licences"] == []
    assert [(e["valid_until"], e["guids"]) for e in out["unparsed_validity"]] == [("someday", [g(4)])]
    assert [(e["reason"], e["guids"]) for e in out["unknown_validity"]] == [
        ("erased", [g(1), g(2)]), ("empty", [g(5)])]


@pytest.mark.parametrize("value", [None, "", " "])
def test_no_date_on_either_side_is_reported_as_unknown(model, value):
    model.elements[g(1)]["props"][UNTIL] = value
    out = preview(model, NEW)
    assert out["unknown_validity"] == [{"slot": "Mat1", "cert_no": "GBM-NEW", "reason": "empty", "elements": 1,
                                        "guids": [g(1)]}]
    assert out["expired_licences"] == [] and "unknown" in out["note"]
    assert apply(model, out)["success"]  # reported, not refused: a missing date is no expired licence


@pytest.mark.parametrize("blank", ["", " "])
@pytest.mark.parametrize("data, number", [({}, "GBM-OLD"), ({"CertNo": "GBM-NEW"}, "GBM-NEW"),
                                          ({"CertNo": "GBM-OLD"}, "GBM-OLD")])
@pytest.mark.parametrize("held", [FUTURE, "someday"])
def test_a_date_that_the_write_empties_is_unknown(model, blank, data, number, held):
    """The date is gone after the write, whatever the element held."""
    model.elements[g(1)]["props"][UNTIL] = held
    out = preview(model, {"Mat1": data | {"ValidUntil": blank}})
    assert out["unknown_validity"] == [{"slot": "Mat1", "cert_no": number, "reason": "erased", "element_valid_until": held,
                                        "elements": 1, "guids": [g(1)]}]
    assert out["expired_licences"] == out["unparsed_validity"] == [] and "unknown_validity" in out["note"]
    assert apply(model, out)["success"]


def test_emptying_an_expired_date_is_still_refused(model):
    out = preview(model, {"Mat1": {"ValidUntil": ""}})
    assert [e["valid_until"] for e in out["expired_licences"]] == [PAST] and out["unknown_validity"] == []
    with pytest.raises(ArchicadDataError, match="Expired"):
        apply(model, out)
    assert not model.writes


def test_replacement_with_explicitly_empty_date_ignores_the_previous_certificates_expiry(model):
    out = preview(model, {"Mat1": {"CertNo": "GBM-NEW", "ValidUntil": ""}})
    assert not out["expired_licences"]
    assert [row["reason"] for row in out["unknown_validity"]] == ["erased"]
    assert apply(model, out)["success"]


@pytest.mark.parametrize("held, old", [(FUTURE, "GBM-OLD"), ("someday", "GBM-OLD"), (FUTURE, ""), (FUTURE, None)])
def test_the_date_of_another_certificate_does_not_vouch_for_the_new_one(model, held, old):
    model.elements[g(1)]["props"] |= {UNTIL: held, CERT: old}
    out = preview(model, NEW)
    expected = ({"reason": "erased"} if old else {"reason": "other_certificate", "element_cert_no": old})
    assert out["unknown_validity"] == [{"slot": "Mat1", "cert_no": "GBM-NEW", **expected,
                                        "element_valid_until": held,
                                        "elements": 1, "guids": [g(1)]}]
    assert out["expired_licences"] == out["unparsed_validity"] == [] and "unknown_validity" in out["note"]
    assert apply(model, out)["success"]


def test_elements_are_grouped_by_the_certificate_they_hold(model):
    for n, number in ((1, "GBM-OLD"), (2, "GBM-NEW"), (3, "GBM-OLD"), (4, "GBM-OTHER")):
        model.add_element(g(n), "Wall", 0, {}, {CERT: number, NAME: "", UNTIL: FUTURE})
    out = preview(model, NEW, (1, 2, 3, 4))
    assert [(e["reason"], e["guids"]) for e in out["unknown_validity"]] == [("erased", [g(1), g(3), g(4)])]


def test_a_certificate_changed_after_the_preview_is_refused(model):
    model.elements[g(1)]["props"][UNTIL] = FUTURE
    out = preview(model, NEW)
    model.elements[g(1)]["props"][CERT] = "GBM-NEW"  # the date would now belong to the certificate that is written
    with pytest.raises(ArchicadDataError, match="Mat1_CertNo: was \"GBM-OLD\" at preview"):
        apply(model, out)
    assert not model.writes


def test_the_certificate_the_date_belongs_to_is_part_of_the_judging_data(model):
    """Bound by the judgement itself, not only because the number is also a field to write."""
    read = gm.build_gm_plan(model, 1, [g(1)], slots=NEW)["validity_read"]
    assert read[g(1), "GreenMaterial_Mat1_CertNo"]["value"] == "GBM-OLD"


def test_a_certificate_that_cannot_be_read_gives_no_token_or_is_refused(model):
    model.elements[g(1)]["props"][UNTIL] = FUTURE
    out = preview(model, NEW)
    model.read_errors.add((g(1), CERT))
    with pytest.raises(ArchicadDataError, match="could not be read"):
        apply(model, out)
    assert not model.writes
    out = preview(model, NEW)
    assert out["plan_token"] is None and out["unreadable_total"] == 1 and out["unknown_validity"] == []
    assert [(u["property"], u["reason"]) for u in out["unreadable_fields"]] == [
        ("GreenMaterial_Mat1_CertNo", "read_failed")]


@pytest.mark.parametrize("data, held", [({"CertNo": "GBM-NEW", "ValidUntil": "next year"}, FUTURE),
                                        ({"Name": "Only the name"}, "next year")])
def test_a_date_that_cannot_be_understood_is_in_the_note(model, data, held):
    model.elements[g(1)]["props"][UNTIL] = held
    out = preview(model, {"Mat1": data})
    assert [e["valid_until"] for e in out["unparsed_validity"]] == ["next year"]
    assert "unparsed_validity" in out["note"] and "unknown_validity" not in out["note"]
    with pytest.raises(ArchicadDataError, match="Unparsed validity"):
        apply(model, out, allow_expired=True)
    assert not model.writes
    assert apply(model, out, approved_unparsed_validity=[out["unparsed_validity"][0]["approval_id"]])["success"]


def test_each_distinct_unparsed_group_requires_approval(model):
    model.elements[g(1)]["props"][UNTIL] = "next year"
    model.elements[g(2)]["props"][UNTIL] = "someday"
    out = preview(model, {"Mat1": {"Name": "Board"}}, (1, 2))
    approvals = [row["approval_id"] for row in out["unparsed_validity"]]
    assert len(set(approvals)) == 2
    for wrong in (approvals[:1], approvals + ["unknown"], approvals[:1] * 2):
        with pytest.raises(ArchicadDataError, match="Unparsed validity"):
            apply(model, out, approved_unparsed_validity=wrong)
    assert not model.writes
    assert apply(model, out, approved_unparsed_validity=approvals)["success"]


@pytest.mark.parametrize("source", ["input", "element"])
def test_unparsed_group_binds_hidden_elements_and_the_judging_date(model, source):
    ids = list(range(10, 310))
    for n in ids:
        model.add_element(g(n), "Wall", 0, {}, {CERT: "GBM-OLD", NAME: "Board", UNTIL: "next year"})
    data = {"ValidUntil": "next year"} if source == "input" else {"Name": "New name"}
    slots = {"Mat1": data}
    original = preview(model, slots, ids, as_of=FUTURE)
    row, = original["unparsed_validity"]
    assert row == {"slot": "Mat1", "cert_no": "GBM-OLD", "valid_until": "next year", "source": source,
                   "approval_id": row["approval_id"], "elements": 300, "guids": list(map(g, ids[:50])),
                   "guids_omitted": 250}
    for elements, date in ((ids[:-1], FUTURE), (ids, "2998-01-01")):
        updated = preview(model, slots, elements, as_of=date)
        assert updated["unparsed_validity"][0]["guids"] == row["guids"]
        with pytest.raises(ArchicadDataError, match="Unparsed validity"):
            apply(model, updated, approved_unparsed_validity=[row["approval_id"]])
    assert not model.writes
    assert apply(model, original, approved_unparsed_validity=[row["approval_id"]])["success"]


def test_unparsed_input_date_groups_by_certificate_already_on_the_elements(model):
    model.elements[g(2)]["props"][CERT] = "GBM-OTHER"
    out = preview(model, {"Mat1": {"ValidUntil": "next year"}}, (1, 2))
    assert [(row["cert_no"], row["guids"]) for row in out["unparsed_validity"]] == [
        ("GBM-OLD", [g(1)]), ("GBM-OTHER", [g(2)])]


def test_apply_reports_approved_unparsed_groups_confirmed_by_readback(model, monkeypatch):
    out = preview(model, {"Mat1": {"ValidUntil": "next year"}}, (1, 2))
    assert "unparsed_targets" not in out
    write = model._t_SetPropertyValuesOfElements

    def leave_second_date_unchanged(params):
        result = write(params)
        model.elements[g(2)]["props"][UNTIL] = PAST
        return result

    monkeypatch.setattr(model, "_t_SetPropertyValuesOfElements", leave_second_date_unchanged)
    result = apply(model, out, approved_unparsed_validity=[out["unparsed_validity"][0]["approval_id"]])
    assert result["written_with_unparsed_validity"] == [
        {"slot": "Mat1", "cert_no": "GBM-OLD", "valid_until": "next year", "elements": 1}]
    assert not result["success"]


@pytest.mark.parametrize("failure", ["write", "read_back"])
def test_apply_counts_successful_slot_when_another_slot_fails(model, monkeypatch, failure):
    out = preview(model, {"Mat1": {"ValidUntil": "next year"}, "Mat2": {"ValidUntil": "later"}})
    write = model._t_SetPropertyValuesOfElements

    def fail_second_slot(params):
        result = write(params)
        model.elements[g(1)]["props"][UNTIL2] = None
        if failure == "write":
            result["executionResults"][1] = {"success": False, "error": {"code": -1, "message": "write failed"}}
        return result

    monkeypatch.setattr(model, "_t_SetPropertyValuesOfElements", fail_second_slot)
    result = apply(model, out, approved_unparsed_validity=[row["approval_id"] for row in out["unparsed_validity"]])

    assert not result["success"]
    assert result["written_with_unparsed_validity"] == [
        {"slot": "Mat1", "cert_no": "GBM-OLD", "valid_until": "next year", "elements": 1}]


def test_unparsed_approval_does_not_approve_expired_dates(model):
    model.elements[g(2)]["props"][UNTIL] = "next year"
    out = preview(model, {"Mat1": {"Name": "Board"}}, (1, 2))
    approvals = [row["approval_id"] for row in out["unparsed_validity"]]
    with pytest.raises(ArchicadDataError, match="Expired"):
        apply(model, out, approved_unparsed_validity=approvals)
    assert not model.writes
    assert apply(model, out, approved_unparsed_validity=approvals, allow_expired=True)["success"]


def test_unparsed_approval_does_not_carry_over_to_a_different_date(model):
    first = preview(model, {"Mat1": {"ValidUntil": "next year"}})
    second = preview(model, {"Mat1": {"ValidUntil": "someday"}})
    with pytest.raises(ArchicadDataError, match="Unparsed validity"):
        apply(model, second, approved_unparsed_validity=[first["unparsed_validity"][0]["approval_id"]])
    assert not model.writes


def test_a_date_property_that_does_not_exist_is_unknown(model):
    del model.elements[g(1)]["props"][UNTIL]
    out = preview(model, NEW)
    assert out["unknown_validity"][0]["reason"] == "not_available" and out["plan_token"]
    model.properties = [p for p in model.properties if p["propertyId"]["guid"] != UNTIL]
    out = preview(model, NEW)
    assert out["unknown_validity"][0]["reason"] == "not_available" and out["plan_token"]
    assert apply(model, out)["success"]


def test_a_date_that_cannot_be_read_gives_no_token(model):
    model.read_errors.add((g(1), UNTIL))
    out = preview(model, NEW)
    assert out["plan_token"] is None
    assert [(u["property"], u["reason"]) for u in out["unreadable_fields"]] == [
        ("GreenMaterial_Mat1_ValidUntil", "read_failed")]


@pytest.mark.parametrize("later", ["2020-02-02", None])
def test_a_date_changed_after_the_preview_is_refused(model, later):
    model.elements[g(1)]["props"][UNTIL] = FUTURE
    out = preview(model, NEW)
    model.elements[g(1)]["props"][UNTIL] = later
    with pytest.raises(ArchicadDataError, match=f'GreenMaterial_Mat1_ValidUntil: was "{FUTURE}" at preview'):
        apply(model, out, allow_expired=True)
    assert not model.writes


def test_a_date_that_becomes_unreadable_after_the_preview_is_refused(model):
    model.elements[g(1)]["props"][UNTIL] = FUTURE
    out = preview(model, NEW)
    model.read_errors.add((g(1), UNTIL))
    with pytest.raises(ArchicadDataError, match="could not be read"):
        apply(model, out)
    assert not model.writes


def test_a_past_as_of_does_not_let_an_expired_licence_through(model):
    slots = {"Mat1": {"CertNo": "GBM-NEW", "ValidUntil": PAST}}
    with pytest.raises(ArchicadDataError, match="as_of"):
        preview(model, slots, as_of="2019-01-01")
    with pytest.raises(ArchicadDataError, match="as_of"):
        preview(model, slots, as_of=(TODAY - dt.timedelta(days=1)).isoformat())
    assert not model.writes


def test_as_of_may_be_later_than_today(model):
    end = (TODAY + dt.timedelta(days=180)).isoformat()
    slots = {"Mat1": {"CertNo": "GBM-NEW", "ValidUntil": end}}
    assert preview(model, slots)["expired_licences"] == []
    assert preview(model, slots, as_of=FUTURE)["expired_licences"][0]["valid_until"] == end


def test_distant_expiry_requires_confirmation_and_is_unparsed_in_query(model):
    as_of = f"{TODAY.year}-12-31"
    boundary = dt.date(TODAY.year + 20, 12, 31)
    assert gm.parse_valid_until(boundary.isoformat(), dt.date.fromisoformat(as_of)) == boundary
    date = (boundary + dt.timedelta(days=1)).isoformat()
    for name in [n for n in gm.schema_names() if n not in {p["propertyName"] for p in model.properties}]:
        model.add_property(g(5000 + len(model.properties)), "Green Material", name)
    for date in (date, "202/01/01"):
        model.elements[g(1)]["props"][UNTIL] = date
        out = preview(model, {"Mat1": {"Name": "Board"}}, as_of=as_of)
        assert [row["valid_until"] for row in out["unparsed_validity"]] == [date]
        assert gm.get_green_material_info_impl(model, 1, [g(1)], as_of=as_of)["unparsed_validity"] == ["GBM-OLD"]
        with pytest.raises(ArchicadDataError, match="Unparsed validity"):
            apply(model, out)
    assert not model.writes


def test_the_read_only_query_still_takes_a_past_as_of(model):
    for name in [n for n in gm.schema_names() if n not in {p["propertyName"] for p in model.properties}]:
        model.add_property(g(5000 + len(model.properties)), "Green Material", name)
    assert gm.get_green_material_info_impl(model, 1, [g(1)], as_of="2019-01-01")["expired"] == []
    assert gm.get_green_material_info_impl(model, 1, [g(1)])["expired"] == ["GBM-OLD"]


def test_read_only_query_uses_as_of_for_the_twenty_year_boundary(model):
    for name in [n for n in gm.schema_names() if n not in {p["propertyName"] for p in model.properties}]:
        model.add_property(g(5000 + len(model.properties)), "Green Material", name)
    model.elements[g(1)]["props"][UNTIL] = "2030-01-01"
    at_limit = gm.get_green_material_info_impl(model, 1, [g(1)], as_of="2010-01-01")
    beyond_limit = gm.get_green_material_info_impl(model, 1, [g(1)], as_of="2009-12-31")
    assert at_limit["certificates"][0]["licence"] == "valid"
    assert beyond_limit["unparsed_validity"] == ["GBM-OLD"]


@pytest.mark.parametrize("date", [
    "113年1月1日", "民國113年1月1日", "至 113/01/01", "20240101",
    "112／01／01～１１３／０１／０１", "2023－01－01〜2024－01－01",
    "2023/01/01-2024/01/01", "112．01．01－113．01．01",
])
def test_supported_dates_are_used_by_the_parser_and_query(model, date):
    assert gm.parse_valid_until(date) == dt.date(2024, 1, 1)
    for name in [n for n in gm.schema_names() if n not in {p["propertyName"] for p in model.properties}]:
        model.add_property(g(5000 + len(model.properties)), "Green Material", name)
    model.elements[g(1)]["props"][UNTIL] = date
    assert gm.get_green_material_info_impl(model, 1, [g(1)], as_of="2024-01-02")["expired"] == ["GBM-OLD"]
    assert preview(model, {"Mat1": {"ValidUntil": date}}, as_of=FUTURE)["expired_licences"]


@pytest.mark.parametrize("date", [
    "24/01/01", "2023/02/29", "2024/1.1", "garbage~2024/01/01",
    "113/13/01~2024/01/01", "2025/01/01~2024/01/01", "2024/01/01~2024/01/02~2024/01/03",
])
def test_invalid_or_ambiguous_dates_are_unparsed(date):
    assert gm.parse_valid_until(date) is None


def test_fields_outside_a_slot_do_not_ask_for_a_date(model):
    out = preview(model, certified=True)
    assert out["expired_licences"] == out["unknown_validity"] == []


def test_emptying_a_slot_is_not_writing_a_licence(model):
    out = preview(model, {"Mat1": {"CertNo": "", "Name": "", "ValidUntil": ""}})
    assert out["expired_licences"] == [] and apply(model, out)["success"]


def test_the_result_is_the_same_plan_data_the_caller_may_see(model):
    out = preview(model, NEW)
    assert not {"items", "definitions", "validity_read", "cleared", "replacements"} & set(out)


@pytest.mark.parametrize("number", ["gbm-old", "ＧＢＭ－ＯＬＤ", "GBM -OLD"])
def test_similar_certificate_number_warns_about_the_earlier_expiry(model, number):
    out = preview(model, {"Mat1": {"CertNo": number, "ValidUntil": FUTURE}}, (1, 2))
    assert out["similar_certificate_numbers"] == [
        {"slot": "Mat1", "old_cert_no": "GBM-OLD", "new_cert_no": number,
         "elements": 2, "expired_old_validity_elements": 2}]
    assert not out["expired_licences"] and out["cleared_total"] == 2
    assert "same certificate" in out["note"] and not model.writes


@pytest.fixture
def replacement(model):
    for key, field, kind in ((g(30), "TVOC", "Real"), (g(31), "Formaldehyde", "Real"),
                             (g(32), "CNSSpec", "String"), (g(33), "Applicant", "String")):
        model.add_property(key, "Green Material", f"GreenMaterial_Mat1_{field}", value_type=kind)
    model.elements[g(1)]["props"].update(
        {g(30): "0.055", g(31): "0", g(32): "old CNS", g(33): None, CERT2: "KEEP", UNTIL2: PAST})
    model.elements[g(2)]["props"].update({CERT: " GBM-NEW ", UNTIL: FUTURE, g(30): "0.5", g(31): None})
    return model


def test_replacement_clears_only_the_changed_elements_omitted_fields(replacement):
    out = preview(replacement, {"Mat1": {"CertNo": "GBM-NEW", "Formaldehyde": 0.02}}, (1, 2))
    assert {row["property"].split("_")[-1]: row["old_value"] for row in out["cleared_fields"]} == {
        "Name": '"Board"', "ValidUntil": f'"{PAST}"', "TVOC": '"0.055"', "CNSSpec": '"old CNS"'}
    assert out["cleared_total"] == 4 and out["cleared_omitted"] == 0
    assert all(row["guid"] == g(1) for row in out["cleared_fields"])
    assert [row["reason"] for row in out["unknown_validity"]] == ["erased"]
    assert out["expired_licences"] == []
    assert not replacement.writes and apply(replacement, out)["success"]
    props = replacement.elements[g(1)]["props"]
    assert all(props[k] is None for k in (NAME, UNTIL, g(30), g(32), g(33)))
    assert (props[g(31)], props[CERT2], props[UNTIL2], props[FLAG]) == ("0.02", "KEEP", PAST, "False")
    assert replacement.elements[g(2)]["props"][g(30)] == "0.5"
    clear = next(row for row in replacement.writes if row["propertyId"]["guid"] == g(30))
    assert clear["valueStatus"] == "UserUndefined" and "propertyValue" not in clear


def test_preview_shows_sixty_clearances_and_summarizes_all_affected_elements(model):
    ids = list(range(10, 75))
    for n in ids:
        model.add_element(g(n), "Wall", 0, {}, {
            CERT: "GBM-OTHER" if n == 74 else "GBM-OLD", NAME: "Board", UNTIL: PAST,
            CERT2: " GBM-OLD " if n == 10 else "GBM-NEW", UNTIL2: None,
        })
    out = preview(model, {"Mat1": {"CertNo": "GBM-NEW"}, "Mat2": {"CertNo": "GBM-NEW"}}, ids)
    assert len(out["cleared_fields"]) == 60
    assert out["cleared_fields"][0] == {
        "guid": g(10), "property": "GreenMaterial_Mat1_Name", "old_value": '"Board"'}
    assert (out["cleared_total"], out["cleared_omitted"]) == (130, 70)
    assert out["cleared_by_field"] == [
        {"slot": "Mat1", "field": "Name", "elements": 65},
        {"slot": "Mat1", "field": "ValidUntil", "elements": 65},
    ]
    assert out["replacements_by_old_cert_no"] == [
        {"old_cert_no": "GBM-OLD", "elements": 64},
        {"old_cert_no": "GBM-OTHER", "elements": 1},
    ]
    assert "before asking them to confirm" in out["note"]
    assert out["plan_token"] and not model.writes


def test_replacement_refuses_an_unreadable_or_changed_clear(replacement):
    out = preview(replacement, NEW)
    replacement.elements[g(1)]["props"][g(30)] = "0.056"
    with pytest.raises(ArchicadDataError, match="Mat1_TVOC.*changed|changed.*Mat1_TVOC"):
        apply(replacement, out)
    replacement.read_errors.add((g(1), g(30)))
    out = preview(replacement, NEW)
    assert out["plan_token"] is None
    assert out["unreadable_fields"][0]["property"] == "GreenMaterial_Mat1_TVOC"
    assert not replacement.writes


def test_replacement_checks_cleared_numbers_after_the_write(replacement):
    out = preview(replacement, NEW)
    replacement.silently_drop_writes = True
    report = apply(replacement, out)
    assert not report["success"]
    assert {"guid": g(1), "property_guid": g(30), "expected": None, "read_back": "0.055"} in report["read_back_mismatch"]


def test_an_unparsed_held_date_without_a_held_certificate_still_requires_approval(model):
    model.elements[g(1)]["props"].update({CERT: "", UNTIL: "next year"})
    out = preview(model, NEW)
    assert not out["cleared_fields"] and not out["unknown_validity"]
    with pytest.raises(ArchicadDataError, match="Unparsed validity"):
        apply(model, out)
    assert not model.writes


def test_a_failed_dry_run_for_the_new_certificate_prevents_clear_only_apply(replacement, monkeypatch):
    write = replacement._t_SetPropertyValuesOfElements

    def reject_number(params):
        result = write(params)
        for row, item in zip(result["executionResults"], params["elementPropertyValues"]):
            if item["propertyId"]["guid"] == CERT:
                row.update(success=False, error={"message": "certificate write refused"})
        return result

    monkeypatch.setattr(replacement, "_t_SetPropertyValuesOfElements", reject_number)
    out = preview(replacement, NEW)
    assert out["cleared_fields"] and out["plan_token"] is None and not replacement.writes


def test_replacement_rolls_back_when_apply_refuses_one_clear(replacement, monkeypatch):
    out = preview(replacement, NEW)
    write = replacement._t_SetPropertyValuesOfElements
    before = replacement.elements[g(1)]["props"].copy()

    def reject_clear(params):
        result = write(params)
        for row, item in zip(result["executionResults"], params["elementPropertyValues"]):
            if item.get("valueStatus") == "UserUndefined":
                row.update(success=False, error={"message": "clear refused"})
        return result

    monkeypatch.setattr(replacement, "_t_SetPropertyValuesOfElements", reject_clear)
    with pytest.raises(ArchicadDataError, match="did not keep.*clear refused"):
        apply(replacement, out)
    assert replacement.elements[g(1)]["props"] == before


@pytest.mark.parametrize("during_preview", [True, False])
def test_replacement_without_clears_refuses_any_failed_row(model, monkeypatch, during_preview):
    write = model._t_SetPropertyValuesOfElements
    before = model.elements[g(1)]["props"].copy()

    def reject_certificate(params):
        result = write(params)
        if bool(params.get("dryRun")) == during_preview:
            for row, item in zip(result["executionResults"], params["elementPropertyValues"]):
                if item["propertyId"]["guid"] == CERT:
                    row.update(success=False, error={"message": "certificate refused"})
        return result

    monkeypatch.setattr(model, "_t_SetPropertyValuesOfElements", reject_certificate)
    out = preview(model, {"Mat1": {"CertNo": "GBM-NEW", "Name": "New board", "ValidUntil": FUTURE}})
    assert out["cleared_total"] == 0
    if during_preview:
        assert out["plan_token"] is None
    else:
        with pytest.raises(ArchicadDataError, match="did not keep.*certificate refused"):
            apply(model, out)
    assert model.elements[g(1)]["props"] == before
