"""Natural smoke exhaust factors by operation type (domain/exterior-openings-review-archicad.md, 主人的決定 A).

One 10 x 4 m zone (40 m²) with its top at 3.0 m, band 0.8 m (2.2-3.0). Every window has sill 1.5 and height 1.2
(1.5-2.7), so 0.5 m of it is in the band: band area = 0.5 x width."""

import copy

import pytest

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import operation
from archicad_study_mcp.tools import review
from fake_archicad import FakeArchicad, g

TOP, KIND, SYSTEM = g(9302), g(9303), g(9400)
ZONE, WALL = g(10), g(1)
# name: (GUID number, library part, width)
WINDOWS = {"C": (20, "平開窗 90", 2.0), "S": (21, "橫拉窗", 1.6), "A": (22, "上懸窗", 1.0),
           "L": (23, "百葉窗", 1.2), "F": (24, "固定窗", 3.0)}
EFFECTIVE = {"C": 1.0, "S": 0.4, "A": 0.5, "L": 0.3, "F": 0.0}  # 2.2 in all
FACTOR = {"C": 1.0, "S": 0.5, "A": 1.0, "L": 0.5, "F": 0.0}


def rect(x, y, w, h):
    return [{"x": x, "y": y}, {"x": x + w, "y": y}, {"x": x + w, "y": y + h}, {"x": x, "y": y + h}]


def add_opening(m, n, lib, width, eid, etype="Window", floor=0, sill=1.5, height=1.2, props=None, hotlink=None,
                zone=ZONE):
    details = {"width": width, "height": height, "libPart": {"name": lib}, "ownerElementId": {"guid": WALL}}
    if sill is not None:
        details["sillHeight"] = sill
    m.add_element(g(n), etype, floor, details, props, eid=eid, hotlink=hotlink)
    m.relations[g(n)] = {"openingRelations": {"fromRoom": {"guid": zone}} if zone else {}}


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.0)
    m.add_property(TOP, "General", "Top elevation to home story", builtin="General_TopElevationToHomeStory")
    m.add_property(KIND, "窗", "開啟方式")
    m.add_element(WALL, "Wall", 0, {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0},
                                    "endCoordinate": {"x": 10, "y": 0}, "height": 3.0, "bottomOffset": 0.0})
    m.add_element(ZONE, "Zone", 0, {"name": "居室", "numberStr": "101", "polygonOutline": rect(0, 0, 10, 4),
                                    "height": 3.0, "bottomOffset": 0.0}, {TOP: "3.0"})
    m.relations[ZONE] = {"zoneRelations": {"wallParts": [{"elementId": {"guid": WALL}, "begDistance": 0,
                                                          "endDistance": 10}]}}
    for eid, (n, lib, width) in WINDOWS.items():
        add_opening(m, n, lib, width, eid)
    return m


def run(m, band=0.8, **kwargs):
    return review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=band, **kwargs)


def factors_on(m, **kwargs):
    out = run(m, apply_operation_factors=True, **kwargs)
    zone = out["zones"][0]
    return out, zone, {o["id"]: o for o in zone["openings"]}


def add_unknowns(m):
    add_opening(m, 30, "Door 28", 1.0, "DOOR", etype="Door", sill=0.0, height=2.1 + 0.4)  # 0-2.5: 0.3 in the band
    add_opening(m, 31, "Window 27", 1.0, "PLAIN")


def test_all_types_known_by_name(model):
    out, zone, rows = factors_on(model, required_effective_ratio=0.02)
    for eid, row in rows.items():
        assert row["factor"] == FACTOR[eid] and row["factor_basis"] == "libpart_name"
        assert row["effective_area_m2"] == pytest.approx(EFFECTIVE[eid])
        assert row["band_area_m2"] == pytest.approx(0.5 * WINDOWS[eid][2]) and row["unknown_reason"] is None
    assert rows["S"]["operation_type"] == "sliding" and rows["S"]["matched"] == ["橫拉"]
    assert rows["A"]["operation_type_label"] == "推射／上懸／外推窗"
    assert zone["band_area_m2"] == pytest.approx(4.4)
    assert zone["effective_area_m2"] == pytest.approx(2.2) == zone["effective_area_known_part_m2"]
    assert zone["effective_area_is_complete"] is True and zone["effective_area_missing_because"] == []
    assert zone["effective_ratio"] == pytest.approx(2.2 / 40) and zone["effective_below_required"] is False
    assert zone["unknown_openings_count"] == 0 and zone["unknown_openings"] == []
    assert factors_on(model, required_effective_ratio=0.1)[1]["effective_below_required"] is True
    assert out["status"].startswith("pending")
    info = out["smoke_exhaust_factors"]
    assert {f["type"]: (f["factor"], f["source"].split(" (")[0]) for f in info["factors"]} == {
        k: (v, "owner default") for k, v in
        {"casement": 1.0, "sliding": 0.5, "awning": 1.0, "louver": 0.5, "fixed": 0.0}.items()}
    assert info["openings_by_type"] == {"awning": 1, "casement": 1, "fixed": 1, "louver": 1, "sliding": 1}
    text = " ".join(info["reminders"])
    for word in ("not law", "assumption", "nominal width × height", "pending"):
        assert word in text


def test_unknown_leaves_the_zone_empty_and_marks_the_known_part(model):
    add_unknowns(model)
    out, zone, rows = factors_on(model, required_effective_ratio=0.02)
    for eid in ("DOOR", "PLAIN"):
        assert rows[eid]["factor"] is None and rows[eid]["effective_area_m2"] is None
        assert rows[eid]["operation_type"] is None
    assert "door" in rows["DOOR"]["unknown_reason"] and "no word" in rows["PLAIN"]["unknown_reason"]
    assert rows["DOOR"]["band_area_m2"] == pytest.approx(0.3)
    assert zone["band_area_m2"] == pytest.approx(4.4 + 0.3 + 0.5)
    assert zone["effective_area_m2"] is None and zone["effective_ratio"] is None
    assert zone["effective_below_required"] is None and zone["effective_area_is_complete"] is False
    assert zone["effective_area_known_part_m2"] == pytest.approx(2.2)
    assert zone["unknown_openings_count"] == 2
    assert [u["id"] for u in zone["unknown_openings"]] == ["PLAIN", "DOOR"]
    assert any("only a part" in w for w in zone["warnings"])
    assert out["smoke_exhaust_factors"]["openings_by_type"]["unknown"] == 2


def test_nothing_known_is_not_zero(model):
    for n, _, _ in WINDOWS.values():
        model.elements[g(n)]["details"]["libPart"]["name"] = "Window"
    zone = factors_on(model)[1]
    assert zone["effective_area_m2"] is None and zone["effective_area_known_part_m2"] is None
    assert zone["unknown_openings_count"] == 5


def test_unknown_door_outside_band_does_not_block_effective_area(model):
    add_opening(model, 30, "推開門", 1.0, "DOOR", etype="Door", sill=0.0, height=2.1)
    out, zone, rows = factors_on(model, required_effective_ratio=0.02)
    door = rows["DOOR"]
    assert door["band_area_m2"] == 0 and door["effective_area_m2"] == 0
    assert door["operation_type"] is None and door["factor"] is None
    assert zone["unknown_openings_count"] == 1 and zone["unknown_openings_affecting_effective_area_count"] == 0
    assert zone["unknown_openings"][0]["id"] == "DOOR"
    assert "outside the height band" in zone["unknown_openings"][0]["reason"]
    assert zone["effective_area_m2"] == pytest.approx(2.2)
    assert zone["effective_ratio"] == pytest.approx(2.2 / 40)
    assert zone["effective_below_required"] is False
    assert zone["effective_area_is_complete"] is True and zone["effective_area_missing_because"] == []
    assert any("assumption" in r and "move down" in r for r in out["smoke_exhaust_factors"]["reminders"])


@pytest.mark.parametrize("height", [2.200000000000001, None])
def test_unknown_opening_with_nonzero_or_missing_band_still_blocks_total(model, height):
    add_opening(model, 30, "Window", 1.0, "UNKNOWN", sill=0.0, height=height)
    add_opening(model, 31, "Window", 1.0, "OUTSIDE", sill=0.0, height=2.1)
    _, zone, rows = factors_on(model, required_effective_ratio=0.02)
    band = rows["UNKNOWN"]["band_area_m2"]
    if height is None:
        assert band is None
    else:
        assert 0 < band < 1e-12
    assert rows["UNKNOWN"]["effective_area_m2"] is None
    assert zone["unknown_openings_count"] == 2 and zone["unknown_openings_affecting_effective_area_count"] == 1
    assert zone["effective_area_m2"] is None and zone["effective_below_required"] is None


def test_zone_without_openings_has_zero(model):
    for n, _, _ in WINDOWS.values():
        del model.elements[g(n)]
    zone = factors_on(model)[1]
    assert zone["effective_area_m2"] == 0 and zone["effective_area_is_complete"] is True


DEFAULTS = {k: v[1] for k, v in operation.TYPES.items()}


@pytest.mark.parametrize("name, kind", [
    ("Casement Window 27", "casement"), ("Pivot window", "casement"), ("Tilt and turn window", "casement"),
    ("SLIDING_WINDOW", "sliding"), ("Double-hung Window", "sliding"), ("Awning Window", "awning"),
    ("Hopper window", "awning"), ("Projected Window", "awning"), ("Louvered window", "louver"),
    ("Window Louvres", "louver"), ("Picture Window", "fixed"), ("Fixed Window", "fixed"),
    ("平開窗", "casement"), ("雙側開窗", "casement"), ("樞軸窗", "casement"), ("內倒內開窗", "casement"),
    ("推開窗", "casement"), ("推射窗", "awning"), ("推開", "casement"), ("推射", "awning"),
    ("不鏽鋼平開窗", "casement"), ("橫拉窗", "sliding"), ("推拉窗", "sliding"), ("上下拉窗", "sliding"),
    ("鋁門窗-橫拉窗", "sliding"), ("上懸窗", "awning"), ("下懸窗", "awning"), ("外推窗", "awning"),
    ("百葉窗", "louver"), ("固定窗", "fixed"), ("固定式窗", "fixed"), ("固定扇", "fixed"), ("固定玻璃窗", "fixed"),
    ("景觀窗", "fixed"), ("景觀固定窗", "fixed"), ("鋁窗-固定-80x120", "fixed"), ("固定", "fixed"),
    ("橫拉百葉窗", "sliding+louver"), ("上懸平開窗", "casement+awning"),
])
def test_names_that_tell_the_type(name, kind):
    t = operation.from_text(name, DEFAULTS)
    assert t.kind == kind and t.factor == DEFAULTS[kind.split("+")[0]] and t.matched


@pytest.mark.parametrize("name", [
    None, "", "Window", "窗 27", "單開窗",
    "推開門", "不可推開", "非推射", "推開把手", "推射窗把手",
    # combined, folding, door-like
    "橫拉固定組合窗", "組合窗", "折疊窗", "摺疊窗", "折合窗", "橫拉門", "落地門", "Sliding Door", "French doors",
    "Folding window", "Bi-fold window", "Bifold casement", "Accordion window", "Combination window",
    "Tilt and slide window",
    # two types with different factors
    "橫拉固定窗", "固定百葉", "外推拉窗", "Sliding window with fixed panel", "Casement / fixed",
    # 固定 or 景觀 about something else than the sash
    "固定式紗窗", "固定紗窗推射窗", "固定片", "鋁窗固定框", "固定窗台推射窗", "固定窗紗", "固定式防盜格柵窗",
    "固定 紗窗", "非固定窗", "景觀陽台窗",
    # a screen, a blind or an accessory, not the sash
    "橫拉紗窗", "推射窗附橫拉紗窗", "附百葉窗", "百葉簾固定窗", "中空百葉窗", "上下拉簾窗", "陽台外推窗",
    "外推陽台窗", "水平開啟窗", "兩側開口窗", "上懸掛軌道窗", "Window with fixed light", "Window with awning",
    "Sliding screen window", "Window fixed shutter", "Projected sill window", "Picture frame window",
    "Non-fixed window",
    # hinge side, which the table does not list
    "Top-hung window", "Side hung window", "Bottom hung window",
    # parts of longer words
    "Prefixed unit", "Chung window", "Hungarian window", "Projection window", "Tilted window",
])
def test_names_that_do_not_tell_the_type(name):
    t = operation.from_text(name, DEFAULTS)
    assert t.kind is None and t.factor is None and t.reason


def test_factor_override(model):
    out, zone, rows = factors_on(model, operation_factors={"sliding": 0.6, "fixed": 0})
    assert rows["S"]["factor"] == 0.6 and rows["S"]["effective_area_m2"] == pytest.approx(0.48)
    assert zone["effective_area_m2"] == pytest.approx(2.28)
    used = {f["type"]: (f["factor"], f["source"]) for f in out["smoke_exhaust_factors"]["factors"]}
    assert used["sliding"] == (0.6, "given in this call") and used["fixed"] == (0.0, "given in this call")
    assert used["casement"][1].startswith("owner default")
    assert out["parameters"]["operation_factors"] == {"sliding": 0.6, "fixed": 0}
    # once two types no longer share a factor, a name that holds both is no longer clear
    model.elements[g(21)]["details"]["libPart"]["name"] = "橫拉百葉窗"
    assert factors_on(model)[2]["S"]["factor"] == 0.5
    assert factors_on(model, operation_factors={"sliding": 0.6})[2]["S"]["factor"] is None


@pytest.mark.parametrize("factors", [{"sliding": 1.5}, {"sliding": -0.1}, {"sliding": True},
                                     {"sliding": float("nan")}, {"sliding": "0.5"}, {"folding": 0.5}])
def test_factor_override_is_checked(model, factors):
    with pytest.raises(ac.ArchicadDataError):
        factors_on(model, operation_factors=factors)


def test_designation_by_id_and_guid_wins_over_the_name(model):
    add_unknowns(model)
    out, zone, rows = factors_on(model, opening_types={"DOOR": "casement", g(31).lower(): "fixed", "S": "awning"})
    assert rows["DOOR"]["factor"] == 1.0 and rows["DOOR"]["effective_area_m2"] == pytest.approx(0.3)
    assert rows["DOOR"]["factor_basis"] == "designated" and rows["DOOR"]["matched"] == ["DOOR"]
    assert rows["PLAIN"]["factor"] == 0.0 and rows["PLAIN"]["effective_area_m2"] == 0
    assert rows["S"]["factor"] == 1.0  # the name says sliding, the user says otherwise
    assert zone["effective_area_m2"] == pytest.approx(1.0 + 0.8 + 0.5 + 0.3 + 0 + 0.3 + 0)
    assert out["smoke_exhaust_factors"]["designations_not_used"] == []


def test_designation_refusals(model):
    add_opening(model, 40, "Window", 1.0, "DUP")
    add_opening(model, 41, "Window", 1.0, "DUP")
    add_opening(model, 42, "Window", 1.0, "UPSTAIRS", floor=1)
    with pytest.raises(ac.ArchicadDataError) as e:
        factors_on(model, opening_types={"DUP": "sliding"})
    assert g(40) in str(e.value) and g(41) in str(e.value)
    for key in ("NO-SUCH", "UPSTAIRS", ""):
        with pytest.raises(ac.ArchicadDataError, match="no door or window of this story"):
            factors_on(model, opening_types={key: "sliding"})
    with pytest.raises(ac.ArchicadDataError, match="two different types"):
        factors_on(model, opening_types={"C": "sliding", g(20): "fixed"})
    with pytest.raises(ac.ArchicadDataError, match="Unknown operation type"):
        factors_on(model, opening_types={"C": "folding"})


def test_designation_of_an_opening_outside_the_listed_zones(model):
    add_opening(model, 40, "Window", 1.0, "NOZONE", zone=None)
    info = factors_on(model, opening_types={"NOZONE": "sliding"})[0]["smoke_exhaust_factors"]
    assert [d["key"] for d in info["designations_not_used"]] == ["NOZONE"]


def set_values(model, values):
    """values: {window id: property value; "-" leaves the property unavailable}."""
    for eid, (n, _, _) in WINDOWS.items():
        if values.get(eid, "") != "-":
            model.elements[g(n)]["props"][KIND] = values.get(eid, "")


def test_property_values_with_the_users_table(model):
    set_values(model, {"C": "甲", "S": "乙 ", "A": "丙", "L": "", "F": "甲"})
    table = {"甲": "casement", "乙": "fixed"}
    out, zone, rows = factors_on(model, type_property="窗/開啟方式", type_value_map=table)
    assert rows["C"]["factor"] == 1.0 and rows["C"]["factor_basis"] == "property" and rows["C"]["basis_value"] == "甲"
    assert rows["S"]["factor"] == 0.0 and rows["F"]["factor"] == 1.0  # the property wins over the name 固定窗
    assert rows["A"]["factor"] is None and "not in type_value_map" in rows["A"]["unknown_reason"]  # no fall back
    assert rows["L"]["factor"] == 0.5 and rows["L"]["factor_basis"] == "libpart_name"  # empty: the name
    assert zone["effective_area_m2"] is None
    assert out["parameters"]["type_value_map"] == table


def test_property_values_by_the_words_of_the_method(model):
    set_values(model, {"C": "折疊", "S": "固定", "A": "-", "L": "推拉窗", "F": "橫拉固定"})
    rows = factors_on(model, type_property="窗/開啟方式")[2]
    assert rows["C"]["factor"] is None  # the name says casement, the property says folding
    assert rows["S"]["factor"] == 0.0 and rows["L"]["factor"] == 0.5 and rows["F"]["factor"] is None
    assert rows["A"]["factor"] is None and "could not be read" in rows["A"]["unknown_reason"]  # not available


def test_property_read_error_is_unknown(model):
    set_values(model, {})
    model.read_errors.add((g(20), KIND))
    rows = factors_on(model, type_property="窗/開啟方式")[2]
    assert rows["C"]["factor"] is None and "could not be read" in rows["C"]["unknown_reason"]
    assert rows["S"]["factor"] == 0.5 and rows["S"]["factor_basis"] == "libpart_name"


def test_a_door_stays_unknown_with_a_property(model):
    set_values(model, {})
    add_opening(model, 30, "Sliding Door", 1.0, "DOOR", etype="Door", props={KIND: "橫拉"})
    row = factors_on(model, type_property="窗/開啟方式")[2]["DOOR"]
    assert row["factor"] is None and "door" in row["unknown_reason"]


def test_classification_values(model):
    item = lambda n, code, name, kids=(): {"classificationItem": {
        "classificationItemId": {"guid": g(n)}, "id": code, "name": name, "children": list(kids)}}
    model.classification_systems = [{"classificationSystemId": {"guid": SYSTEM}, "name": "窗類"}]
    model.classification_items = {SYSTEM: [item(9401, "W", "窗", [item(9402, "W-1", "橫拉窗"),
                                                                 item(9403, "W-2", "其他窗")])]}
    for eid, value in {"C": g(9402), "S": g(9403), "A": None, "L": "error", "F": g(9999)}.items():
        model.elements[g(WINDOWS[eid][0])]["classification"] = value
    rows = factors_on(model, type_classification_system="窗類")[2]
    assert rows["C"]["factor"] == 0.5 and rows["C"]["factor_basis"] == "classification"
    assert rows["C"]["basis_value"] == "W-1 橫拉窗"
    assert rows["S"]["factor"] is None and rows["S"]["factor_basis"] == "classification"
    assert rows["A"]["factor"] == 1.0 and rows["A"]["factor_basis"] == "libpart_name"  # unclassified: the name
    assert rows["L"]["factor"] is None and rows["F"]["factor"] is None
    mapped = factors_on(model, type_classification_system="窗類", type_value_map={"w-2": "casement"})[2]
    assert mapped["S"]["factor"] == 1.0 and mapped["C"]["factor"] is None
    clash = factors_on(model, type_classification_system="窗類",
                       type_value_map={"W-1": "casement", "橫拉窗": "sliding"})[2]
    assert clash["C"]["factor"] is None
    with pytest.raises(ac.ArchicadDataError, match="not found"):
        factors_on(model, type_classification_system="沒有")


def test_opening_of_another_story_is_not_counted(model):
    add_opening(model, 40, "橫拉窗", 4.0, "UP", floor=1, sill=0.0)
    out, zone, rows = factors_on(model)
    assert "UP" not in rows and zone["effective_area_m2"] == pytest.approx(2.2)
    assert [o["id"] for o in out["other_story_openings"]["openings"]] == ["UP"]


def test_hotlinked_openings(model):
    add_opening(model, 40, "橫拉窗", 1.0, "HL", hotlink=g(800))
    add_opening(model, 41, "橫拉窗", 1.0, "HL", hotlink=g(801))
    assert factors_on(model)[1]["effective_area_m2"] == pytest.approx(2.2 + 0.25 + 0.25)
    with pytest.raises(ac.ArchicadDataError, match="give the GUID"):
        factors_on(model, opening_types={"HL": "fixed"})
    assert factors_on(model, opening_types={g(40): "fixed"})[1]["effective_area_m2"] == pytest.approx(2.45)


@pytest.mark.parametrize("lacking", ["sill", "width"])
def test_unread_height_leaves_the_zone_empty_even_for_a_fixed_window(model, lacking):
    if lacking == "sill":
        del model.elements[g(24)]["details"]["sillHeight"]
    else:
        del model.elements[g(24)]["details"]["width"]
    zone, rows = factors_on(model, required_effective_ratio=0.02)[1:]
    assert rows["F"]["factor"] == 0.0 and rows["F"]["effective_area_m2"] is None
    assert zone["band_area_m2"] is None and zone["effective_area_m2"] is None
    assert zone["effective_below_required"] is None and zone["unknown_openings_count"] == 0
    assert zone["effective_area_known_part_m2"] == pytest.approx(2.2)
    assert any("no band area" in why for why in zone["effective_area_missing_because"])


def test_unread_zone_top(model):
    del model.elements[ZONE]["props"][TOP]
    zone, rows = factors_on(model)[1:]
    assert all(r["effective_area_m2"] is None and r["factor"] is not None for r in rows.values())
    assert zone["effective_area_m2"] is None and zone["effective_area_known_part_m2"] is None


ADDED_ROW = {"operation_type", "operation_type_label", "factor", "factor_basis", "matched", "basis_value",
             "unknown_reason", "effective_area_m2"}
ADDED_ZONE = {"effective_area_m2", "effective_area_is_complete", "effective_area_known_part_m2",
              "effective_area_missing_because", "effective_ratio", "unknown_openings_count", "unknown_openings",
              "unknown_openings_affecting_effective_area_count", "effective_below_required"}


def test_the_option_only_adds_fields(model):
    """The daylight ratio and every other field stay as without the option, apart from the added zone warning."""
    add_unknowns(model)
    off = run(model, required_ratio=0.125)
    on = run(model, required_ratio=0.125, apply_operation_factors=True, required_effective_ratio=0.02)
    stripped = copy.deepcopy(on)
    del stripped["smoke_exhaust_factors"]
    for key in ["apply_operation_factors", "opening_types", "type_property", "type_classification_system",
                "type_value_map", "operation_factors", "required_effective_ratio"]:
        del stripped["parameters"][key]
    for zone in stripped["zones"]:
        assert ADDED_ZONE <= zone.keys()
        for key in ADDED_ZONE:
            del zone[key]
        zone["warnings"] = [w for w in zone["warnings"] if not w.startswith("effective_area_m2")]
        for row in zone["openings"]:
            for key in ADDED_ROW:
                del row[key]
    assert stripped == off
    assert off["zones"][0]["ratio"] == pytest.approx((1.2 * 8.8 + 2.5 + 1.2) / 40)


@pytest.mark.parametrize("kwargs", [{"opening_types": {"C": "fixed"}}, {"type_property": "窗/開啟方式"},
                                    {"type_classification_system": "x"}, {"type_value_map": {}},
                                    {"operation_factors": {}}, {"required_effective_ratio": 0.02}])
def test_factor_settings_without_the_option_are_refused(model, kwargs):
    with pytest.raises(ac.ArchicadDataError, match="apply_operation_factors"):
        run(model, **kwargs)


@pytest.mark.parametrize("kwargs", [
    {"band": None}, {"type_property": "窗/開啟方式", "type_classification_system": "x"},
    {"type_value_map": {"a": "fixed"}}, {"type_property": "窗/開啟方式", "type_value_map": {}},
    {"type_property": "窗/開啟方式", "type_value_map": {"a": "fixed", "A ": "sliding"}},
    {"required_effective_ratio": 0}, {"required_effective_ratio": float("nan")},
])
def test_option_settings_are_checked(model, kwargs):
    with pytest.raises(ac.ArchicadDataError):
        run(model, apply_operation_factors=True, **kwargs)
