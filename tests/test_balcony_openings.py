"""Doors and windows from a room to a balcony or terrace count as exterior openings of the room.
Method: domain/exterior-openings-review-archicad.md, section 陽台、露台."""

import pytest

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools import review
from fake_archicad import FakeArchicad, g

TOP = g(9302)
ROOM, ROOM2, BALCONY, BALCONY2 = g(10), g(11), g(12), g(13)


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


class Plan:
    """A small one-story model. Walls run along y = const, so left of a west-to-east wall is north."""

    def __init__(self):
        self.m = FakeArchicad()
        self.m.add_story(0, "1F", 0.0)
        self.m.add_property(TOP, "General", "Top elevation to home story",
                            builtin="General_TopElevationToHomeStory")
        self.parts: dict[str, list[dict]] = {}

    def zone(self, guid, name, number, outline):
        self.m.add_element(guid, "Zone", 0, {"name": name, "numberStr": number, "polygonOutline": outline,
                                             "height": 3.0, "bottomOffset": 0.0}, {TOP: "3.0"})
        self.parts.setdefault(guid, [])

    def wall(self, n, beg, end, *along):
        """along: (zone, from, to) distances from the start of the wall."""
        self.m.add_element(g(n), "Wall", 0, {
            "geometryType": "Straight", "height": 3.0, "bottomOffset": 0.0, "begThickness": 0.2,
            "endThickness": 0.2, "begCoordinate": dict(zip("xy", beg)), "endCoordinate": dict(zip("xy", end))})
        for zone, start, stop in along:
            self.parts[zone].append({"elementId": {"guid": g(n)}, "begDistance": start, "endDistance": stop})

    def opening(self, n, wall, mark, *sides, etype="Window", width=2.0, height=2.0, sill=0.0):
        self.m.add_element(g(n), etype, 0, {"width": width, "height": height, "sillHeight": sill,
                                            "libPart": {"name": "落地窗"},
                                            "ownerElementId": {"guid": g(wall)}}, eid=mark)
        self.m.relations[g(n)] = {"openingRelations": {k: {"guid": z} for k, z in zip(("fromRoom", "toRoom"), sides)}}

    def run(self, **kwargs):
        for zone, parts in self.parts.items():
            self.m.relations[zone] = {"zoneRelations": {"elementsGroupedByType": [], "wallParts": parts,
                                                        "beamParts": [], "curtainWallSegmentParts": []}}
        return review.get_exterior_openings_by_zone_impl(self.m, 1, "1F", **kwargs)


def numbered(out):
    return {z["number"]: z for z in out["zones"]}


def ids(zone):
    return sorted(o["id"] for o in zone["openings"])


def balcony_plan(balcony_name="陽台", reverse=False):
    """Room 0-10 x 0-4, balcony over the west half of its north wall; the east half of that wall is outside."""
    p = Plan()
    p.zone(ROOM, "客廳", "101", rect(0, 0, 10, 4))
    p.zone(BALCONY, balcony_name, "102", rect(0, 4.2, 5, 6))
    ends = ((10, 4.1), (0, 4.1)) if reverse else ((0, 4.1), (10, 4.1))
    balcony_part = (5, 10) if reverse else (0, 5)
    p.wall(1, *ends, (ROOM, 0, 10), (BALCONY, *balcony_part))
    p.opening(20, 1, "D1", ROOM, BALCONY, etype="Door", width=2.0, height=2.0)
    p.opening(21, 1, "W1", ROOM, width=2.0, height=1.0, sill=1.0)
    return p


@pytest.mark.parametrize("name", ["陽台", "陽臺", "露台", "露臺", "南側景觀陽台"])
def test_door_to_balcony_is_an_exterior_opening_of_the_room(name):
    out = balcony_plan(name).run()
    assert list(numbered(out)) == ["101"]
    room = numbered(out)["101"]
    assert ids(room) == ["D1", "W1"]
    door = {o["id"]: o for o in room["openings"]}["D1"]
    assert door["adjoins_outdoor_zone"] == {"guid": BALCONY, "number": "102", "name": name}
    assert door["evidence"].startswith("exterior candidate")
    assert out["interior_openings_skipped"] == 0
    assert [(z["guid"], z["name"]) for z in out["outdoor_zones"]] == [(BALCONY, name)]


@pytest.mark.parametrize("reverse", [False, True])
def test_same_wall_partly_to_balcony_partly_outside(reverse):
    room = numbered(balcony_plan(reverse=reverse).run())["101"]
    rows = {o["id"]: o for o in room["openings"]}
    assert set(rows) == {"D1", "W1"}
    assert all(o["evidence"].startswith("exterior candidate") for o in rows.values())
    assert "adjoins_outdoor_zone" not in rows["W1"]


def test_balcony_on_both_sides_of_a_room():
    p = Plan()
    p.zone(ROOM, "臥室", "101", rect(0, 0, 5, 4))
    p.zone(BALCONY, "陽台", "102", rect(0, 4.2, 5, 6))
    p.zone(BALCONY2, "露台", "103", rect(0, -2, 5, -0.2))
    p.wall(1, (0, 4.1), (5, 4.1), (ROOM, 0, 5), (BALCONY, 0, 5))
    p.wall(2, (0, -0.1), (5, -0.1), (ROOM, 0, 5), (BALCONY2, 0, 5))
    p.opening(20, 1, "N", ROOM, BALCONY)
    p.opening(21, 2, "S", BALCONY2, ROOM)
    out = p.run()
    rows = {o["id"]: o for o in numbered(out)["101"]["openings"]}
    assert {k: v["adjoins_outdoor_zone"]["number"] for k, v in rows.items()} == {"N": "102", "S": "103"}
    assert all(o["evidence"].startswith("exterior candidate") for o in rows.values())
    assert len(out["outdoor_zones"]) == 2


def test_openings_between_balconies_or_from_a_balcony_outside_belong_to_no_room():
    p = balcony_plan()
    p.zone(BALCONY2, "陽臺", "103", rect(-3, 4.2, -0.2, 6))
    p.wall(2, (-0.1, 4.2), (-0.1, 6), (BALCONY, 0, 1.8), (BALCONY2, 0, 1.8))
    p.wall(3, (0, 6.1), (5, 6.1), (BALCONY, 0, 5))
    p.opening(22, 2, "BB", BALCONY, BALCONY2)
    p.opening(23, 3, "BO", BALCONY)
    p.opening(24, 3, "SAME", BALCONY, BALCONY)
    out = p.run(required_ratio=0.1)
    assert list(numbered(out)) == ["101"] and ids(numbered(out)["101"]) == ["D1", "W1"]
    left_out = out["outdoor_only_openings"]
    assert left_out["count"] == 3 and {o["id"] for o in left_out["openings"]} == {"BB", "BO", "SAME"}
    assert out["same_zone_both_sides"]["count"] == 0
    assert out["interior_openings_skipped"] == 0 and out["openings_without_zone"] == 0


def test_outdoor_only_opening_in_a_wall_of_a_room_is_flagged_not_counted():
    p = balcony_plan()
    p.opening(22, 1, "ODD", BALCONY)          # Archicad relates it to the balcony only, the wall also has the room
    out = p.run()
    assert "ODD" not in ids(numbered(out)["101"])
    assert out["outdoor_only_openings"]["openings"][0]["owner_wall_has_room_zone"] is True
    assert any("room along their wall" in w for w in out["warnings"])


def test_room_wall_with_rooms_on_both_sides_stays_uncertain():
    p = balcony_plan()
    p.zone(ROOM2, "書房", "103", rect(5, 4.2, 10, 8))
    p.parts[ROOM2].append({"elementId": {"guid": g(1)}, "begDistance": 5, "endDistance": 10})
    door = {o["id"]: o for o in numbered(p.run())["101"]["openings"]}["D1"]
    assert door["evidence"].startswith("uncertain")


def test_room_to_room_openings_stay_interior():
    p = balcony_plan()
    p.zone(ROOM2, "臥室", "103", rect(10.2, 0, 14, 4))
    p.wall(2, (10.1, 0), (10.1, 4), (ROOM, 0, 4), (ROOM2, 0, 4))
    p.opening(22, 2, "INT", ROOM, ROOM2, etype="Door")
    out = p.run()
    assert "INT" not in ids(numbered(out)["101"]) and numbered(out)["103"]["openings"] == []
    assert out["interior_openings_skipped"] == 1


def test_empty_keywords_give_the_old_behaviour():
    out = balcony_plan().run(outdoor_zone_keywords=[])
    assert list(numbered(out)) == ["101", "102"]
    assert ids(numbered(out)["101"]) == ["W1"]          # the balcony door counted as interior before
    assert out["interior_openings_skipped"] == 1
    assert out["outdoor_zones"] == [] and out["outdoor_only_openings"]["count"] == 0
    assert not any("balcony" in w for w in out["warnings"])


def test_given_keywords_replace_the_defaults():
    out = balcony_plan("Balcony").run(outdoor_zone_keywords=["balcony"])
    assert ids(numbered(out)["101"]) == ["D1", "W1"] and list(numbered(out)) == ["101"]


def test_excluding_the_balcony_from_the_list_keeps_it_outdoor():
    out = balcony_plan().run(exclude_zone_keywords=["陽台"])
    assert ids(numbered(out)["101"]) == ["D1", "W1"] and len(out["outdoor_zones"]) == 1


def test_one_reminder_when_nothing_is_designated():
    p = balcony_plan()
    p.opening(22, 1, "D2", ROOM, BALCONY, etype="Door")
    out = p.run(required_ratio=0.2)
    reminders = [w for w in out["warnings"] if "deep_balcony_openings" in w]
    assert len(reminders) == 1 and reminders[0].startswith("2 openings adjoin a balcony")
    room = numbered(out)["101"]
    assert "daylight_area_m2" not in room and "daylight_ratio" not in room
    assert not [w for w in p.run(deep_balcony_openings=[])["warnings"] if "deep_balcony_openings" in w]


def test_deep_balcony_discount_changes_daylight_only():
    p = balcony_plan()
    plain = numbered(p.run(required_ratio=0.14, band_below_top_m=1.5, apply_operation_factors=True,
                           opening_types={"D1": "casement", "W1": "casement"}))["101"]
    out = p.run(required_ratio=0.14, band_below_top_m=1.5, apply_operation_factors=True,
                opening_types={"D1": "casement", "W1": "casement"}, deep_balcony_openings=["D1"])
    room = numbered(out)["101"]
    assert room["opening_area_m2"] == pytest.approx(6.0) and room["ratio"] == pytest.approx(0.15)
    assert room["daylight_area_m2"] == pytest.approx(4.0 * 0.7 + 2.0)
    assert room["daylight_ratio"] == pytest.approx(4.8 / 40)
    assert plain["below_required"] is False and room["below_required"] is True
    for key in ("band_area_m2", "band_ratio", "effective_area_m2", "effective_ratio"):
        assert room[key] == pytest.approx(plain[key]), key
    rows = {o["id"]: o for o in room["openings"]}
    assert rows["D1"]["area_m2"] == pytest.approx(4.0) and rows["D1"]["daylight_area_m2"] == pytest.approx(2.8)
    assert rows["W1"]["daylight_area_m2"] == pytest.approx(2.0)
    assert out["deep_balcony"] == {"factor": 0.7, "openings": [g(20)], "designations_not_used": [],
                                   "without_adjoining_outdoor_zone": []}
    assert not [w for w in out["warnings"] if "deep_balcony_openings" in w or "露臺" in w]


def test_deep_balcony_by_guid_and_opening_without_modelled_balcony():
    out = balcony_plan().run(deep_balcony_openings=[g(21).lower()])
    assert numbered(out)["101"]["daylight_area_m2"] == pytest.approx(4.0 + 2.0 * 0.7)
    assert out["deep_balcony"]["without_adjoining_outdoor_zone"] == [g(21)]
    assert any("no adjoining outdoor zone" in w for w in out["warnings"])


def test_designated_terrace_opening_is_discounted_with_a_warning():
    out = balcony_plan("露台").run(deep_balcony_openings=["D1"])
    assert numbered(out)["101"]["daylight_area_m2"] == pytest.approx(4.8)
    assert any("露臺除外" in w and "D1" in w for w in out["warnings"])


@pytest.mark.parametrize("keys, message", [(["NOPE"], "no door or window"), (["DUP"], "give the GUID instead")])
def test_deep_balcony_bad_keys_are_refused(keys, message):
    p = balcony_plan()
    p.opening(22, 1, "DUP", ROOM)
    p.opening(23, 1, "DUP", ROOM)
    with pytest.raises(ac.ArchicadDataError, match=message):
        p.run(deep_balcony_openings=keys)


def test_deep_balcony_opening_outside_the_result_is_reported():
    p = balcony_plan()
    p.opening(22, 1, "BO", BALCONY)
    out = p.run(deep_balcony_openings=["BO"])
    assert [r["guid"] for r in out["deep_balcony"]["designations_not_used"]] == [g(22)]
    assert out["deep_balcony"]["openings"] == []
    assert numbered(out)["101"]["daylight_area_m2"] == pytest.approx(6.0)


def corridor_plan(corridor_part=False):
    """Room south of a wall; north of it a balcony (west half) and a corridor (east half). Archicad gives the
    corridor door the room side only."""
    p = Plan()
    p.zone(ROOM, "臥室", "101", rect(0, 0, 10, 4))
    p.zone(BALCONY, "陽台", "102", rect(0, 4.2, 5, 6))
    p.zone(ROOM2, "走廊", "103", rect(5, 4.2, 10, 6))
    p.wall(1, (0, 4.1), (10, 4.1), (ROOM, 0, 10), (BALCONY, 0, 5), *([(ROOM2, 5, 10)] if corridor_part else []))
    p.opening(20, 1, "EAST", ROOM, etype="Door")
    p.opening(21, 1, "WEST", ROOM, BALCONY, etype="Door")
    return p


def evidence(out, mark):
    return {o["id"]: o for o in numbered(out)["101"]["openings"]}[mark]["evidence"]


@pytest.mark.parametrize("corridor_part", [False, True])
def test_corridor_door_lacking_a_side_is_not_upgraded_by_a_balcony_elsewhere(corridor_part):
    p = corridor_plan(corridor_part)
    assert evidence(p.run(outdoor_zone_keywords=[]), "EAST").startswith("uncertain")
    out = p.run()
    assert evidence(out, "EAST").startswith("uncertain")
    assert evidence(out, "WEST").startswith("uncertain" if corridor_part else "exterior candidate")


def test_room_to_room_door_stays_interior_when_the_other_wall_part_is_missing():
    p = corridor_plan()
    p.opening(22, 1, "THROUGH", ROOM, ROOM2, etype="Door")
    assert "THROUGH" not in ids(numbered(p.run())["101"])


def test_openings_without_any_zone_on_a_zone_wall_are_listed_with_one_reminder():
    p = balcony_plan()
    p.opening(22, 1, "LOST", etype="Door")
    p.opening(23, 1, "LOST2")
    p.wall(2, (0, 20), (10, 20))
    p.opening(24, 2, "FREE")               # its wall bounds no zone
    out = p.run()
    listed = out["unrelated_openings_on_zone_walls"]
    assert listed["count"] == 2 and {(o["guid"], o["id"]) for o in listed["openings"]} == {
        (g(22), "LOST"), (g(23), "LOST2")}
    reminders = [w for w in out["warnings"] if "unrelated_openings_on_zone_walls" in w]
    assert len(reminders) == 1 and reminders[0].startswith("2 openings")
    assert out["openings_without_zone"] == 3


def test_the_list_of_unrelated_openings_leaves_old_warnings_alone_without_outdoor_zones():
    p = balcony_plan()
    p.opening(22, 1, "LOST")
    out = p.run(outdoor_zone_keywords=[])
    assert out["unrelated_openings_on_zone_walls"]["count"] == 1
    assert not any("unrelated_openings_on_zone_walls" in w for w in out["warnings"])
    assert "unrelated_openings_on_zone_walls" not in balcony_plan().run()


@pytest.mark.parametrize("name", ["Terrace", "TERRACE 2"])
def test_custom_english_terrace_name_gets_the_terrace_warning(name):
    out = balcony_plan(name).run(outdoor_zone_keywords=["terrace"], deep_balcony_openings=["D1"])
    assert numbered(out)["101"]["daylight_area_m2"] == pytest.approx(4.8)
    assert any("露臺除外" in w and "D1" in w for w in out["warnings"])


def test_custom_outdoor_name_that_is_neither_gets_one_sentence_about_terraces():
    out = balcony_plan("後院").run(outdoor_zone_keywords=["後院"], deep_balcony_openings=["D1"])
    assert numbered(out)["101"]["daylight_area_m2"] == pytest.approx(4.8)
    about = [w for w in out["warnings"] if "露臺除外" in w]
    assert len(about) == 1 and "D1" in about[0] and "balcony or a terrace" in about[0]


@pytest.mark.parametrize("name", ["陽台", "Balcony"])
def test_a_balcony_name_gets_no_terrace_warning(name):
    out = balcony_plan(name).run(outdoor_zone_keywords=["陽台", "balcony"], deep_balcony_openings=["D1"])
    assert not any("露臺除外" in w for w in out["warnings"])


def placed(p, n, offset):
    p.m.elements[g(n)]["details"]["centerOffset"] = offset
    return p


def test_door_related_to_the_room_only_beside_a_balcony_segment_is_marked():
    p = balcony_plan()                      # balcony along 0-5 of the wall
    p.opening(22, 1, "LONE", ROOM, etype="Door")
    p.opening(23, 1, "PAST", ROOM, etype="Door")
    placed(placed(p, 22, 2.0), 23, 8.0)
    out = p.run()
    rows = {o["id"]: o for o in numbered(out)["101"]["openings"]}
    assert rows["LONE"]["may_adjoin_outdoor_zone"]["number"] == "102"
    assert "adjoins_outdoor_zone" not in rows["LONE"]
    assert rows["LONE"]["evidence"].startswith("exterior candidate") and "not related" in rows["LONE"]["evidence"]
    assert "may_adjoin_outdoor_zone" not in rows["PAST"] and "may_adjoin_outdoor_zone" not in rows["W1"]
    assert "no zone" in rows["PAST"]["evidence"]
    assert any(w.startswith("1 openings may adjoin a balcony") for w in out["warnings"])


def test_no_mark_without_a_position_or_for_a_balcony_on_the_room_side():
    p = balcony_plan()
    p.opening(22, 1, "LONE", ROOM, etype="Door")
    assert "may_adjoin_outdoor_zone" not in str(p.run())
    p = Plan()
    p.zone(ROOM, "臥室", "101", rect(0, 0, 5, 4))
    p.zone(BALCONY, "陽台", "102", rect(5, 0, 10, 4))        # south of the wall, like the room
    p.wall(1, (0, 4.1), (10, 4.1), (ROOM, 0, 5), (BALCONY, 5, 10))
    p.opening(22, 1, "LONE", ROOM, etype="Door")
    assert "may_adjoin_outdoor_zone" not in str(placed(p, 22, 7.0).run())


def test_balcony_zone_of_another_story_is_still_outdoors():
    p = balcony_plan()
    p.m.add_story(1, "2F", 3.0)
    p.m.elements[BALCONY]["floorIndex"] = 1
    p.parts.pop(BALCONY)                    # only this story's zones are asked for their walls
    out = p.run()
    door = {o["id"]: o for o in numbered(out)["101"]["openings"]}["D1"]
    assert door["adjoins_outdoor_zone"]["number"] == "102"
    assert [z["number"] for z in out["outdoor_zones"]] == ["102"]


def test_same_zone_flag_follows_the_final_result_beside_a_balcony():
    p = corridor_plan()                                 # the corridor has no wall part
    p.opening(22, 1, "SAME", ROOM, ROOM, etype="Door")
    out = p.run()
    assert "SAME" not in ids(numbered(out)["101"])
    assert out["interior_openings_skipped"] == 1
    assert {o["id"]: o["skipped_as_interior"] for o in out["same_zone_both_sides"]["openings"]} == {"SAME": True}


@pytest.mark.parametrize("empty", [None, ""])
def test_opening_without_owner_does_not_match_a_wall_part_without_wall(empty):
    p = balcony_plan()
    p.opening(22, 1, "LOOSE", etype="Door")
    owner = {} if empty is None else {"ownerElementId": {"guid": empty}}
    details = p.m.elements[g(22)]["details"]
    details.pop("ownerElementId")
    details.update(owner)
    p.parts[ROOM].append({"elementId": {} if empty is None else {"guid": empty}, "begDistance": 0, "endDistance": 1})
    out = p.run()
    assert out["openings_without_zone"] == 1
    assert "unrelated_openings_on_zone_walls" not in out
    assert not any("unrelated_openings_on_zone_walls" in w for w in out["warnings"])
