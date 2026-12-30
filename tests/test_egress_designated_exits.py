"""Tests for designated-exits-only behaviour in check_walking_distance."""

import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import egress
from fake_archicad import FakeArchicad, g


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


CORRIDOR, OFFICE, STAIR = g(1), g(2), g(3)
W_MID, W_STAIR, W_NORTH = g(10), g(11), g(12)
D_ROOM, D_STAIR, D_EXT = g(20), g(21), g(22)


@pytest.fixture
def floor_with_ext_door():
    """Office connected to corridor (x=1) and then stair (x=20.1), plus an exterior door on the north wall of the office."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.6)
    zone = lambda num, name, poly: {"numberStr": num, "name": name, "polygonOutline": poly}
    m.add_element(CORRIDOR, "Zone", 0, zone("100", "走廊", rect(0, 0, 20, 2)))
    m.add_element(OFFICE, "Zone", 0, zone("101", "辦公室", rect(0, 2.2, 8, 8)))
    m.add_element(STAIR, "Zone", 0, zone("S1", "樓梯間", rect(20.2, 0, 24, 4)))
    wall = lambda x0, y0, x1, y1: {
        "begCoordinate": {"x": x0, "y": y0},
        "endCoordinate": {"x": x1, "y": y1},
        "begThickness": 0.2,
    }
    m.add_element(W_MID, "Wall", 0, wall(0, 2.1, 20, 2.1), eid="W-MID")
    m.add_element(W_STAIR, "Wall", 0, wall(20.1, 0, 20.1, 4), eid="W-STAIR")
    m.add_element(W_NORTH, "Wall", 0, wall(0, 8.1, 8, 8.1), eid="W-NORTH")
    door = lambda owner, c, lib="Door": {
        "libPart": {"name": lib},
        "ownerElementId": {"guid": owner},
        "width": 0.9,
        "centerOffset": c,
    }
    m.add_element(D_ROOM, "Door", 0, door(W_MID, 1.0), eid="D-101")
    m.add_element(D_STAIR, "Door", 0, door(W_STAIR, 1.0), eid="D-S1")
    m.add_element(D_EXT, "Door", 0, door(W_NORTH, 4.0, lib="Exterior Door"), eid="D-EXT-1")
    m.relations.update({
        D_ROOM: {"openingRelations": {"fromRoom": {"guid": OFFICE}, "toRoom": {"guid": CORRIDOR}}},
        D_STAIR: {"openingRelations": {"fromRoom": {"guid": CORRIDOR}, "toRoom": {"guid": STAIR}}},
        D_EXT: {"openingRelations": {"fromRoom": {"guid": OFFICE}}},
    })
    return m


# ---- 1. same plan: undesignated exterior door vs designated exterior door

def test_undesignated_exterior_door_is_not_an_exit_distance_goes_to_stair(floor_with_ext_door):
    """Without designating D_EXT, the office measures to the stair (~26-29 m), not early to D_EXT (~7.5 m)."""
    out = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", cell_m=0.25)
    z = {r["zone"]: r for r in out["zones"]}
    office_dist = z["101 辦公室"]["max_walking_m"]
    assert 26 < office_dist < 29, f"Expected distance to stair (~26-29 m), got {office_dist} m"
    assert out["status"].startswith("pending")
    assert "compliant" not in str(out).lower()

    assert out["undesignated_exterior_doors"] == [{
        "door": D_EXT,
        "id": "D-EXT-1",
        "libpart": "Exterior Door",
        "x": 4.0,
        "y": 8.1,
        "zones": ["101 辦公室"],
    }]
    ext_row = next(d for d in out["doors"] if d["door"] == D_EXT)
    assert ext_row["exit"] is False and ext_row["blocked_as_undesignated_exterior"] is True

    # Default stair zone recognition is reported with its basis and auto_detected=True
    stair_exit = next(e for e in out["exits"] if e["kind"] == "stair_zone")
    assert stair_exit["zone"] == "S1 樓梯間"
    assert stair_exit["basis"] == "default_stair_zone_keywords"
    assert stair_exit["auto_detected"] is True
    stair_door_exit = next(e for e in out["exits"] if e["kind"] == "door" and e["door"] == D_STAIR)
    assert stair_door_exit["auto_detected"] is True


@pytest.mark.parametrize("kw", [
    {"exit_doors": ["D-EXT-1"]},
    {"exit_doors": [D_EXT]},
    {"exit_doors": [D_EXT.lower()]},
    {"exit_door_keywords": ["Exterior"]},
])
def test_designating_exterior_door_measures_to_it(floor_with_ext_door, kw):
    out = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", cell_m=0.25, **kw)
    z = {r["zone"]: r for r in out["zones"]}
    office_dist = z["101 辦公室"]["max_walking_m"]
    # Corner (0, 2.2) or (8, 2.2) to north door (4, 8.1): straight line ~7.1 m
    assert 6.8 < office_dist < 9.5
    assert out["undesignated_exterior_doors"] == []
    ext_exit = next(e for e in out["exits"] if e["kind"] == "door" and e["door"] == D_EXT)
    assert ext_exit["auto_detected"] is False


def test_explicit_stair_keywords_and_empty_stair_keywords(floor_with_ext_door):
    explicit = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", stair_zone_keywords=["樓梯"])
    stair_exit = next(e for e in explicit["exits"] if e["kind"] == "stair_zone")
    assert stair_exit["basis"] == "stair_zone_keywords" and stair_exit["auto_detected"] is False

    # Turning off stair auto-detection with [] + designating an exterior door leaves only the designated door.
    ground = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", stair_zone_keywords=[],
                                                exit_doors=["D-EXT-1"])
    assert ground["stair_zones"] == []
    assert [e["door"] for e in ground["exits"]] == [D_EXT]


# ---- 2. undesignated exterior doors never become shortcuts

def test_undesignated_exterior_doors_cannot_shortcut_across_a_partition():
    """Two rooms separated by a solid partition, each with an undesignated exterior door near the partition.
    Room A has no interior path to the stair; Room B connects to the stair. Room A must not sneak out its
    exterior door into Room B's exterior door or Room B."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    zA, zB, zS = g(101), g(102), g(103)
    m.add_element(zA, "Zone", 0, {"numberStr": "A", "name": "左室", "polygonOutline": rect(0, 0, 5, 6)})
    m.add_element(zB, "Zone", 0, {"numberStr": "B", "name": "右室", "polygonOutline": rect(5, 0, 10, 6)})
    m.add_element(zS, "Zone", 0, {"numberStr": "S", "name": "安全梯", "polygonOutline": rect(10.2, 0, 13, 6)})
    wS, wP, wE = g(110), g(111), g(112)
    m.add_element(wS, "Wall", 0, {"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 10, "y": 0}, "begThickness": 0.2})
    m.add_element(wP, "Wall", 0, {"begCoordinate": {"x": 5, "y": 0}, "endCoordinate": {"x": 5, "y": 6}, "begThickness": 0.2})
    m.add_element(wE, "Wall", 0, {"begCoordinate": {"x": 10.1, "y": 0}, "endCoordinate": {"x": 10.1, "y": 6}, "begThickness": 0.2})
    dA, dB, dS = g(120), g(121), g(122)
    # Wide exterior doors right beside the partition (x=4.5 and x=5.5)
    m.add_element(dA, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wS}, "width": 1.6, "centerOffset": 4.2}, eid="D-EXT-A")
    m.add_element(dB, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wS}, "width": 1.6, "centerOffset": 5.8}, eid="D-EXT-B")
    m.add_element(dS, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wE}, "width": 1.0, "centerOffset": 3.0}, eid="D-STAIR")
    m.relations.update({
        dA: {"openingRelations": {"fromRoom": {"guid": zA}}},
        dB: {"openingRelations": {"fromRoom": {"guid": zB}}},
        dS: {"openingRelations": {"fromRoom": {"guid": zB}, "toRoom": {"guid": zS}}},
    })

    out = egress.check_walking_distance_impl(m, 1, "1F", cell_m=0.25)
    zones = {r["zone"]: r for r in out["zones"]}
    assert zones["B 右室"]["max_walking_m"] is not None
    assert zones["A 左室"]["max_walking_m"] is None
    assert "undesignated exterior door" in zones["A 左室"]["warning"]
    assert {d["id"] for d in out["undesignated_exterior_doors"]} == {"D-EXT-A", "D-EXT-B"}


def test_facing_undesignated_exterior_doors_across_courtyard_do_not_connect():
    """Two rooms separated by an outdoor gap with facing undesignated exterior doors must not connect across the gap."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    zA, zB, zS = g(201), g(202), g(203)
    m.add_element(zA, "Zone", 0, {"numberStr": "A", "name": "北棟", "polygonOutline": rect(0, 0, 5, 5)})
    m.add_element(zB, "Zone", 0, {"numberStr": "B", "name": "南棟", "polygonOutline": rect(5.5, 0, 10, 5)})
    m.add_element(zS, "Zone", 0, {"numberStr": "S", "name": "樓梯間", "polygonOutline": rect(10.2, 0, 13, 5)})
    wA, wB, wS = g(210), g(211), g(212)
    m.add_element(wA, "Wall", 0, {"begCoordinate": {"x": 5.0, "y": 0}, "endCoordinate": {"x": 5.0, "y": 5}, "begThickness": 0.2})
    m.add_element(wB, "Wall", 0, {"begCoordinate": {"x": 5.5, "y": 0}, "endCoordinate": {"x": 5.5, "y": 5}, "begThickness": 0.2})
    m.add_element(wS, "Wall", 0, {"begCoordinate": {"x": 10.1, "y": 0}, "endCoordinate": {"x": 10.1, "y": 5}, "begThickness": 0.2})
    dA, dB, dS = g(220), g(221), g(222)
    m.add_element(dA, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wA}, "width": 1.2, "centerOffset": 2.5}, eid="D-COURT-A")
    m.add_element(dB, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wB}, "width": 1.2, "centerOffset": 2.5}, eid="D-COURT-B")
    m.add_element(dS, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wS}, "width": 1.0, "centerOffset": 2.5}, eid="D-S")
    m.relations.update({
        dA: {"openingRelations": {"fromRoom": {"guid": zA}}},
        dB: {"openingRelations": {"fromRoom": {"guid": zB}}},
        dS: {"openingRelations": {"fromRoom": {"guid": zB}, "toRoom": {"guid": zS}}},
    })

    out = egress.check_walking_distance_impl(m, 1, "1F", cell_m=0.25)
    zones = {r["zone"]: r for r in out["zones"]}
    assert zones["B 南棟"]["max_walking_m"] is not None
    assert zones["A 北棟"]["max_walking_m"] is None


def test_wide_undesignated_exterior_door_spanning_partition_does_not_bridge_zones():
    """Even if an exterior door spans past a partition corner so front cells see both rooms, blocking it prevents bridging."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    zA, zB, zS = g(301), g(302), g(303)
    m.add_element(zA, "Zone", 0, {"numberStr": "A", "name": "室A", "polygonOutline": rect(0, 0, 5, 5)})
    m.add_element(zB, "Zone", 0, {"numberStr": "B", "name": "室B", "polygonOutline": rect(5, 0, 10, 5)})
    m.add_element(zS, "Zone", 0, {"numberStr": "S", "name": "樓梯", "polygonOutline": rect(10.2, 0, 13, 5)})
    wS, wP, wE = g(310), g(311), g(312)
    m.add_element(wS, "Wall", 0, {"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 10, "y": 0}, "begThickness": 0.2})
    m.add_element(wP, "Wall", 0, {"begCoordinate": {"x": 5, "y": 0}, "endCoordinate": {"x": 5, "y": 5}, "begThickness": 0.2})
    m.add_element(wE, "Wall", 0, {"begCoordinate": {"x": 10.1, "y": 0}, "endCoordinate": {"x": 10.1, "y": 5}, "begThickness": 0.2})
    dWide, dS = g(320), g(321)
    # Straddles x=5.0 on the south wall, Archicad names only zA
    m.add_element(dWide, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wS}, "width": 2.4, "centerOffset": 5.0}, eid="D-WIDE")
    m.add_element(dS, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wE}, "width": 1.0, "centerOffset": 2.5}, eid="D-S")
    m.relations.update({
        dWide: {"openingRelations": {"fromRoom": {"guid": zA}}},
        dS: {"openingRelations": {"fromRoom": {"guid": zB}, "toRoom": {"guid": zS}}},
    })

    out = egress.check_walking_distance_impl(m, 1, "1F", cell_m=0.25)
    zones = {r["zone"]: r for r in out["zones"]}
    assert zones["A 室A"]["max_walking_m"] is None and zones["B 室B"]["max_walking_m"] is not None


# ---- 3. strict validation of exit_doors and no-exits error

def test_exit_doors_errors_for_missing_wrong_story_non_door_and_empty(floor_with_ext_door):
    # Unknown Element ID
    with pytest.raises(ArchicadDataError, match="not found"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=["D-NO-SUCH"])

    # Unknown GUID
    with pytest.raises(ArchicadDataError, match="not found"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=[g(9999)])

    # Non-Door GUID (Wall or Zone)
    with pytest.raises(ArchicadDataError, match="Wall, not a Door"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=[W_MID])
    with pytest.raises(ArchicadDataError, match="Zone, not a Door"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=[OFFICE])

    # Door on another story (2F), both by GUID and by Element ID
    d_2f = g(50)
    floor_with_ext_door.add_element(d_2f, "Door", 1, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": W_NORTH},
                                                      "width": 0.9, "centerOffset": 4.0}, eid="D-2F-ONLY")
    with pytest.raises(ArchicadDataError, match=r"2F.*not on 1F"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=[d_2f])
    with pytest.raises(ArchicadDataError, match=r"not on story 1F.*2F"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=["D-2F-ONLY"])

    # Empty / whitespace entry
    with pytest.raises(ArchicadDataError, match="non-empty"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=["   "])

    # Door on this story with missing wall geometry / centerOffset must fail, never silently skip
    d_broken = g(51)
    floor_with_ext_door.add_element(d_broken, "Door", 0, {"libPart": {"name": "Door"}}, eid="D-BROKEN")
    floor_with_ext_door.relations[d_broken] = {"openingRelations": {"fromRoom": {"guid": OFFICE}}}
    with pytest.raises(ArchicadDataError, match="host wall geometry"):
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=["D-BROKEN"])


def test_duplicate_element_id_on_same_story_raises_and_guid_disambiguates(floor_with_ext_door):
    d_ext2 = g(60)
    floor_with_ext_door.add_element(d_ext2, "Door", 0, {"libPart": {"name": "Exterior Door"},
                                                        "ownerElementId": {"guid": W_NORTH},
                                                        "width": 0.9, "centerOffset": 6.5}, eid="D-EXT-1")
    floor_with_ext_door.relations[d_ext2] = {"openingRelations": {"fromRoom": {"guid": OFFICE}}}

    with pytest.raises(ArchicadDataError) as exc:
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=["D-EXT-1"])
    msg = str(exc.value)
    assert "matches 2 doors" in msg and D_EXT in msg and d_ext2 in msg and "GUID" in msg

    # Passing the specific GUID succeeds and leaves the other door in undesignated_exterior_doors.
    out = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", exit_doors=[d_ext2])
    assert [d["door"] for d in out["undesignated_exterior_doors"]] == [D_EXT]
    assert any(e["kind"] == "door" and e["door"] == d_ext2 for e in out["exits"])


def test_no_exits_error_lists_candidate_exterior_doors(floor_with_ext_door):
    with pytest.raises(ArchicadDataError) as exc:
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", stair_zone_keywords=[])
    msg = str(exc.value)
    assert "No designated exits" in msg
    assert "D-EXT-1" in msg and D_EXT in msg and "(4.0, 8.1)" in msg


# ---- 4. passages with exit: true and interior door as designated exit

def test_passages_exit_true_still_works_without_stairs_or_exit_doors(floor_with_ext_door):
    out = egress.check_walking_distance_impl(
        floor_with_ext_door, 1, "1F", stair_zone_keywords=[],
        passages=[{"x": 4.0, "y": 8.1, "width_m": 1.2, "exit": True}],
    )
    z = {r["zone"]: r for r in out["zones"]}
    assert 6.5 < z["101 辦公室"]["max_walking_m"] < 9.5
    assert out["exits"] == [{
        "kind": "passage",
        "x": 4.0,
        "y": 8.1,
        "width_m": 1.2,
        "zones": ["101 辦公室"],
        "basis": "passages (exit: true)",
        "auto_detected": False,
    }]
    # Undesignated exterior door is still listed for user review.
    assert [d["door"] for d in out["undesignated_exterior_doors"]] == [D_EXT]


def test_interior_door_can_be_designated_as_exit(floor_with_ext_door):
    # Even if stair zone keywords do not match S1, designating D-S1 directly makes it the exit.
    out = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", stair_zone_keywords=[],
                                             exit_doors=["D-S1"])
    z = {r["zone"]: r for r in out["zones"]}
    assert 26 < z["101 辦公室"]["max_walking_m"] < 29
    assert [e["door"] for e in out["exits"]] == [D_STAIR]


# ---- 5. doors Archicad relates to no zone are blocked and listed apart

D_REL, D_NOREL = g(420), g(421)


def two_rooms(unrelated_door: bool = True):
    """Rooms A and B share a partition. B has the stair door near y=0.8. A related door joins A and B at the far end of
    the partition; a second door near y=0.8 has no zone relation and would cut the way out short."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    za, zb, zs = g(401), g(402), g(403)
    m.add_element(za, "Zone", 0, {"numberStr": "A", "name": "左室", "polygonOutline": rect(0, 0, 5, 12)})
    m.add_element(zb, "Zone", 0, {"numberStr": "B", "name": "右室", "polygonOutline": rect(5, 0, 10, 12)})
    m.add_element(zs, "Zone", 0, {"numberStr": "S", "name": "樓梯間", "polygonOutline": rect(10.2, 0, 13, 12)})
    wp, we = g(410), g(411)
    m.add_element(wp, "Wall", 0, {"begCoordinate": {"x": 5, "y": 0}, "endCoordinate": {"x": 5, "y": 12},
                                  "begThickness": 0.2})
    m.add_element(we, "Wall", 0, {"begCoordinate": {"x": 10.1, "y": 0}, "endCoordinate": {"x": 10.1, "y": 12},
                                  "begThickness": 0.2})
    door = lambda owner, c: {"libPart": {"name": "Door"}, "ownerElementId": {"guid": owner}, "width": 0.9,
                             "centerOffset": c}
    m.add_element(D_REL, "Door", 0, door(wp, 11.4), eid="D-REL")
    m.add_element(g(422), "Door", 0, door(we, 0.8), eid="D-S")
    m.relations.update({
        D_REL: {"openingRelations": {"fromRoom": {"guid": za}, "toRoom": {"guid": zb}}},
        g(422): {"openingRelations": {"fromRoom": {"guid": zb}, "toRoom": {"guid": zs}}},
    })
    if unrelated_door:
        m.add_element(D_NOREL, "Door", 0, door(wp, 0.8), eid="D-NOREL")
    return m


def walked(out, zone):
    return next(r for r in out["zones"] if r["zone"] == zone)


def test_door_without_zone_relation_is_not_a_shortcut():
    without = egress.check_walking_distance_impl(two_rooms(unrelated_door=False), 1, "1F")
    out = egress.check_walking_distance_impl(two_rooms(), 1, "1F")
    assert walked(out, "A 左室")["max_walking_m"] == walked(without, "A 左室")["max_walking_m"] > 22

    assert out["doors_without_zone_relation"] == [{
        "door": D_NOREL, "id": "D-NOREL", "libpart": "Door", "x": 5.0, "y": 0.8, "zones": ["A 左室", "B 右室"],
    }]
    assert out["undesignated_exterior_doors"] == []
    by_door = {d["door"]: d for d in out["doors"]}
    assert by_door[D_NOREL]["exit"] is False and by_door[D_NOREL]["blocked_as_no_zone_relation"] is True
    assert "blocked_as_undesignated_exterior" not in by_door[D_NOREL]
    assert "blocked_as_no_zone_relation" not in by_door[D_REL]
    warning = next(w for w in out["warnings"] if "doors_without_zone_relation" in w)
    assert warning.startswith("1 door(s)") and "did not report which zone" in warning
    assert "layer may be hidden" in warning and "exterior" not in warning

    assert without["doors_without_zone_relation"] == []
    assert not any("doors_without_zone_relation" in w for w in without["warnings"])


def test_unrelated_door_spanning_a_partition_does_not_bridge_zones(floor_with_ext_door):
    m = two_rooms(unrelated_door=False)
    del m.elements[D_REL]
    m.add_element(g(430), "Wall", 0, {"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 10, "y": 0},
                                      "begThickness": 0.2})
    m.add_element(D_NOREL, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": g(430)}, "width": 2.4,
                                       "centerOffset": 5.0}, eid="D-WIDE")
    out = egress.check_walking_distance_impl(m, 1, "1F")
    row = walked(out, "A 左室")
    assert row["max_walking_m"] is None
    assert "no zone relation" in row["warning"] and "exterior" not in row["warning"]
    assert "no door touches" not in row["warning"]


def test_door_touching_no_zone_is_listed_with_no_zones(floor_with_ext_door):
    floor_with_ext_door.add_element(g(70), "Wall", 0, {"begCoordinate": {"x": 0, "y": 20},
                                                       "endCoordinate": {"x": 8, "y": 20}, "begThickness": 0.2})
    floor_with_ext_door.add_element(g(71), "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": g(70)},
                                                       "width": 0.9, "centerOffset": 4.0}, eid="D-FAR")
    out = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F")
    assert [(d["id"], d["zones"]) for d in out["doors_without_zone_relation"]] == [("D-FAR", [])]
    assert [d["id"] for d in out["undesignated_exterior_doors"]] == ["D-EXT-1"]


def test_no_exits_error_lists_doors_without_zone_relation_apart(floor_with_ext_door):
    floor_with_ext_door.add_element(g(72), "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": W_MID},
                                                       "width": 0.9, "centerOffset": 6.0}, eid="D-NOREL")
    with pytest.raises(ArchicadDataError) as exc:
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", stair_zone_keywords=[])
    exterior, unrelated = str(exc.value).split("Doors with no zone relation")
    assert "Candidate exterior doors" in exterior and "D-EXT-1" in exterior and "D-NOREL" not in exterior
    assert "did not report which zone" in unrelated and "exit_doors" in unrelated
    assert "id=D-NOREL" in unrelated and g(72) in unrelated and "(6.0, 2.1)" in unrelated


def test_no_exits_error_with_only_unrelated_doors_does_not_call_them_exterior(floor_with_ext_door):
    floor_with_ext_door.relations.clear()
    with pytest.raises(ArchicadDataError) as exc:
        egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", stair_zone_keywords=[])
    msg = str(exc.value)
    assert "Candidate exterior doors" not in msg
    assert all(i in msg for i in ("D-101", "D-S1", "D-EXT-1"))


@pytest.mark.parametrize("kw", [{"exit_doors": ["D-EXT-1"]}, {"exit_door_keywords": ["Exterior"]}])
def test_designated_door_without_zone_relation_is_still_an_exit(floor_with_ext_door, kw):
    del floor_with_ext_door.relations[D_EXT]
    out = egress.check_walking_distance_impl(floor_with_ext_door, 1, "1F", **kw)
    assert 6.8 < walked(out, "101 辦公室")["max_walking_m"] < 9.5
    assert out["doors_without_zone_relation"] == [] and out["undesignated_exterior_doors"] == []
    assert any(e["kind"] == "door" and e["door"] == D_EXT for e in out["exits"])


def test_passage_at_a_listed_unrelated_door_opens_the_way():
    out = egress.check_walking_distance_impl(two_rooms(), 1, "1F")
    d = out["doors_without_zone_relation"][0]
    again = egress.check_walking_distance_impl(two_rooms(), 1, "1F",
                                               passages=[{"x": d["x"], "y": d["y"], "width_m": 0.9}])
    assert walked(again, "A 左室")["max_walking_m"] < walked(out, "A 左室")["max_walking_m"] - 3
