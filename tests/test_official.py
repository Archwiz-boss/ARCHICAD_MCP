import asyncio
import base64

import pytest
from fake_archicad import FakeArchicad, g

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools import official

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F")
    m.add_story(1, "2F")
    m.attributes = {"Profile": [{"attributeId": {"guid": g(70)}, "index": 1, "name": "H300x150"},
                                {"attributeId": {"guid": g(71)}, "index": 2, "name": "女兒牆 A"},
                                {"attributeId": {"guid": g(72)}, "index": 3, "name": "女兒牆 B"}]}
    m.previews = {g(70): {"image": {"content": base64.b64encode(PNG).decode()}},
                  g(71): {"image": {"content": base64.b64encode(b"hello").decode()}}}
    attr = lambda n: {"attribute": {"attributeId": {"guid": g(80)}, "name": n}}
    folder = lambda n, a=(), s=(): {"attributeFolder": {"name": n, "attributes": [attr(x) for x in a],
                                                        "subfolders": list(s)}}
    m.attribute_folders = {"Layer": folder("Root", ["散落"], [
        folder("建築", ["牆"], [folder("內裝", ["粉刷", "地坪"])]), folder("舊", [], [folder("空")])])["attributeFolder"]}
    m.classification_systems = [{"classificationSystemId": {"guid": g(90)}, "name": "ARCHICAD Classification",
                                 "version": "v 2.0", "source": "x"}]
    item = lambda i, n, kids=(): {"classificationItem": {"classificationItemId": {"guid": g(91)}, "id": i, "name": n,
                                                         "description": "", "children": list(kids)}}
    m.classification_items = {g(90): [item("Element", "", [item("Wall", "牆"), item("Slab", "樓板")]), item("Wall", "重複")]}
    m.add_element(g(1), "Zone", 0, {"numberStr": "101", "name": "客廳"})
    m.add_element(g(2), "Zone", 0, {"numberStr": "102", "name": "臥室"})
    m.add_element(g(3), "Zone", 0, {"numberStr": "103", "name": "壞"})
    m.add_element(g(4), "Zone", 1, {"numberStr": "201", "name": "樓上"})
    m.add_element(g(10), "Wall")
    m.add_element(g(11), "Object")
    m.add_element(g(12), "Lamp")
    m.zone_related = {g(1): [g(10), g(11)], g(2): [g(10), g(12)], g(4): [g(12)]}
    return m


def test_profile_preview(model):
    info, data, fmt = official.get_profile_preview_impl(model, 1, "h300")
    assert info["profile"] == "H300x150" and data == PNG and fmt == "png"
    with pytest.raises(ArchicadDataError, match="ambiguous"):
        official.get_profile_preview_impl(model, 1, "女兒牆")
    with pytest.raises(ArchicadDataError, match="not found"):
        official.get_profile_preview_impl(model, 1, "none")
    with pytest.raises(ArchicadDataError, match="image format"):
        official.get_profile_preview_impl(model, 1, "女兒牆 A")
    with pytest.raises(ArchicadDataError, match="no preview"):
        official.get_profile_preview_impl(model, 1, "女兒牆 B")
    with pytest.raises(ArchicadDataError, match="pixels"):
        official.get_profile_preview_impl(model, 1, "H300x150", width=5000)


def test_profile_preview_reaches_the_client_as_an_image(model):
    res = asyncio.run(build_server(lambda: model).call_tool("get_profile_preview", {"port": 1, "profile": "H300x150"}))
    content = res.content if hasattr(res, "content") else res
    assert [c.type for c in content] == ["text", "image"]
    assert base64.b64decode(content[1].data) == PNG and content[1].mime_type == "image/png"


def test_attribute_folders(model):
    out = official.get_attribute_folders_impl(model, 1, "Layer", include_names=True)
    assert out["attribute_count"] == 4 and out["folder_count"] == 4 and out["in_root"] == 1
    assert out["empty_folders"] == ["舊", "舊/空"]
    rows = {f["path"]: f for f in out["folders"]}
    assert rows["建築"]["attributes_with_subfolders"] == 3 and rows["建築/內裝"]["names"] == ["粉刷", "地坪"]
    with pytest.raises(ArchicadDataError):
        official.get_attribute_folders_impl(model, 1, "layer")


def test_classification_tree(model):
    assert official.get_classification_tree_impl(model, 1)["systems"][0]["name"] == "ARCHICAD Classification"
    out = official.get_classification_tree_impl(model, 1, "archicad")
    assert out["item_count"] == 4 and out["duplicate_ids"] == ["Wall"]
    assert [r["path"] for r in out["items"]] == ["Element", "Element > Wall", "Element > Slab", "Wall"]
    assert official.get_classification_tree_impl(model, 1, "archicad", max_depth=1)["matching"] == 2
    assert official.get_classification_tree_impl(model, 1, "archicad", keyword="樓板")["items"][0]["id"] == "Slab"


def test_zone_contents(model):
    out = official.get_zone_contents_impl(model, 1, "1F", include_guids=True)
    assert out["zone_count"] == 3 and [z["number"] for z in out["zones"]] == ["101", "102"]
    assert out["zones"][0]["counts"] == {"Wall": 1, "Object": 1}
    assert out["distinct_elements"] == {"Wall": 1, "Object": 1, "Lamp": 1}
    assert out["elements_in_more_than_one_zone"] == 1 and out["failed_zones"][0]["number"] == "103"
    only = official.get_zone_contents_impl(model, 1, 0, ["Lamp"])
    assert only["distinct_elements"] == {"Lamp": 1}
    with pytest.raises(ArchicadDataError):
        official.get_zone_contents_impl(model, 1, 0, ["Chair"])
