import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import clashes, openings
from fake_archicad import FakeArchicad, g

MARK = g(9101)


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.0)
    m.add_property(MARK, "門窗", "門編號")
    # structure on 1F
    m.add_element(g(1), "Column", 0, eid="C1")
    m.add_element(g(2), "Beam", 0, eid="B1")
    m.add_element(g(3), "Wall", 0, eid="W1")
    m.add_element(g(4), "Wall", 0, eid="W2")
    m.add_element(g(5), "Slab", 1, eid="S2")
    m.add_element(g(6), "Wall", 0, eid="HW", hotlink=g(999))
    m.collisions = [
        (g(2), g(3), True, False),   # beam × wall
        (g(1), g(2), True, True),    # column × beam
        (g(2), g(4), False, True),   # beam × wall, clearance only
        (g(2), g(6), True, False),   # beam × hotlinked wall
        (g(3), g(4), True, False),   # wall × wall
    ]
    # zones and doors on 1F
    m.add_element(g(10), "Zone", 0, {"name": "辦公室", "numberStr": "101"})
    m.add_element(g(11), "Zone", 0, {"name": "走廊", "numberStr": "100"})
    m.add_element(g(12), "Zone", 0, {"name": "機房", "numberStr": "102"})
    m.add_element(g(13), "Zone", 0, {"name": "GROUPS ROOM", "numberStr": "103"})
    door = lambda w, lib: {"width": w, "libPart": {"name": lib}}
    m.add_element(g(20), "Door", 0, door(0.9, "單開門"), {MARK: "D1"}, eid="D-01")
    m.add_element(g(21), "Door", 0, door(0.9, "單開門"), {MARK: "D1"}, eid="D-02")
    m.add_element(g(22), "Door", 0, door(1.8, "雙開門"), {MARK: "D2"}, eid="D-03")
    m.add_element(g(23), "Door", 0, door(3.0, "鐵捲門"), {MARK: "RS"}, eid="D-04")
    m.add_element(g(24), "Door", 0, door(0.8, "單開門"), {MARK: "D1"}, eid="D-05")
    m.add_element(g(25), "Door", 0, door(0.9, "單開門"), {MARK: "D1"}, eid="D-06")
    m.add_element(g(26), "Door", 1, door(0.9, "單開門"), {MARK: "D1"}, eid="D-07")
    rel = lambda a, b=None: {"openingRelations": {k: {"guid": v} for k, v in (("fromRoom", a), ("toRoom", b)) if v}}
    m.relations.update({
        g(20): rel(g(10), g(11)),
        g(21): rel(g(11)),            # one-sided
        g(22): rel(g(13), g(11)),     # GROUPS ROOM must not match 'ups'
        g(23): rel(g(11), g(10)),     # excluded by library part
        g(24): rel(g(12), g(11)),     # excluded by zone (機房)
        g(25): {"openingRelations": {}},  # no zone either side
    })
    return m


def test_collisions_story_hotlink_dedup_and_order(model):
    out = clashes.check_collisions_impl(model, 1, ["Beam", "Column"], ["Wall", "Beam"], story="1F")
    assert out["group2"]["skipped"]["hotlinked"] == 1
    kinds = [(p["a"]["id"], p["b"]["id"]) for p in out["pairs"]]
    # column × beam counted once although both are in both groups; hotlinked wall excluded
    assert out["total"] == 3 and len(kinds) == 3
    assert {"C1", "B1"} == set(kinds[0])                      # column first
    assert out["clearance_only"] == 1 and out["body_collisions"] == 2
    assert out["most_hit"][0]["id"] == "B1"
    assert "settings" not in model.collision_calls[0]


def test_collisions_settings_all_or_nothing(model):
    out = clashes.check_collisions_impl(model, 1, ["Beam"], ["Wall"], volume_tolerance=0.01, include_hotlinked=True)
    assert model.collision_calls[-1]["settings"] == {"volumeTolerance": 0.01, "performSurfaceCheck": False,
                                                     "surfaceTolerance": 0.001}
    assert out["total"] == 3


def test_collisions_empty_group_and_bad_input(model):
    out = clashes.check_collisions_impl(model, 1, ["Column"], ["Slab"], story="1F")
    assert out["total"] == 0 and "empty" in out["note"]
    with pytest.raises(ArchicadDataError):
        clashes.check_collisions_impl(model, 1, [], ["Wall"])


def test_keyword_hit_word_boundaries():
    kw = ["ups", "機房", "AHU"]
    assert openings.keyword_hit("GROUPS ROOM", kw) is None
    assert openings.keyword_hit("UPS room", kw) == "ups"
    assert openings.keyword_hit("ups-room", kw) == "ups"
    assert openings.keyword_hit("消防 機 房", kw) == "機房"
    assert openings.keyword_hit("AHU_2", kw) == "AHU"


def test_count_doors_rules(model):
    out = openings.count_openings_by_zone_impl(model, 1, story="1F", exclude_zone_keywords=["機房", "ups"],
                                               exclude_libpart_keywords=["鐵捲門"])
    assert out["total_openings"] == 6
    assert out["included"] == 3
    assert out["groups"]["單開門"] == {"count": 2, "opening_width_sum_m": 1.8, "missing_width": 0}
    assert out["groups"]["雙開門"]["count"] == 1
    reasons = {o["id"]: o["reason"] for o in out["excluded"]}
    assert "機房" in reasons["D-05"] and "鐵捲門" in reasons["D-04"]
    assert [o["id"] for o in out["no_zone"]] == ["D-06"]
    assert out["one_sided"] == 1
    assert out["per_zone"]["100 走廊"] == 3


def test_count_doors_group_by_property_and_width(model):
    out = openings.count_openings_by_zone_impl(model, 1, story="1F", group_by="門窗/門編號")
    assert out["groups"]["D1"]["count"] == 3 and out["groups"]["RS"]["count"] == 1
    out = openings.count_openings_by_zone_impl(model, 1, story="1F", group_by="width")
    assert out["groups"]["900 mm"]["count"] == 2
    with pytest.raises(ArchicadDataError):
        openings.count_openings_by_zone_impl(model, 1, opening_types=["Wall"])
