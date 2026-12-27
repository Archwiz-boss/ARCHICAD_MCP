import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import greenmaterial as gm
from fake_archicad import FakeArchicad, g


@pytest.fixture
def model():
    m = FakeArchicad()
    pids = {}
    for n, name in enumerate(gm.schema_names()):
        pids[name] = g(1000 + n)
        m.add_property(pids[name], "綠建材", name)
    m.pids = pids
    P = lambda k: pids[gm.PREFIX + k]
    full = {P("Certified"): "true", P("Mat1_Name"): "纖維水泥板", P("Mat1_CertNo"): "GBM0000001",
            P("Mat1_Category"): "健康", P("Mat1_ValidUntil"): "113/01/01 ~ 116/12/31",
            P("Mat2_Name"): "塗料", P("Mat2_CertNo"): "GBM0000002", P("Mat2_Category"): "健康",
            P("Mat2_ValidUntil"): "2025-06-30"}
    m.add_element(g(1), "Wall", 0, {}, full)
    m.add_element(g(2), "Wall", 0, {}, {P("Mat1_CertNo"): "GBM0000001", P("Mat1_ValidUntil"): "不明"})
    m.add_element(g(3), "Wall", 0, {}, {P("Certified"): "false"})
    for e in m.elements.values():  # not filled in: undefined, which is not the same as not available
        e["props"] = dict.fromkeys(pids.values()) | e["props"]
    m.add_element(g(4), "Wall", 0, {}, {}, editable=False)
    return m


def test_parse_dates():
    assert gm.parse_valid_until("115/07/09 ~ 119/07/08").isoformat() == "2030-07-08"
    assert gm.parse_valid_until("2027-1-5").isoformat() == "2027-01-05"
    assert gm.parse_valid_until("不明") is None and gm.parse_valid_until(None) is None
    assert len(gm.schema_names()) == 64


def test_schema_check(model):
    out = gm.check_green_material_schema_impl(model, 1)
    assert out["complete"] and out["groups"] == ["綠建材"]
    model.properties = model.properties[:10]
    assert gm.check_green_material_schema_impl(model, 1)["present"] == 10


def test_info(model):
    out = gm.get_green_material_info_impl(model, 1, element_type="Wall", as_of="2026-12-21")
    assert out["expired"] == ["GBM0000002"] and out["unparsed_validity"] == []
    c = {x["cert_no"]: x for x in out["certificates"]}
    assert c["GBM0000001"]["elements"] == 2  # licence state from the first element seen
    assert out["with_data"] == 2 and out["without_data"] == 1 and out["properties_unavailable"] == 1


def test_write_blocks_expired(model):
    slots = {"Mat1": {"Name": "新板材", "CertNo": "GBM0000009", "ValidUntil": "2024-01-01", "TVOC": 0.01}}
    p = gm.preview_green_material_write_impl(model, 1, [g(3), g(4)], certified=True, slots=slots, as_of="2026-12-21")
    assert p["expired_licences"][0]["cert_no"] == "GBM0000009" and p["skipped_not_editable"] == [g(4)]
    assert p["writes"] == 5 and not model.writes
    with pytest.raises(ArchicadDataError, match="Expired"):
        gm.apply_green_material_write_impl(model, 1, [g(3), g(4)], p["plan_token"], certified=True, slots=slots,
                                           as_of="2026-12-21")
    out = gm.apply_green_material_write_impl(model, 1, [g(3), g(4)], p["plan_token"], certified=True, slots=slots,
                                             as_of="2026-12-21", allow_expired=True)
    assert out["success"] and out["written_with_expired_licence"]
    assert model.elements[g(3)]["props"][model.pids["GreenMaterial_Mat1_TVOC"]] == "0.01"


def test_write_validation(model):
    with pytest.raises(ArchicadDataError, match="not in slot"):
        gm.preview_green_material_write_impl(model, 1, [g(3)], slots={"Mat3": {"TVOC": 1}})
    with pytest.raises(ArchicadDataError, match="Unknown slot"):
        gm.preview_green_material_write_impl(model, 1, [g(3)], slots={"Mat7": {"Name": "x"}})
    with pytest.raises(ArchicadDataError, match="Nothing"):
        gm.preview_green_material_write_impl(model, 1, [g(3)])
