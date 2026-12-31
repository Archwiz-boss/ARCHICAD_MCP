"""The architect's decisions on clear heights, walls above zone tops and the tall wall index."""

import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import checks, takeoff
from fake_archicad import FakeArchicad, g


def rect(x, y, w, h):
    return [{"x": x, "y": y}, {"x": x + w, "y": y}, {"x": x + w, "y": y + h}, {"x": x, "y": y + h}]


def part(wall, length):
    return {"elementId": {"guid": wall}, "begDistance": 0.0, "endDistance": length}


def wall(height=3.0, offset=0.0):
    return {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 4, "y": 0},
            "height": height, "bottomOffset": offset, "begThickness": 0.1}


def zone(number, height=3.0, x=0, **extra):
    return {"name": f"Z{number}", "numberStr": number, "polygonOutline": rect(x, 0, 4, 3), "height": height,
            "bottomOffset": 0.0, "floorThickness": 0.0} | extra


@pytest.fixture
def model():
    """Zone 101 (4 x 3, height 3) bounded by one wall with a door 1 x 2.1 and a window 1 x 1.2 at sill 1."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_element(g(1), "Wall", 0, wall(), eid="W1")
    for n, etype, h, sill, eid in [(20, "Door", 2.1, 0.0, "D1"), (21, "Window", 1.2, 1.0, "N1")]:
        m.add_element(g(n), etype, 0, {"width": 1.0, "height": h, "sillHeight": sill, "libPart": {"name": eid},
                                       "ownerElementId": {"guid": g(1)}}, eid=eid)
        m.relations[g(n)] = {"openingRelations": {"toRoom": {"guid": g(30)}}}
    m.add_element(g(30), "Zone", 0, zone("101"))
    m.add_element(g(31), "Zone", 0, zone("102", x=10))
    m.relations[g(30)] = {"zoneRelations": {"wallParts": [part(g(1), 4)]}}
    return m


def take(m, **kw):
    out = takeoff.get_zone_takeoff_impl(m, 1, "1F", **kw)
    return out, {z["number"]: z for z in out["zones"]}


def test_clear_height_is_used_for_wall_finish_only(model):
    out, rows = take(model, clear_heights_m={"101": 2.5})
    z = rows["101"]
    assert z["finish_height_m"] == 2.5 and "user" in z["finish_height_source"]
    assert z["wall_finish_m2"] == pytest.approx(14 * 2.5 - 2.1 - 1.2)
    assert z["volume_m3"] == pytest.approx(36) and z["height_m"] == 3.0
    assert [r["number"] for r in out["zones_without_clear_height"]["zones"]] == ["102"]
    assert rows["102"]["finish_height_m"] == 3.0 and "Zone settings" in rows["102"]["finish_height_source"]


def test_clear_height_by_guid_and_openings_above_it(model):
    _, rows = take(model, clear_heights_m={g(30).lower(): 2.0})
    z = rows["101"]
    # door: 2.0 of 2.1; window from 1.0 to 2.2: 1.0 of 1.2
    assert z["wall_finish_m2"] == pytest.approx(14 * 2.0 - 2.0 - 1.0)
    assert z["baseboard_m"] == pytest.approx(13)
    assert sum("below the clear height" in w for w in z["warnings"]) == 2
    assert {o["id"]: o["deducted_area_m2"] for o in z["openings_on_boundary"]} == pytest.approx({"D1": 2.0, "N1": 1.0})


def test_floor_finish_and_round_opening(model):
    model.elements[g(30)]["details"]["floorThickness"] = 0.1
    model.elements[g(21)]["details"] |= {"libPart": {"name": "圓窗"}, "width": 1.0, "height": 1.0, "sillHeight": 1.6}
    _, rows = take(model, clear_heights_m={"101": 2.0})  # ceiling at 2.1: half of the round window is below it
    areas = {o["id"]: o["deducted_area_m2"] for o in rows["101"]["openings_on_boundary"]}
    assert areas["D1"] == pytest.approx(2.0) and areas["N1"] == pytest.approx(math.pi / 8)


@pytest.mark.parametrize("missing", ["sill", "wall"])
def test_unplaceable_opening_leaves_wall_finish_empty(model, missing):
    if missing == "sill":
        del model.elements[g(21)]["details"]["sillHeight"]
    else:
        del model.elements[g(1)]["details"]["bottomOffset"]
    out, rows = take(model, clear_heights_m={"101": 2.5})
    assert rows["101"]["wall_finish_m2"] is None and out["zones_missing_from_totals"] == 1
    assert any("cannot be worked out" in w for w in rows["101"]["warnings"])
    assert take(model)[1]["101"]["wall_finish_m2"] == pytest.approx(14 * 3 - 2.1 - 1.2)


@pytest.mark.parametrize("given", [{"999": 2.5}, {g(77): 2.5}, {"101": 0}, {"101": -1}, {"101": float("nan")},
                                   {"101": float("inf")}, {"101": True}, {"101": 2.5, g(30): 2.6}])
def test_bad_clear_heights_are_refused(model, given):
    with pytest.raises(ArchicadDataError):
        take(model, clear_heights_m=given)


def test_duplicate_number_and_other_story_zone_are_refused(model):
    model.add_element(g(32), "Zone", 0, zone("101", x=20))
    with pytest.raises(ArchicadDataError) as err:
        take(model, clear_heights_m={"101": 2.5})
    assert g(30) in str(err.value) and g(32) in str(err.value)
    model.add_story(1, "2F", 3.0)
    model.add_element(g(33), "Zone", 1, zone("201"))
    with pytest.raises(ArchicadDataError):
        take(model, clear_heights_m={"201": 2.5})


def test_without_clear_heights_numbers_are_unchanged(model):
    out, rows = take(model)
    z = rows["101"]
    assert z["wall_finish_m2"] == 14 * 3.0 - (2.1 + 1.2) and z["baseboard_m"] == 13 and z["volume_m3"] == 36
    assert z["wall_finish_formula"] == "perimeter_m × height_m − opening areas on boundary"
    assert "deducted_area_m2" not in z["openings_on_boundary"][0]
    assert out["zones_without_clear_height"]["count"] == 2


TOP = g(900)


def with_tops(m, tops):
    m.add_property(TOP, "General", "Top elevation to home story", builtin="General_TopElevationToHomeStory")
    for z, top in tops.items():
        m.elements[g(z)]["props"][TOP] = top


def walls_of(m):
    return takeoff.get_wall_takeoff_impl(m, 1, "1F")


def test_walls_above_the_adjacent_zone_top(model):
    model.elements[g(1)]["details"]["height"] = 6.0
    with_tops(model, {30: "3.0", 31: "3.0"})
    model.add_element(g(2), "Wall", 0, wall(), eid="W2")  # bounds no zone
    out = walls_of(model)
    got = out["walls_above_zone_top"]
    assert got["count"] == 1 and got["walls"][0]["id"] == "W1"
    assert got["walls"][0]["zones"][0]["above_m"] == pytest.approx(3.0)
    assert [(u["id"], "no adjacent zone" in u["reason"]) for u in got["unjudged"]] == [("W2", True)]
    w1 = next(w for w in out["walls"] if w["id"] == "W1")
    assert w1["gross_area_m2"] == pytest.approx(24) and w1["opening_area_m2"] == pytest.approx(3.3)


def test_wall_level_with_the_zone_top_is_not_above(model):
    with_tops(model, {30: "3.0"})
    assert walls_of(model)["walls_above_zone_top"] | {"note": ""} == {
        "count": 0, "walls": [], "unjudged": [], "not_checked": None, "note": ""}


def test_unreadable_top_is_not_reported_as_not_above(model):
    out = walls_of(model)  # the model has no top elevation property
    got = out["walls_above_zone_top"]
    assert got["count"] == 0 and got["unjudged"][0]["reason"] == "zone top could not be read"
    assert any("do not treat them as not above" in w for w in out["warnings"])


def test_failed_relations_leave_the_list_null(model):
    model.failing.add("GetRelationsOfElements")
    out = walls_of(model)
    assert out["walls_above_zone_top"]["walls"] is None and out["walls"][0]["net_area_m2"] is not None


def test_tall_wall_index_keeps_walls_beside_excluded_rooms():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_element(g(1), "Wall", 0, wall(6.0), eid="SHARED")  # exactly the threshold
    m.add_element(g(2), "Wall", 0, wall(7.0), eid="SHAFT")
    for n, number, name in [(30, "101", "辦公室"), (31, "102", "管道間"), (32, "103", "樓梯間")]:
        m.add_element(g(n), "Zone", 0, zone(number) | {"name": name})
    for z, walls in {30: [1], 31: [1, 2], 32: [2]}.items():
        m.relations[g(z)] = {"zoneRelations": {"wallParts": [part(g(w), 4) for w in walls]}}
    out = checks.find_tall_walls_impl(m, 1, "1F", exclude_zone_keywords=["管道間", "樓梯間"])
    assert [(w["id"], w["zones"], w["excluded_zones"]) for w in out["walls"]] == [("SHARED", ["101 辦公室"], ["102 管道間"])]
    assert [w["id"] for w in out["walls_only_excluded_zones"]] == ["SHAFT"]
    assert out["zones"] == ["101 辦公室"] and out["removed_zones"] == ["102 管道間", "103 樓梯間"]


def above(out):
    return [w for w in out["warnings"] if "above the zone height" in w]


def test_clear_height_above_the_zone_height_warns_once_and_is_still_used(model):
    out, rows = take(model, clear_heights_m={"101": 2600, "102": 3.5})
    assert rows["101"]["wall_finish_m2"] == pytest.approx(14 * 2600 - 3.3)
    [warning] = above(out)
    assert "101 Z101: clear height 2600 m, zone height 3 m" in warning and "102 Z102" in warning
    assert "metres" in warning


@pytest.mark.parametrize("given", [None, {"101": 3.0}, {"101": 2.5}])
def test_clear_height_up_to_the_zone_height_does_not_warn(model, given):
    assert not above(take(model, clear_heights_m=given)[0])


def test_clear_height_is_not_compared_with_an_unreadable_zone_height(model):
    model.elements[g(30)]["details"]["height"] = None
    out, rows = take(model, clear_heights_m={"101": 2600})
    assert not above(out) and rows["101"]["finish_height_m"] == 2600


def two_stories(m):
    """A 7 m wall W1 on 1F with a round window of 2F, and 2F's own wall with a window."""
    m.add_story(1, "2F", 3.0)
    m.elements[g(1)]["details"]["height"] = 7.0
    opening = lambda owner, lib="N", **size: {"libPart": {"name": lib}, "ownerElementId": {"guid": owner}} | size
    m.add_element(g(40), "Window", 1, opening(g(1).lower(), "圓窗", width=1.0, height=1.0), eid="UP")
    m.add_element(g(2), "Wall", 1, wall(), eid="W2F")
    m.add_element(g(41), "Window", 1, opening(g(2), width=1.0, height=1.0), eid="OWN2F")


def test_wall_takeoff_deducts_hosted_openings_of_other_stories_once(model):
    two_stories(model)
    out = walls_of(model)
    [w1] = out["walls"]
    assert [o["id"] for o in w1["openings"]] == ["D1", "N1", "UP"]
    assert w1["net_area_m2"] == pytest.approx(28 - 2.1 - 1.2 - math.pi / 4)
    up = w1["openings"][2]
    assert (up["home_floor_index"], up["home_story"]) == (1, "2F") and "home_story" not in w1["openings"][0]
    [warning] = [w for w in out["warnings"] if "another home story" in w]
    assert warning.startswith("1 ")


def test_other_story_opening_without_size_or_in_a_skipped_wall(model):
    two_stories(model)
    del model.elements[g(40)]["details"]["width"]
    [w1] = walls_of(model)["walls"]
    assert w1["openings"][2]["area_m2"] is None and any("has no size" in w for w in w1["warnings"])
    model.elements[g(1)]["hotlink"] = g(999)
    out = walls_of(model)
    assert out["walls"] == [] and not any("another home story" in w for w in out["warnings"])


def test_opening_without_a_readable_story_is_counted_not_deducted(model):
    two_stories(model)
    answer = model._t_GetDetailsOfElements

    def without_story(params):
        model.elements[g(40)]["floorIndex"] = 1
        out = answer(params)
        for item, row in zip(params["elements"], out["detailsOfElements"]):
            if item["elementId"]["guid"] == g(40):
                del row["floorIndex"]
        return out

    model._t_GetDetailsOfElements = without_story
    out = walls_of(model)
    assert [o["id"] for o in out["walls"][0]["openings"]] == ["D1", "N1"]
    assert out["unreadable"]["openings"] == 1 and any("may be too large" in w for w in out["warnings"])
