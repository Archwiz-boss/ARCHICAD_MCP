"""Read fixture elements straight from Tapir and the official JSON API, without the tools under test."""

from __future__ import annotations


class MissingFixture(Exception):
    """A known fixture prerequisite is absent."""


class Reader:
    def __init__(self, gw):
        self.gw = gw

    def tapir(self, command, parameters=None):
        return self.gw.tapir(self.gw.port, command, parameters or {})

    def official(self, command, parameters=None):
        return self.gw.official(self.gw.port, command, parameters or {})

    # -- elements ---------------------------------------------------------

    def details(self, guids, fields, elsewhere=False) -> list[dict]:
        """elsewhere: the elements are in a database that need not be the one in front."""
        out = []
        for start in range(0, len(guids), 100):
            part = guids[start:start + 100]
            result = self.tapir("GetDetailsOfElements",
                                {"elements": [{"elementId": {"guid": g}} for g in part], "fields": fields}
                                | ({"readFromOtherDatabases": True} if elsewhere else {}))
            rows = result["detailsOfElements"]
            if result.get("cancelled") or len(rows) != len(part) or any(
                    "error" in row or row.get("fromOtherDatabase") for row in rows):
                raise ValueError("detail not available")
            out.extend(rows)
        return out

    def detail(self, guid, fields=("type", "id", "floorIndex", "details", "hotlinkId")) -> dict:
        (row,) = self.details([guid], list(fields))
        return row

    def elements(self, kind, fields=("type", "id", "floorIndex", "details", "hotlinkId"), database=None):
        """(guid, detail) of every element of one type, in the order Archicad lists them."""
        query = {"elementType": kind} | ({"databases": [{"databaseId": {"guid": database}}]} if database else {})
        result = self.tapir("GetElementsByType", query)
        if result.get("cancelled"):
            raise ValueError("incomplete enumeration")
        guids = [item["elementId"]["guid"] for item in result["elements"]]
        return list(zip(guids, self.details(guids, list(fields), elsewhere=database is not None), strict=True))

    def named(self, kind, element_id):
        return [(guid, row) for guid, row in self.elements(kind) if row.get("id") == element_id]

    def one(self, kind, element_id):
        """The single element of a type with this Element ID, outside hotlinks."""
        found = self.named(kind, element_id)
        if len(found) != 1 or found[0][1].get("hotlinkId"):
            raise MissingFixture(f"需要唯一且不在熱連結內的 {kind} {element_id}。")
        return found[0]

    def one_text(self, story, content):
        """The single Text on a story with exactly this content, outside hotlinks. Archicad 28 Text has no Element ID."""
        index = self.story(story)[0]
        found = [(guid, row) for guid, row in self.elements("Text")
                 if row.get("floorIndex") == index and row["details"].get("text") == content]
        if len(found) != 1 or found[0][1].get("hotlinkId"):
            raise MissingFixture(f"需要 {story} 上唯一、不在熱連結內、內容完全等於 {content} 的文字。")
        return found[0]

    def page_texts(self, database) -> dict[str, dict]:
        """Details of every Text of one layout or worksheet, whichever window is in front."""
        result = self.tapir("GetElementsByType", {"elementType": "Text", "databases": [{"databaseId": {"guid": database}}]})
        status = result.get("executionResultForDatabases") or []
        if result.get("cancelled") or len(status) != 1 or not status[0].get("success"):
            raise MissingFixture("讀不到測試圖紙或工作圖。請在 Archicad 各開啟一次，再切回平面圖。")
        guids = [item["elementId"]["guid"] for item in result["elements"]]
        if not guids:
            return {}
        rows = self.tapir("GetDetailsOfElements", {
            "elements": [{"elementId": {"guid": g}} for g in guids], "fields": ["type", "details", "hotlinkId"],
            "readFromOtherDatabases": True})["detailsOfElements"]
        if len(rows) != len(guids) or any("error" in row or row.get("fromOtherDatabase") for row in rows):
            raise ValueError("detail not available")
        return dict(zip(guids, rows))

    def boxes(self, guids) -> list[dict]:
        if not guids:
            return []
        rows = self.tapir("Get3DBoundingBoxes",
                          {"elements": [{"elementId": {"guid": g}} for g in guids]})["boundingBoxes3D"]
        if len(rows) != len(guids):
            raise ValueError("3D boxes not aligned")
        return [row["boundingBox3D"] for row in rows]

    def load_bearing(self, guids) -> list[bool]:
        """Whether the Structural Function is Load-Bearing. Archicad uses one GUID for that value in every language."""
        rows = self.tapir("GetCategoryValuesOfElements", {"elements": [{"elementId": {"guid": g}} for g in guids],
                                                          "categories": ["StructuralFunction"]})["categoryValuesOfElements"]
        if len(rows) != len(guids):
            raise ValueError("category rows not aligned")
        return [any(v["categoryValueId"]["guid"].upper() == "C852BD7D-1198-2802-7E37-E4925B997B8B"
                    for v in row.get("categoryValues") or []) for row in rows]

    # -- stories, attributes, properties ----------------------------------

    def stories(self) -> dict:
        return self.tapir("GetStories")

    def story(self, name) -> tuple[int, float]:
        found = [s for s in self.stories()["stories"] if s["name"] == name]
        if len(found) != 1:
            raise MissingFixture(f"缺少唯一的測試樓層 {name}。")
        return int(found[0]["index"]), float(found[0]["level"])

    def shown_story(self) -> int:
        return int(self.stories()["actStory"])

    def attribute(self, kind, name) -> dict:
        heads = self.tapir("GetAttributesByType", {"attributeType": kind})["attributes"]
        found = [row["attributeId"] for row in heads if row["name"] == name]
        if len(found) != 1:
            raise MissingFixture(f"需要唯一的 {kind} 屬性 {name}。")
        return found[0]

    def layer(self, name) -> tuple[str, bool]:
        """GUID and hidden state of a layer in the window in front."""
        attribute = self.attribute("Layer", name)
        (row,) = self.tapir("GetLayers", {"attributeIds": [{"attributeId": attribute}]})["layers"]
        return attribute["guid"], bool(row["isHidden"])

    def custom_property(self, name, group=None) -> str:
        rows = self.tapir("GetAllProperties", {"includeAvailability": False})["properties"]
        found = [r["propertyId"]["guid"] for r in rows if r.get("propertyName") == name
                 and r.get("propertyType") != "StaticBuiltIn" and group in (None, r.get("propertyGroupName"))]
        if len(found) != 1:
            raise MissingFixture(f"需要唯一的自訂屬性 {name}。")
        return found[0]

    def builtin_property(self, name) -> str:
        item = self.official("API.GetPropertyIds",
                             {"properties": [{"type": "BuiltIn", "nonLocalizedName": name}]})["properties"][0]
        return item["propertyId"]["guid"]

    def property_texts(self, guids, prop) -> list[str]:
        rows = self.tapir("GetPropertyValuesOfElements", {
            "elements": [{"elementId": {"guid": g}} for g in guids], "properties": [{"propertyId": {"guid": prop}}],
            "useSIUnits": False})["propertyValuesForElements"]
        if len(rows) != len(guids):
            raise ValueError("property rows not aligned")
        return [row["propertyValues"][0]["propertyValue"]["value"] for row in rows]

    # -- navigator and databases ------------------------------------------

    def navigator(self, map_id) -> list[dict]:
        def walk(node):
            for child in node.get("children") or []:
                item = child.get("navigatorItem", child)
                yield item
                yield from walk(item)

        return list(walk(self.tapir("GetNavigatorItemTree", {"navigatorMapId": map_id})["navigatorItemTree"]))

    def nav_item(self, map_id, item_type, name) -> str:
        found = [i["navigatorItemId"]["guid"] for i in self.navigator(map_id)
                 if i.get("type") == item_type and i.get("name") == name]
        if len(found) != 1:
            raise MissingFixture(f"需要唯一的導覽項目 {name}。")
        return found[0]

    def database_of(self, navigator_guid) -> str:
        rows = self.tapir("GetDatabaseIdFromNavigatorItemId",
                          {"navigatorItemIds": [{"navigatorItemId": {"guid": navigator_guid}}]})["databases"]
        return rows[0]["databaseId"]["guid"]

    def databases(self) -> list[dict]:
        return self.tapir("GetDatabases").get("databases") or []
