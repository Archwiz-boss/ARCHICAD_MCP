import pytest

from archicad_study_mcp.floors import parse_floor, sort_names


@pytest.mark.parametrize("name,building,category,value", [
    ("B1F", None, "basement", -1), ("B01F", None, "basement", -1), ("B1", None, "basement", -1),
    ("1F", None, "above", 1), ("01F", None, "above", 1), ("1樓", None, "above", 1), ("10F", None, "above", 10),
    ("2MF", None, "above", 2.5), ("R1F", None, "roof", 1), ("FN", None, "foundation", 0),
    ("B-1F", "B", "above", 1), ("R-1F", "R", "above", 1), ("B-B1F", "B", "basement", -1),
    ("A-RF", "A", "roof", 10000), ("A-2MF", "A", "above", 2.5), ("工作層", None, "unresolved", None),
])
def test_parse_table(name, building, category, value):
    p = parse_floor(name)
    assert (p.building, p.category, p.value) == (building, category, value)


def test_sort_order_numeric_and_categories():
    names = ["RF", "10F", "2F", "B1F", "B5F", "1F", "R1F", "R2F", "FN", "BS", "2MF", "3F", "9F", "工作層"]
    assert [p.original for p in sort_names(names)] == [
        "FN", "BS", "B5F", "B1F", "1F", "2F", "2MF", "3F", "9F", "10F", "R1F", "R2F", "RF", "工作層"]


def test_multi_building_floor_first():
    names = ["B-1F", "A-B1F", "A-1F", "B-B2F", "A-B2F", "B-B1F"]
    assert [p.original for p in sort_names(names)] == ["A-B2F", "B-B2F", "A-B1F", "B-B1F", "A-1F", "B-1F"]


@pytest.mark.parametrize("name,normalized", [
    ("地下一層", "B1F"), ("地下二樓", "B2F"), ("屋突一層", "R1F"), ("十一層", "11F"), ("二十三層", "23F"),
    ("屋頂", "RF"), ("3FL", "3F"), ("FL3", "3F"), ("R2", "R2F"),
])
def test_preprocess(name, normalized):
    assert parse_floor(name).normalized == normalized


def test_preprocess_boundaries():
    assert parse_floor("屋頂詳圖").category == "unresolved"
    assert parse_floor("R-1F").category == "above"  # building prefix, not roof
    assert parse_floor("11F").value == 11
    assert parse_floor("5").category == "unresolved"  # bare numbers stay unresolved
