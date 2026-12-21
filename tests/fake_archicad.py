"""In-memory stand-in for the Archicad gateway, speaking raw Tapir/JSON API shapes."""

from __future__ import annotations

import copy
import uuid


def g(n: int) -> str:
    return str(uuid.UUID(int=n))


class FakeArchicad:
    def __init__(self):
        self.elements: dict[str, dict] = {}
        self.stories = []
        self.properties: list[dict] = []  # GetAllProperties shape
        self.builtins: dict[str, str] = {}  # nonLocalizedName -> guid
        self.relations: dict[str, dict] = {}
        self.selection: list[str] = []
        self.highlight_calls: list[dict] = []
        self.writes: list[dict] = []
        self.collisions: list[tuple[str, str, bool, bool]] = []
        self.collision_calls: list[dict] = []
        self.ignore_dry_run = False
        self.silently_drop_writes = False

    # -- builders --
    def add_story(self, index, name, level=0.0):
        self.stories.append({"index": index, "floorId": index + 100, "dispOnSections": True, "level": level,
                             "height": 3.0, "name": name})

    def add_property(self, guid, group, name, builtin=None, editable=True):
        self.properties.append({"propertyId": {"guid": guid}, "propertyType": "StaticBuiltIn" if builtin else "Custom",
                                "propertyGroupName": group, "propertyName": name, "propertyCollectionType": "Single",
                                "propertyValueType": "String", "propertyMeasureType": "Default",
                                "propertyIsEditable": editable, "isExpressionBased": False})
        if builtin:
            self.builtins[builtin] = guid

    def add_element(self, guid, etype, floor=0, details=None, props=None, editable=True, eid=None, hotlink=None):
        self.elements[guid] = {"type": etype, "floorIndex": floor, "details": details or {}, "props": props or {},
                               "editable": editable, "id": eid or "", "hotlink": hotlink}

    # -- gateway API --
    def discover(self):
        return []

    def tapir(self, port, command, parameters=None):
        p = parameters or {}
        return getattr(self, "_t_" + command)(p)

    def official(self, port, command, parameters=None):
        return getattr(self, "_o_" + command.split(".", 1)[1])(parameters or {})

    # -- Tapir --
    def _t_GetElementsByType(self, p):
        out = []
        for gid, e in self.elements.items():
            if e["type"] != p["elementType"]:
                continue
            if "IsEditable" in (p.get("filters") or []) and not e["editable"]:
                continue
            out.append({"elementId": {"guid": gid}})
        return {"elements": out}

    def _t_GetDetailsOfElements(self, p):
        rows = []
        for item in p["elements"]:
            e = self.elements.get(item["elementId"]["guid"])
            if e is None:
                rows.append({"error": {"code": -1, "message": "not found"}})
                continue
            row = {"type": e["type"], "floorIndex": float(e["floorIndex"])}
            if "id" in p["fields"]:
                row["id"] = e["id"]
            if "hotlinkId" in p["fields"] and e["hotlink"]:
                row["hotlinkId"] = {"guid": e["hotlink"]}
            if "details" in p["fields"]:
                d = copy.deepcopy(e["details"])
                if e["type"] == "Zone" and "num" in e["props"]:
                    d["numberStr"] = e["props"]["num"]
                row["details"] = d
            rows.append(row)
        return {"detailsOfElements": rows}

    def _t_GetStories(self, p):
        return {"firstStory": 0, "lastStory": len(self.stories) - 1, "actStory": 0, "skipNullFloor": False,
                "stories": self.stories}

    def _t_GetAllProperties(self, p):
        return {"properties": self.properties}

    def _prop_key(self, pguid):
        return "num" if pguid == self.builtins.get("Zone_ZoneNumber") else pguid

    def _t_GetPropertyValuesOfElements(self, p):
        rows = []
        for item in p["elements"]:
            e = self.elements.get(item["elementId"]["guid"])
            if e is None:
                rows.append({"error": {"code": -1, "message": "not found"}})
                continue
            cells = []
            for prop in p["properties"]:
                key = self._prop_key(prop["propertyId"]["guid"])
                if key in e["props"]:
                    cells.append({"propertyValue": {"value": e["props"][key]}})
                else:
                    cells.append({"error": {"code": -2, "message": "not available"}})
            rows.append({"propertyValues": cells})
        return {"propertyValuesForElements": rows}

    def _t_SetPropertyValuesOfElements(self, p):
        dry = bool(p.get("dryRun")) and not self.ignore_dry_run
        results = []
        for item in p["elementPropertyValues"]:
            e = self.elements[item["elementId"]["guid"]]
            key = self._prop_key(item["propertyId"]["guid"])
            new = item["propertyValue"]["value"]
            if not e["editable"]:
                results.append({"success": False, "error": {"code": -2130312909, "message": "Failed to set property value for element"}})
                continue
            if dry:
                results.append({"success": True, "wouldChange": {"oldValue": e["props"].get(key), "newValue": new}})
            else:
                if not self.silently_drop_writes:
                    e["props"][key] = new
                self.writes.append(item)
                results.append({"success": True})
        out = {"executionResults": results}
        if dry:
            out["dryRun"] = True
        return out

    def _t_GetRelationsOfElements(self, p):
        return {"relations": [self.relations.get(i["elementId"]["guid"], {"error": {"code": -3, "message": "no relations"}})
                              for i in p["elements"]]}

    def _t_GetCollisions(self, p):
        self.collision_calls.append(p)
        if "settings" in p:
            assert set(p["settings"]) == {"volumeTolerance", "performSurfaceCheck", "surfaceTolerance"}
        g1 = {i["elementId"]["guid"] for i in p["elementsGroup1"]}
        g2 = {i["elementId"]["guid"] for i in p["elementsGroup2"]}
        out = []
        for a, b, body, clear in self.collisions:
            for x, y in ((a, b), (b, a)):
                if x in g1 and y in g2:
                    out.append({"elementId1": {"guid": x}, "elementId2": {"guid": y},
                                "hasBodyCollision": body, "hasClearenceCollision": clear})
        return {"collisions": out}

    def _modify(self, items, fields):
        out = []
        for it in items:
            e = self.elements.get(it["elementId"]["guid"])
            if e is None or not e["editable"]:
                out.append({"success": False, "error": {"code": -2130312909, "message": "not editable"}})
                continue
            if not self.silently_drop_writes:
                for k in fields:
                    if k in it:
                        e["details"][k] = it[k]
                if "height" in it:
                    e["details"]["relativeTopStory"] = 0
            out.append({"success": True})
        return {"executionResults": out}

    def _t_ModifyZones(self, p):
        return self._modify(p["zonesWithDetails"], ["height", "name", "numberStr"])

    def _t_ModifyTexts(self, p):
        return self._modify(p["textsWithDetails"], ["text", "position"])

    def _t_HighlightElements(self, p):
        self.highlight_calls.append(p)
        assert len(p["elements"]) == len(p["highlightedColors"])
        return {"success": True}

    # -- official --
    def _o_GetPropertyIds(self, p):
        out = []
        for q in p["properties"]:
            gid = self.builtins.get(q.get("nonLocalizedName"))
            out.append({"propertyId": {"guid": gid}} if gid else {"error": {"code": 4001, "message": "not found"}})
        return {"properties": out}

    def _o_GetSelectedElements(self, p):
        return {"elements": [{"elementId": {"guid": x}} for x in self.selection]}
