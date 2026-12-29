import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import dxf, layers
from fake_archicad import FakeArchicad, g


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.6)
    names = ["A-WALL", "L-PLANT 植栽", "I-FURN 家具", "A-ANNO"]
    m.attributes = {"Layer": [{"attributeId": {"guid": g(500 + i)}, "index": i + 1, "name": n} for i, n in enumerate(names)]}
    m.layers = [{"attributeId": {"guid": g(500 + i)}, "index": i + 1, "name": n, "isHidden": n == "A-ANNO",
                 "isLocked": False} for i, n in enumerate(names)]
    return m


def test_layers(model):
    assert layers.list_layers_impl(model, 1)["hidden"] == 1
    p = layers.preview_layer_visibility_impl(model, 1, hide_keywords=["植栽", "FURN"], show_keywords=["ANNO"])
    assert {(r["name"], r["hide"]) for r in p["plan"]} == {("L-PLANT 植栽", True), ("I-FURN 家具", True),
                                                          ("A-ANNO", False)}
    out = layers.apply_layer_visibility_impl(model, 1, p["plan_token"])
    assert out["success"] and layers.list_layers_impl(model, 1)["hidden"] == 2
    with pytest.raises(ArchicadDataError):
        layers.preview_layer_visibility_impl(model, 1)


def test_table_worksheet(model):
    rows = [["樓層", "面積"], ["1F", "120.5"], ["2F", ""]]
    p = layers.preview_table_worksheet_impl(model, 1, "面積表", "T-01", rows, [0.03, 0.02], 0.008)
    assert p["lines"] == 7 and p["texts"] == 5 and p["size_m"] == [0.05, 0.024]
    out = layers.apply_table_worksheet_impl(model, 1, p["plan_token"])
    assert out["success"] and out["texts_created"] == 5
    assert model.writes[-1]["CreateTexts"]["databaseId"]["guid"] == out["worksheet_database"]
    p2 = layers.preview_table_worksheet_impl(model, 1, "面積表", "T-01", rows, [0.03, 0.02], 0.008)
    assert p2["name_conflicts"]
    with pytest.raises(ArchicadDataError, match="already"):
        layers.apply_table_worksheet_impl(model, 1, p2["plan_token"])
    with pytest.raises(ArchicadDataError):
        layers.preview_table_worksheet_impl(model, 1, "x", "y", rows, [0.03], 0.008)


def table(model, **kwargs):
    rows = [["樓層", "面積"], ["1F", "120.5"]]
    p = layers.preview_table_worksheet_impl(model, 1, "面積表", "T-01", rows, [0.03, 0.02], 0.008, **kwargs)
    return p, lambda: layers.apply_table_worksheet_impl(model, 1, p["plan_token"])


@pytest.mark.parametrize("default", [{"anchor": "LeftTop", "angle": 0.0}, {"anchor": "MiddleMiddle", "angle": 1.5}],
                         ids=["left-top", "centred-and-rotated"])
def test_table_texts_stay_in_their_cells_whatever_the_text_tool_default_is(model, default):
    model.text_tool_default = default
    p, apply = table(model)
    assert p["text_anchor"] == "LeftBottom" and "LeftBottom" in p["note"]
    out = apply()
    assert out["success"] and out["misplaced_texts"] == [] and out["warnings"] == []
    made = [e["details"] for e in model.elements.values() if e["type"] == "Text"]
    assert {(d["style"]["anchor"], d["angle"]) for d in made} == {("LeftBottom", 0.0)}
    # The lower left corner of each text is in its own cell: column by x, row by y below the origin.
    cells = {d["text"]: (0 if d["position"]["x"] < 0.03 else 1, int(-d["position"]["y"] // 0.008)) for d in made}
    assert cells == {"樓層": (0, 0), "面積": (1, 0), "1F": (0, 1), "120.5": (1, 1)}


def test_table_token_covers_the_text_style(model, monkeypatch):
    _, apply = table(model)
    monkeypatch.setitem(layers.TABLE_TEXT_STYLE, "anchor", "LeftTop")
    with pytest.raises(ArchicadDataError, match="(?i)preview again"):
        apply()
    assert model.writes == []


def moved(row):
    row["details"]["position"] = {"x": row["details"]["position"]["x"], "y": row["details"]["position"]["y"] - 0.008}


@pytest.mark.parametrize("change, differs", [
    (lambda row: row["details"]["style"].update(anchor="LeftTop"), ["anchor"]),
    (moved, ["position"]),
    (lambda row: row["details"].update(angle=1.5), ["angle"]),
    (lambda row: row.pop("details"), ["anchor", "position", "angle"]),
], ids=["anchor", "position", "angle", "unreadable"])
def test_table_reports_a_text_that_reads_back_elsewhere(model, monkeypatch, change, differs):
    tapir = model.tapir

    def dispatch(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        if command == "GetDetailsOfElements":
            change(reply["detailsOfElements"][-1])
        return reply

    monkeypatch.setattr(model, "tapir", dispatch)
    out = table(model)[1]()
    assert out["success"] is False and out["texts_created"] == 4
    assert [(m["text"], m["differs"]) for m in out["misplaced_texts"]] == [("120.5", differs)]
    assert "1 texts did not read back" in out["warnings"][0] and "Check the model" in out["note"]


def test_create_columns_and_beams(model):
    cols = [{"x": 0, "y": 0, "width": 0.6, "depth": 0.8, "label": "C1"}, {"x": 6, "y": 0, "width": 0.5, "depth": 0.5,
                                                                         "round": True}]
    model.attributes["BuildingMaterial"] = [{"attributeId": {"guid": g(700)}, "index": 1, "name": "RC"}]
    p = dxf.preview_create_columns_impl(model, 1, "2F", cols, 3.6, dx_m=1.0, building_material="RC")
    assert p["plan"][0]["x"] == 1.0 and p["story"]["level_m"] == 3.6
    out = dxf.apply_create_columns_impl(model, 1, p["plan_token"])
    assert out["success"] and out["created"] == 2
    sent = model.writes[-1]["CreateColumns"]["columnsData"]
    assert sent[0]["coordinates"] == {"x": 1.0, "y": 0, "z": 3.6} and sent[0]["id"] == "C1" and sent[1]["circleBased"]
    beams = [{"start": {"x": 0, "y": 0}, "end": {"x": 6, "y": 0}}]
    p = dxf.preview_create_beams_impl(model, 1, "1F", beams, 3.6, 0.4, 0.7)
    out = dxf.apply_create_beams_impl(model, 1, p["plan_token"])
    assert out["success"] and model.writes[-1]["CreateBeams"]["beamsData"][0]["zCoordinate"] == 3.6
    # Apply takes the token only, so another level cannot be sent with it; a used token is refused.
    written = len(model.writes)
    with pytest.raises(ArchicadDataError, match="plan_token"):
        dxf.apply_create_beams_impl(model, 1, p["plan_token"])
    assert len(model.writes) == written


def test_read_dxf(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (600, 0), (600, 800), (0, 800)], close=True, dxfattribs={"layer": "S-COL"})
    msp.add_circle((6000, 0), 250, dxfattribs={"layer": "S-COL"})
    msp.add_text("C1", dxfattribs={"layer": "S-COL-TXT", "insert": (300, 1000)})
    msp.add_line((0, 0), (6000, 0), dxfattribs={"layer": "S-BEAM"})
    msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "S-BEAM"})
    path = str(tmp_path / "plan.dxf")
    doc.saveas(path)
    lay = dxf.read_dxf_layers_impl(path)
    assert lay["metres_per_unit"] == 0.001 and {l["layer"] for l in lay["layers"]} >= {"S-COL", "S-BEAM"}
    cols = dxf.read_dxf_columns_impl(path, "S-COL", text_layer="S-COL-TXT")
    c = {round(x["x"], 3): x for x in cols["columns"]}
    assert c[0.3]["width"] == 0.6 and c[0.3]["depth"] == 0.8 and c[0.3]["label"] == "C1"
    assert c[6.0]["round"] and c[6.0]["width"] == 0.5
    beams = dxf.read_dxf_beams_impl(path, "S-BEAM")
    assert beams["count"] == 1 and beams["beams"][0]["end"] == {"x": 6.0, "y": 0.0}
    with pytest.raises(ArchicadDataError):
        dxf.read_dxf_layers_impl(str(tmp_path / "plan.dwg"))
