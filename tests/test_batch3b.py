import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import library
from fake_archicad import FakeArchicad, g


@pytest.fixture
def model():
    m = FakeArchicad()
    lib = lambda n: {"libPart": {"name": n}}
    m.add_element(g(1), "Object", 0, lib("Chair 01"))
    m.add_element(g(2), "Object", 0, lib("Chair 01"), hotlink=g(99))
    m.add_element(g(3), "Door", 0, lib("Door Single"))
    m.add_element(g(4), "Window", 0, lib("Window Casement"))
    m.unused_libparts = [{"guid": "x", "index": 3, "documentName": "Chair 02", "fileName": "Chair 02.gsm",
                          "typeId": "Object", "isPlaceable": True}]
    m.unused_attrs = [{"type": "layer", "attributeCount": 10, "usedCount": 8, "archicadUsedCount": 8,
                       "unusedAttributes": [{"attributeId": {"guid": "a"}, "index": 5, "name": "OLD"},
                                            {"attributeId": {"guid": "b"}, "index": 6, "name": "TMP"}]}]
    m.attributes = {"BuildingMaterial": [{"attributeId": {"guid": g(50)}, "index": 1, "name": "混凝土"},
                                         {"attributeId": {"guid": g(51)}, "index": 2, "name": "磚"}],
                    "Surface": [{"attributeId": {"guid": g(60)}, "index": 7, "name": "灰色混凝土"}]}
    m.materials = [{"attributeId": {"guid": g(50)}, "index": 1, "name": "混凝土", "cutSurfaceIndex": 7,
                    "connPriority": 900, "thermalConductivity": 2.1}]
    m.mep_tables = {"Piping": {"tables": [{"guid": "t1", "name": "PVC", "isEditable": True, "rows": [
        {"index": 0, "referenceId": 1, "diameter": 0.05}, {"index": 1, "referenceId": 2, "diameter": 0.05},
        {"index": 2, "referenceId": 3, "diameter": 0.1, "isValid": False}]}]}}
    return m


def test_library_usage(model):
    out = library.get_library_part_usage_impl(model, 1)
    assert out["placed"][0] == {"libpart": "Chair 01", "count": 2, "by_type": {"Object": 2}, "in_hotlinks": 1}
    assert out["unused"][0]["name"] == "Chair 02" and out["unused_list_complete"]
    assert library.get_library_part_usage_impl(model, 1, keyword="door")["placed_libpart_count"] == 1


def test_unused_attributes(model):
    out = library.get_unused_attributes_impl(model, 1, ["layer"])
    assert out["attribute_types"][0]["unused_count"] == 2
    with pytest.raises(ArchicadDataError):
        library.get_unused_attributes_impl(model, 1, ["layers"])


def test_building_materials(model):
    out = library.list_building_materials_impl(model, 1)
    assert out["count"] == 1 and out["unreadable"] == 1
    assert out["building_materials"][0]["cut_surface"] == "灰色混凝土"


def test_mep_tables(model):
    out = library.get_mep_preference_tables_impl(model, 1, "Piping")
    t = out["tables"][0]
    assert t["diameters_mm"] == [50.0, 50.0, 100.0] and t["duplicate_diameters_mm"] == [50.0]
    assert t["invalid_rows"] == [2]
    with pytest.raises(ArchicadDataError):
        library.get_mep_preference_tables_impl(model, 1, "Gas")
