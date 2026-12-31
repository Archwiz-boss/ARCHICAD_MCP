import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import checks
from fake_archicad import FakeArchicad, g

FLOOR, WALLC = g(900), g(901)


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_property(FLOOR, "粉刷", "地坪")
    m.add_property(WALLC, "粉刷", "牆面")
    zone = lambda num, name, poly: {"numberStr": num, "name": name, "polygonOutline": poly}
    m.add_element(g(1), "Zone", 0, zone("101", "辦公室", rect(0, 0, 10, 10)), {FLOOR: "F01", WALLC: "W01, W03"})
    m.add_element(g(2), "Zone", 0, zone("102", "會議室", rect(10, 0, 15, 4)), {FLOOR: "F03", WALLC: "W-01"})
    m.add_element(g(3), "Zone", 0, zone("103", "樓梯間", rect(15, 0, 18, 4)), {FLOOR: "", WALLC: "牆漆"},
                  editable=False)
    obj = lambda x, y, lib: {"libPart": {"name": lib}, "origin": {"x": x, "y": y, "z": 3}, "dimensions": {}}
    m.add_element(g(10), "Object", 0, obj(5, 5, "偵煙探測器"), eid="SD1")
    m.add_element(g(11), "Object", 0, obj(0.3, 5, "偵煙探測器"), eid="SD2")
    m.add_element(g(12), "Object", 0, obj(12, 2, "偵煙探測器"), eid="SD3")
    m.add_element(g(13), "Object", 0, obj(30, 30, "偵煙探測器"), eid="SD4")
    m.add_element(g(14), "Object", 0, obj(12.5, 2.5, "方形出風口"), eid="AO1")
    wall = lambda h: {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 10, "y": 0},
                      "height": h, "begThickness": 0.15}
    m.add_element(g(20), "Wall", 0, wall(7.0), eid="TYPE-A")
    m.add_element(g(21), "Wall", 0, wall(7.5), eid="TYPE-F")
    m.add_element(g(22), "Wall", 0, wall(3.0), eid="TYPE-A")
    m.add_element(g(23), "Wall", 0, wall(8.0), eid="TYPE-B")
    part = lambda w: {"elementId": {"guid": w}}
    zr = lambda *ws: {"zoneRelations": {"wallParts": [part(w) for w in ws]}}
    m.relations.update({g(1): zr(g(20), g(21)), g(2): zr(g(23)), g(3): zr(g(23))})
    return m


def test_detectors(model):
    out = checks.check_detectors_by_zone_impl(model, 1, "1F", coverage_area_m2=60)
    z = {r["zone"]: r for r in out["zones"]}
    assert z["101 辦公室"]["detectors"] == 2 and z["101 辦公室"]["required_by_area"] == 2
    assert [f["detector"] for f in z["101 辦公室"]["flags"]] == ["SD2"]
    assert z["102 會議室"]["flags"][0]["flag"].startswith("closer than 1.5 m to an air outlet")
    assert z["103 樓梯間"]["short_by"] == 1
    assert out["detectors_outside_zones"] == ["SD4"] and out["status"].startswith("pending")
    with pytest.raises(ArchicadDataError):
        checks.check_detectors_by_zone_impl(model, 1, "1F", coverage_area_m2=0)


def test_tall_walls(model):
    out = checks.find_tall_walls_impl(model, 1, "1F", wall_keywords=["TYPE"], exclude_zone_keywords=["樓梯"])
    listed = out["walls"] + out["walls_only_excluded_zones"]
    assert sorted(w["id"] for w in listed) == ["TYPE-A", "TYPE-B", "TYPE-F"]
    assert out["filtered_out"] == 0 and out["zones"] == ["101 辦公室", "102 會議室"]
    assert out["removed_zones"] == ["103 樓梯間"]
    out = checks.find_tall_walls_impl(model, 1, "1F", min_height_m=7.2)
    assert {w["id"] for w in out["walls"]} == {"TYPE-F", "TYPE-B"}


def test_finish_codes(model):
    out = checks.check_finish_codes_impl(model, 1, ["粉刷/地坪", "粉刷/牆面"])
    assert out["by_prefix"]["F"]["gaps"] == ["F02"]
    assert out["by_prefix"]["W"]["zones_per_code"] == {"W01": 2, "W03": 1}
    assert out["malformed"][0]["code"] == "牆漆" and out["missing"][0]["zone"] == "103 樓梯間"


def test_finish_remap(model):
    args = (model, 1, ["粉刷/地坪", "粉刷/牆面"], {"F03": "F02", "W01": "W02"})
    p = checks.preview_finish_code_remap_impl(*args)
    assert {(r["zone"], r["new"]) for r in p["plan"]} == {("101 辦公室", "W02, W03"), ("102 會議室", "F02")}
    assert not p["dry_run_failures"] and not model.writes
    out = checks.apply_finish_code_remap_impl(*args[:2], p["plan_token"])
    assert out["success"] and model.elements[g(2)]["props"][FLOOR] == "F02"
    model.silently_drop_writes = True
    args2 = (model, 1, ["粉刷/地坪"], {"F01": "F09"})
    p = checks.preview_finish_code_remap_impl(*args2)
    out = checks.apply_finish_code_remap_impl(*args2[:2], p["plan_token"])
    assert not out["success"] and out["read_back_mismatch"]


def test_model_summary(model):
    out = checks.get_model_summary_impl(model, 1)
    assert out["element_count"] == len(model.elements)


@pytest.mark.parametrize("value, codes", [
    ("W01+W02", ["W01", "W02"]),
    (" W01 + W02 +", ["W01", "W02"]),
    ("W 12", ["W 12"]),
    ("W\u300012+F 01", ["W\u300012", "F 01"]),
    ("W01 W02", ["W01", "W02"]),
    ("W 12 W 13, F01/F02;C01、C02，B01", ["W 12", "W 13", "F01", "F02", "C01", "C02", "B01"]),
    ("W 12A", ["W", "12A"]),
    ("", []),
    (None, []),
])
def test_split_codes(value, codes):
    assert checks.split_codes(value) == codes


def test_finish_codes_joined_by_plus_or_written_with_a_space(model):
    model.elements[g(1)]["props"][WALLC] = "W01+W02"
    model.elements[g(2)]["props"][WALLC] = "W 04"
    out = checks.check_finish_codes_impl(model, 1, ["粉刷/牆面"])
    assert out["by_prefix"]["W"]["codes"] == ["W01", "W02", "W04"] and out["by_prefix"]["W"]["gaps"] == ["W03"]
    assert [m["code"] for m in out["malformed"]] == ["牆漆"]


@pytest.mark.parametrize("old, mapping, new", [
    ("W01+W02", {"W02": "W09"}, "W01+W09"),
    ("W01 + W02", {"W01": "W09"}, "W09 + W02"),
    ("W05+W04", {"W04": "W03", "W05": "W04"}, "W04+W03"),
    ("W01+W02", {"W01": "W02", "W02": "W01"}, "W02+W01"),
    ("W 12+W12, W-12", {"W 12": "W11"}, "W11+W12, W-12"),
    ("W 12+W 1", {"W 1": "W02"}, "W 12+W02"),
    ("W01、W02;W03", {"W02": "W08"}, "W01、W08;W03"),
    # Chain, swap, reverse order and a repeated code: every code is looked up once, in the original value.
    ("F03, F02", {"F03": "F02", "F02": "F01"}, "F02, F01"),
    ("F02, F03", {"F03": "F02", "F02": "F01"}, "F01, F02"),
    ("F03, F02", {"F02": "F01", "F03": "F02"}, "F02, F01"),
    ("W01/W02", {"W01": "W02", "W02": "W01"}, "W02/W01"),
    ("F03+F03, F02", {"F03": "F02", "F02": "F01"}, "F02+F02, F01"),
    # Every separator stays; codes outside the mapping and codes that only contain a mapped one are not touched.
    ("F03+F02,F03;F02/F03、F02，F03 F02", {"F03": "F02", "F02": "F01"}, "F02+F01,F02;F01/F02、F01，F02 F01"),
    ("F0, F03, F03A, F030, AF03", {"F03": "F02"}, "F0, F02, F03A, F030, AF03"),
])
def test_finish_remap_keeps_separators_and_renames_each_code_once(model, old, mapping, new):
    model.elements[g(1)]["props"][WALLC] = old
    model.elements[g(2)]["props"][WALLC] = ""
    p = checks.preview_finish_code_remap_impl(model, 1, ["粉刷/牆面"], mapping)
    assert [(r["old"], r["new"]) for r in p["plan"]] == [(old, new)]
    out = checks.apply_finish_code_remap_impl(model, 1, p["plan_token"])
    assert out["success"] and model.elements[g(1)]["props"][WALLC] == new
