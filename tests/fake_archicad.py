"""In-memory stand-in for the Archicad gateway, speaking raw Tapir/JSON API shapes."""

from __future__ import annotations

import copy
import math
import re
import uuid


def g(n: int) -> str:
    return str(uuid.UUID(int=n)).upper()  # as Archicad writes a GUID


# Tapir 3.2.0: key of a run -> key of the style of the whole text
RUN_KEYS = {k: k for k in ("penIndex", "fontIndex", "bold", "italic", "underline", "effectStrikeout", "effectSuperscript",
                           "effectSubscript", "effectProtected")} | {"heightOverride": "height"}
TEXT_STYLE = {"penIndex": 1, "fontIndex": 5, "fontName": "Arial", "bold": False, "italic": False, "underline": False,
         "justification": "Left", "height": 2.5, "spacing": -1.0, "angle": 0.0, "effectStrikeout": False,
         "effectSuperscript": False, "effectSubscript": False, "effectProtected": False, "widthFactor": 1.0,
         "charSpaceFactor": 1.0, "nonBreaking": True, "lineCount": 1, "boxWidth": 20.0, "boxHeight": 3.0}


def text_run(text, **changes):
    return {k: TEXT_STYLE[whole] for k, whole in RUN_KEYS.items()} | {"text": text, "fontName": "Arial"} | changes


def text_details(text, x=0.1, y=0.2, **changes):
    """A text as Tapir 3.2.0 reports it: one paragraph, one style, no word wrap."""
    return {"text": text, "rawText": text, "position": {"x": x, "y": y}, "angle": 0.0, "height": 2.5, "pen": 1,
            "justification": "Left", "zCoordinate": 0.0, "width": 0.0, "style": dict(TEXT_STYLE), "paragraphCount": 1,
            "runs": [text_run(text)], "lines": [text], "lineStarts": [0]} | changes


class Ids(dict):
    """Entries keyed by GUID, found in either letter case as Archicad does. The exact spelling wins, so a test can
    still hold both spellings."""

    def _key(self, key):
        if isinstance(key, str) and not dict.__contains__(self, key):
            for other in (key.upper(), key.lower()):
                if dict.__contains__(self, other):
                    return other
        return key

    def __getitem__(self, key):
        return super().__getitem__(self._key(key))

    def __delitem__(self, key):
        super().__delitem__(self._key(key))

    def __contains__(self, key):
        return super().__contains__(self._key(key))

    def get(self, key, default=None):
        return super().get(self._key(key), default)


class FakeArchicad:
    def __init__(self):
        self.elements: dict[str, dict] = Ids()
        self.stories = []
        self.properties: list[dict] = []  # GetAllProperties shape
        self.builtins: dict[str, str] = {}  # nonLocalizedName -> guid
        self.relations: dict[str, dict] = Ids()
        self.selection: list[str] = []
        self.highlight_calls: list[dict] = []
        self.writes: list[dict] = []
        self.collisions: list[tuple[str, str, bool, bool]] = []
        self.collision_calls: list[dict] = []
        self.ignore_dry_run = False
        self.silently_drop_writes = False
        # GetNavigatorItemTree as Tapir answers it: a hidden root over the item named after the project, which holds
        # the map. add_nav puts an item into that project item unless a parent is given.
        self.trees: dict[str, dict] = {
            map_id: {"type": "FolderItem", "name": "", "children": [{"navigatorItem": {
                "navigatorItemId": {"guid": g(9_900_000 + n)}, "type": kind, "name": "", "children": []}}]}
            for n, (map_id, kind) in enumerate(
                [("PublicViewMap", "FolderItem"), ("ProjectMap", "ProjectItem"), ("LayoutBook", "BookItem")])}
        self.databases: dict[str, str] = {}  # navigator item guid -> database guid
        self.window = "FloorPlan"
        self.window_databases = {}  # window type: GUID of the database it shows, None if not reported
        self.shown_story = 0
        self.hidden: set[str] = set()  # elements on hidden layers
        self.hidden_text_layer = False  # the Text tool default layer is hidden
        # What a new text gets for the style fields a command leaves out, as from the Text tool default.
        self.text_tool_default = {"anchor": "LeftTop", "angle": 0.0}
        self.profile_tool_default = False  # Column/Beam tool default uses a complex profile
        self.skip_null_floor = False  # Story Settings: the story numbers shown have no 0; None: not reported
        self.typed_unreadable: set[str] = set()  # properties whose typed value Archicad does not give
        self.read_errors: set[tuple[str, str]] = set()  # (element, property) that is available but cannot be read
        self.value_requests: list[dict] = []  # GetPropertyValuesOfElements parameters, without the elements
        self.failing: set[str] = set()  # commands that fail as a whole
        self.project_location = "Fixtures/Test.pln"
        self.teamwork = False
        self.tapir_version = "3.2.0"
        self.pens: dict[int, tuple] | None = None  # index -> ((red, green, blue), width in mm); None: cannot be read
        self.composites: dict[str, list[tuple[str, float]]] = {}  # composite guid -> (skin type, thickness), outside in
        self.dimension_values: dict[str, float] = {}  # wall guid -> value its dimensions show instead of the real one
        self.unopened: set[str] = set()  # databases Archicad cannot switch to, e.g. a worksheet that was never opened
        self.header_only_elsewhere = False  # as before Archicad 29: other databases give full details only when asked
        self._n = 10_000

    # -- builders --
    def add_story(self, index, name, level=0.0):
        self.stories.append({"index": index, "floorId": index + 100, "dispOnSections": True, "level": level,
                             "height": 3.0, "name": name})

    def add_property(self, guid, group, name, builtin=None, editable=True, value_type="String",
                     collection="Single", measure="Default"):
        self.properties.append({"propertyId": {"guid": guid}, "propertyType": "StaticBuiltIn" if builtin else "Custom",
                                "propertyGroupName": group, "propertyName": name, "propertyCollectionType": collection,
                                "propertyValueType": value_type, "propertyMeasureType": measure,
                                "propertyIsEditable": editable, "isExpressionBased": False})
        if builtin:
            self.builtins[builtin] = guid

    def add_element(self, guid, etype, floor=0, details=None, props=None, editable=True, eid=None, hotlink=None, ifc=""):
        self.elements[guid] = {"type": etype, "floorIndex": floor, "details": details or {}, "props": Ids(props or {}),
                               "editable": editable, "id": eid or "", "hotlink": hotlink, "ifc": ifc,
                               "default_props": set()}

    # -- gateway API --
    def discover(self):
        return []

    def tapir(self, port, command, parameters=None):
        p = parameters or {}
        if command in self.failing:
            raise RuntimeError(f"{command} failed")
        return getattr(self, "_t_" + command)(p)

    def official(self, port, command, parameters=None):
        if command in self.failing:
            raise RuntimeError(f"{command} failed")
        return getattr(self, "_o_" + command.split(".", 1)[1])(parameters or {})

    # -- Tapir --
    def _t_GetAddOnVersion(self, p):
        return {} if self.tapir_version is None else {"version": self.tapir_version}

    def _t_GetProjectInfo(self, p):
        return {"isUntitled": not self.project_location, "isTeamwork": self.teamwork} | (
            {"projectLocation": self.project_location, "projectPath": self.project_location,
             "projectName": self.project_location.rsplit("/", 1)[-1]} if self.project_location else {})

    def _t_GetCurrentWindowType(self, p):
        """The database of the window as in Tapir 3.2.0: one per window type, unless the test names one. None leaves
        it out."""
        database = self.window_databases.get(self.window, f"database-of-{self.window}")
        return {"currentWindowType": self.window} | ({"databaseId": {"guid": database}} if database else {})

    def _t_ChangeWindow(self, p):
        self.window = p["windowType"]
        self.shown_story = p.get("storyIndex", self.shown_story)
        return {"success": True}

    def _t_GetElementsByType(self, p):
        out = []
        dbs = [d["databaseId"]["guid"] for d in p.get("databases") or []]
        if not dbs and self.window not in ("FloorPlan", "3DModel"):
            return {"elements": []}  # as in a section: only what that window holds, and no error
        for gid, e in self.elements.items():
            if e["type"] != p["elementType"] or (e.get("database") not in set(dbs) - self.unopened if dbs else e.get("database")):
                continue
            if "IsVisibleByLayer" in (p.get("filters") or []) and gid in self.hidden:
                continue
            if "IsEditable" in (p.get("filters") or []) and not e["editable"]:
                continue
            out.append({"elementId": {"guid": gid}})
        if dbs:
            return {"elements": out, "executionResultForDatabases": [
                {"success": False, "error": {"code": -2130313215, "message": "Failed to switch to database"}}
                if db in self.unopened else {"success": True} for db in dbs]}
        return {"elements": out}

    def _t_GetContainingDatabases(self, p):
        rows = []
        for item in p["elements"]:
            e = self.elements.get(item["elementId"]["guid"])
            rows.append({"error": {"code": -1, "message": "Failed to get the containing database of the element."}}
                        if e is None else {"databaseId": {"guid": e.get("database") or g(1_000_000)}})
        return {"databases": rows}

    def _t_GetDetailsOfElements(self, p):
        rows = []
        for item in p["elements"]:
            e = self.elements.get(item["elementId"]["guid"])
            if e is None:
                rows.append({"error": {"code": -2130313115, "message": "Failed to get the details of element"}})
                continue
            # As Tapir: with fields, only the fields that are asked for come back, type and floorIndex too.
            asked = p.get("fields")
            row = {k: v for k, v in (("type", e["type"]), ("floorIndex", float(e["floorIndex"])))
                   if not asked or k in asked}
            if (self.header_only_elsewhere and e.get("database")
                    and (not p.get("readFromOtherDatabases") or e["database"] in self.unopened)):
                rows.append(row | {"fromOtherDatabase": True})
                continue
            if "id" in p["fields"]:
                row["id"] = e["id"]
            if "layerIndex" in p["fields"] and "layer" in e:
                row["layerIndex"] = float(e["layer"])
            if "hotlinkId" in p["fields"] and e["hotlink"]:
                row["hotlinkId"] = {"guid": e["hotlink"]}
            if "details" in p["fields"]:
                d = copy.deepcopy(e["details"])
                if e["type"] == "Text" and e.get("text_memo_unreadable"):
                    d.update(text="", paragraphCount=0)
                    d.pop("rawText", None)
                    d.pop("runs", None)
                if e["type"] == "Wall":  # Tapir gives these for every wall
                    d = {"structureType": "Basic", "profileType": "Normal"} | d
                if e["type"] == "Zone" and "num" in e["props"]:
                    d["numberStr"] = e["props"]["num"]
                if "linkToSettings" in d:  # as Tapir: relative to the story that is current now
                    d["linkToSettings"]["homeStoryDifference"] += e["floorIndex"] - self.shown_story
                row["details"] = d
            rows.append(row)
        return {"detailsOfElements": rows}

    # Tapir 3.2.0: the GUIDs are the same in every language of Archicad, the names are not
    FUNCTIONS = {"load_bearing": "C852BD7D-1198-2802-7E37-E4925B997B8B",
                 "non_load_bearing": "539EA1F2-E319-7D11-7CAC-CCAA638FAD6E",
                 "undefined": "CCCC2E1F-54E6-8534-EEA0-F571386498E1"}

    def _t_GetCategoryValuesOfElements(self, p):
        assert p["categories"] == ["StructuralFunction"]
        rows = []
        for item in p["elements"]:
            value = self.elements[item["elementId"]["guid"]].get("function")
            rows.append({"categoryValues": [{"type": "StructuralFunction", "categoryId": {"guid": g(9001)},
                                             "categoryValueId": {"guid": self.FUNCTIONS[value]}, "name": "結構功能"}]}
                        if value else {"error": {"code": -2130313216,
                                                 "message": "The element has none of the requested categories."}})
        return {"categoryValuesOfElements": rows}

    def _t_GetStories(self, p):
        skip = {} if self.skip_null_floor is None else {"skipNullFloor": self.skip_null_floor}
        return {"firstStory": 0, "lastStory": len(self.stories) - 1, "stories": self.stories,
                "actStory": self.shown_story} | skip

    def _t_GetAllProperties(self, p):
        return {"properties": self.properties}

    def _prop_key(self, pguid):
        return "num" if pguid == self.builtins.get("Zone_ZoneNumber") else pguid

    def _t_GetPropertyValuesOfElements(self, p):
        self.value_requests.append({k: v for k, v in p.items() if k != "elements"})
        rows = []
        for item in p["elements"]:
            e = self.elements.get(item["elementId"]["guid"])
            if e is None:
                rows.append({"error": {"code": -1, "message": "not found"}})
                continue
            cells = []
            for prop in p["properties"]:
                key = self._prop_key(prop["propertyId"]["guid"])
                if (item["elementId"]["guid"], key) in self.read_errors:
                    cells.append({"error": {"code": -3, "message": "read failed"}})
                elif key in e["props"]:  # None: the user left it undefined, which Tapir writes as this text
                    text = "<Undefined>" if e["props"][key] is None else e["props"][key]
                    cells.append({"propertyValue": {"value": text}})
                else:
                    cells.append({"error": {"code": -2, "message": "not available"}})
                if p.get("includeAvailability"):
                    cells[-1]["isAvailable"] = key in e["props"]
            rows.append({"propertyValues": cells})
        return {"propertyValuesForElements": rows}

    def _t_GetTypedPropertyValuesOfElements(self, p):
        self.typed_calls = getattr(self, "typed_calls", 0) + 1
        rows = []
        for item in p["elements"]:
            element = self.elements.get(item["elementId"]["guid"])
            if element is None:
                rows.append({"error": {"code": -2130313115, "message": "Element not found"}})
                continue
            props = element["props"]
            cells = []
            for prop in p["properties"]:
                guid = prop["propertyId"]["guid"]
                key = self._prop_key(guid)
                definition = next((d for d in self.properties if d["propertyId"]["guid"] == guid), {})
                kind = {"Boolean": "boolean", "Integer": "integer", "Real": "number",
                        "String": "string"}.get(definition.get("propertyValueType", "String"), "string")
                if kind == "number":
                    kind = {"Length": "length", "Area": "area", "Volume": "volume", "Angle": "angle"}.get(
                        definition.get("propertyMeasureType"), kind)
                is_list = definition.get("propertyCollectionType") == "List"
                data_type = kind + ("List" if is_list else "")
                if key in self.typed_unreadable:
                    cells.append({"error": {"code": -2130312312, "message": "no valid value"}})
                elif key not in props:
                    cells.append({"propertyValue": {"type": data_type, "status": "notAvailable"}})
                else:
                    value = props[key]
                    typed = {"type": data_type, "status": "userUndefined" if value is None else "normal"}
                    if value is not None:
                        convert = {"boolean": lambda v: str(v).lower() == "true", "integer": int,
                                   "angle": lambda v: math.radians(float(v)), "string": str}.get(kind, float)
                        typed["value"] = ([convert(v) for v in str(value).split(";")] if is_list else convert(value))
                    cells.append({"propertyValue": typed, "isDefault": key in element["default_props"]})
            rows.append({"propertyValues": cells})
        return {"propertyValuesForElements": rows}

    def _t_SetPropertyValuesOfElements(self, p):
        dry = bool(p.get("dryRun")) and not self.ignore_dry_run
        results = []
        for item in p["elementPropertyValues"]:
            e = self.elements[item["elementId"]["guid"]]
            key = self._prop_key(item["propertyId"]["guid"])
            status = item.get("valueStatus", "Value")  # propertyValue is ignored for the other two
            new = {"UserUndefined": None, "Default": "default"}[status] if status != "Value" else item["propertyValue"]["value"]
            assert new is None or isinstance(new, str), "Tapir takes property values as text only"
            if not e["editable"]:
                results.append({"success": False, "error": {"code": -2130312909, "message": "Failed to set property value for element"}})
                continue
            if new and any(d["propertyId"]["guid"] == key and d["propertyValueType"] == "Boolean" for d in self.properties):
                new = new.capitalize()  # Archicad reads a yes/no value back as True or False
            if dry:
                results.append({"success": True, "wouldChange": {"oldValue": e["props"].get(key), "newValue": new}})
            else:
                if not self.silently_drop_writes:
                    e["props"][key] = new
                    if status == "Default":
                        e["default_props"].add(key)
                    else:
                        e["default_props"].discard(key)
                self.writes.append(item)
                results.append({"success": True})
        out = {"executionResults": results}
        if dry:
            out["dryRun"] = True
        return out

    def _t_GetRelationsOfElements(self, p):
        def one(gid):
            rel = self.relations.get(gid, {"error": {"code": -3, "message": "no relations"}})
            if "openingRelations" in rel:  # hidden zones are left out; hidden openings keep their relations
                return {"openingRelations": {k: v for k, v in rel["openingRelations"].items()
                                             if v["guid"] not in self.hidden}}
            return rel
        return {"relations": [one(i["elementId"]["guid"]) for i in p["elements"]]}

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

    def _t_ModifyBeams(self, p):
        return self._modify(p["beamsWithDetails"], ["level"])

    def _t_GetIFCTypeOfElements(self, p):
        return {"elementIFCTypes": [{"elementId": i["elementId"], "ifcType": self.elements[i["elementId"]["guid"]]
                                     .get("ifc", ""), "typeObjectIFCType": ""} for i in p["elements"]]}

    def _t_GetGridElements(self, p):
        return {"gridElements": getattr(self, "grids", [])}

    def _t_CreateGridElements(self, p):
        self.writes.append({"CreateGridElements": p})
        self.grids = getattr(self, "grids", [])
        out = []
        for d in p["gridElements"]:
            gid = self._new()
            b, e = d["begCoordinate"], d["endCoordinate"]
            import math
            if not self.silently_drop_writes:
                self.grids.append({"elementId": {"guid": gid}, "floorIndex": d.get("floorIndex", 0), "pos": b,
                                   "angle": math.atan2(e["y"] - b["y"], e["x"] - b["x"]),
                                   "length": math.hypot(e["x"] - b["x"], e["y"] - b["y"]), "libraryPartName": "Grid"})
            out.append({"elementId": {"guid": gid}})
        return {"elements": out}

    def _t_GetSubelementsOfHierarchicalElements(self, p):
        return {"subelements": [{"cWallPanels": [{"elementId": {"guid": x}} for x in
                                                 self.elements[i["elementId"]["guid"]].get("panels", [])]}
                                for i in p["elements"]]}

    def _t_ModifyCurtainWalls(self, p):
        out = []
        for it in p["curtainWallsWithDetails"]:
            self.writes.append({"ModifyCurtainWalls": it})
            e = self.elements[it["elementId"]["guid"]]
            d = e["details"]
            if not self.silently_drop_writes:
                for k in ("primaryPattern", "secondaryPattern"):
                    d[k] = it.get(k, d[k])
                cells = {(c["columnIndex"], c["rowIndex"]): c for c in
                         (d["cells"] if "primaryPattern" not in it else []) + it["cells"]}
                d["cells"] = list(cells.values())
                nc, nr = len(d["primaryPattern"]["sizes"]), len(d["secondaryPattern"]["sizes"])
                for x in e["panels"]:
                    pd = self.elements[x]["details"]
                    c, r = pd["at"]
                    pd["classIndex"] = cells[(c % nc, r % nr)]["panelClassIndex"]
                    pd["className"] = self.panel_class_names[pd["classIndex"]]
            out.append({"success": True})
        return {"executionResults": out}

    def _t_Get3DBoundingBoxes(self, p):
        boxes = getattr(self, "boxes3d", {})
        return {"boundingBoxes3D": [{"boundingBox3D": boxes[i["elementId"]["guid"]]} if i["elementId"]["guid"] in boxes
                                    else {"error": {"code": -1, "message": "no 3D"}} for i in p["elements"]]}

    def _t_CreateMorphs(self, p):
        self.writes.append({"CreateMorphs": p})
        return {"elements": [self._created("Morph", self.morph_details(d)) for d in p["morphsData"]]}

    @staticmethod
    def morph_details(d):
        """As GetDetailsOfElements reads a box back: its placement and a body with corners local to it."""
        if "size" not in d:
            return d
        w, h = d["size"], (0.0, 1.0)
        axes = {k: d.get(k, {c: float(c == k[0]) for c in "xyz"}) for k in ("xAxis", "yAxis", "zAxis")}
        return {"origin": d["basePoint"], "body": {"vertices": [
            {"x": x * w["x"], "y": y * w["y"], "z": z * w["z"]} for x in h for y in h for z in h]}} | axes

    def _t_GetLayers(self, p):
        layers = {l["attributeId"]["guid"]: l for l in getattr(self, "layers", [])}
        return {"layers": [layers.get(a["attributeId"]["guid"], {"error": {"code": -1, "message": "x"}})
                           for a in p["attributeIds"]]}

    def _t_ModifyLayers(self, p):
        layers = {l["attributeId"]["guid"]: l for l in getattr(self, "layers", [])}
        out = []
        for it in p["layers"]:
            if not self.silently_drop_writes:
                layers[it["attributeId"]["guid"]]["isHidden"] = it["isHidden"]
            out.append({"success": True})
        return {"executionResults": out}

    def _t_GetDatabases(self, p):
        return {"databases": [d for d in getattr(self, "dbs", []) if d["type"] in p.get("types", [d["type"]])]}

    def _t_CreateWorksheets(self, p):
        self.dbs = getattr(self, "dbs", [])
        out = []
        for w in p["worksheetsData"]:
            db = self._new()
            self.dbs.append({"type": "Worksheet", "databaseId": {"guid": db}, "name": w["name"],
                             "referenceId": w["referenceId"]})
            out.append({"databaseId": {"guid": db}, "navigatorItemId": {"guid": self._new()}})
        return {"databases": out}

    def _t_CreateLineElements(self, p):
        self.writes.append({"CreateLineElements": p})
        return {"elements": [self._in_db(self._created("Line", d), p) for d in p["linesData"]]}

    def _t_CreateHatches(self, p):
        """As GetDetailsOfElements reads a fill back: each outline closed by its first point again."""
        def closed(ring):
            return ring + ring[:1]
        self.writes.append({"CreateHatches": p})
        return {"elements": [self._in_db(self._created("Hatch", d | {
            "coordinates": closed(d["coordinates"]),
            "holes": [{"polygonOutline": closed(h["polygonOutline"])} for h in d.get("holes", [])]}), p)
            for d in p["hatchesData"]]}

    def _t_GetPens(self, p):
        if self.pens is None:
            raise RuntimeError("This command requires Archicad 27 or newer.")
        return {"pens": [{"index": n, "color": dict(zip(("red", "green", "blue"), colour)), "width": width,
                          "description": ""} for n, (colour, width) in self.pens.items()]}

    def _in_db(self, made, p):
        self.elements[made["elementId"]["guid"]]["database"] = (p.get("databaseId") or {}).get("guid")
        return made

    def _t_CreateTexts(self, p):
        self.writes.append({"CreateTexts": p})
        out = [self._in_db(self._created("Text", self._text_details(d)), p) for d in p["textsData"]]
        if self.hidden_text_layer:
            self.hidden |= {x["elementId"]["guid"] for x, d in zip(out, p["textsData"]) if "layerIndex" not in d}
        return {"elements": out}

    def _text_details(self, d):
        """As GetDetailsOfElements reads a new text back: position, angle and style besides what was sent."""
        style = self.text_tool_default | d.get("style", {})
        style["angle"] = d.get("angle", style["angle"])
        return d | {"position": {k: d["coordinate"][k] for k in "xy"}, "angle": style["angle"], "style": style}

    def _t_CreateWalls(self, p):
        """As Tapir 3.0.0 and 3.2.0 with floorIndex written: zCoordinate is the bottom offset above that story."""
        out = []
        for d in p["wallsData"]:
            kept = {k: v for k, v in d.items() if k not in ("zCoordinate", "floorIndex", "linkToSettings")}
            made = self._created("Wall", kept | {"bottomOffset": d.get("zCoordinate", 0.0)})
            if made["elementId"]["guid"] in self.elements:
                self.elements[made["elementId"]["guid"]] |= {"floorIndex": d["floorIndex"], "id": d.get("id", "")}
            out.append(made)
        return {"elements": out}

    def _t_CreateColumns(self, p):
        self.writes.append({"CreateColumns": p})
        out = []
        for d in p["columnsData"]:
            profile = self.profile_tool_default and "buildingMaterialId" not in d
            seg = {"structureType": "Profile", "width": 0.207, "depth": 2.98, "circleBased": False} if profile else \
                {"structureType": "Basic", "width": d["width"], "depth": d["depth"], "circleBased": d["circleBased"]}
            c = d["coordinates"]
            out.append(self._created("Column", d | {"origin": {"x": c["x"], "y": c["y"]}, "segments": [seg]},
                                     d.get("floorIndex", 0)))
        return {"elements": out}

    def _t_CreateBeams(self, p):
        self.writes.append({"CreateBeams": p})
        out = []
        for d in p["beamsData"]:
            profile = self.profile_tool_default and "buildingMaterialId" not in d
            seg = {"structureType": "Profile", "width": 0.15, "height": 0.3} if profile else \
                {"structureType": "Basic", "width": d["width"], "height": d["height"]}
            out.append(self._created("Beam", d | {"segments": [{"geometry": seg}]}, d.get("floorIndex", 0)))
        return {"elements": out}

    def _t_DeleteElements(self, p):
        out = []
        for i in p["elements"]:
            ok = self.elements[i["elementId"]["guid"]]["editable"]
            if ok:
                del self.elements[i["elementId"]["guid"]]
            out.append({"success": True} if ok else {"success": False, "error": {"code": -1, "message": "locked"}})
        return {"executionResults": out}

    def _t_ExecuteCommands(self, p):
        self.batches = getattr(self, "batches", []) + [p]
        dry = bool(p.get("dryRun")) and not self.ignore_dry_run
        saved, results, failure = copy.deepcopy(self.elements), [], None

        def resolve(node):
            if isinstance(node, list):
                return [resolve(value) for value in node]
            if not isinstance(node, dict):
                return node
            if "resultOf" not in node:
                return {key: resolve(value) for key, value in node.items()}
            ref = node["resultOf"]
            if not 0 <= ref["commandIndex"] < len(results):
                raise ValueError("resultOf must refer to an earlier command")
            value = results[ref["commandIndex"]]["response"]
            for step in re.split(r"\.|\[|\]", ref["path"]):
                if step:
                    value = value[int(step)] if isinstance(value, list) else value[step]
            return copy.deepcopy(value)

        for i, c in enumerate(p["commands"]):
            try:
                parameters = resolve(c.get("parameters") or {})
            except (KeyError, IndexError, ValueError, TypeError):
                failure = {"commandIndex": i, "command": c["command"], "message": "Invalid resultOf reference"}
                break
            res = getattr(self, "_t_" + c["command"])(parameters)
            results.append({"command": c["command"], "response": res})
            bad = [r for r in res.get("executionResults", []) + res.get("elements", [])
                   if r.get("success") is False or "error" in r]
            if bad:
                failure = {"commandIndex": i, "command": c["command"], "message": bad[0]["error"]["message"]}
                break
        out = {"success": failure is None, "results": results}
        if dry or failure:
            if not getattr(self, "broken_rollback", False):
                self.elements = saved
            out["rolledBack"] = True
        if failure:
            out["failure"] = failure
        if dry:
            out["dryRun"] = True
        return out

    def _t_ModifyTexts(self, p):
        return self._modify(p["textsWithDetails"], ["text", "position"])

    def _t_SetDetailsOfElements(self, p):
        """Texts as Tapir 3.2.0 writes them: a new content becomes one style without word wrap."""
        results = []
        for item in p["elementsWithDetails"]:
            e = self.elements.get(item["elementId"]["guid"])
            if e is None:
                results.append({"success": False, "error": {"code": -1, "message": "Failed to find the element"}})
                continue
            if e.get("database") in self.unopened:
                results.append({"success": False, "error": {"code": -2130313215, "message": "Nothing of the element was "
                                "changed, because it is in another database"}})
                continue
            new, d = item["details"]["typeSpecificDetails"], e["details"]
            if not self.silently_drop_writes:
                if "position" in new:
                    d["position"] = dict(new["position"])
                if "text" in new:
                    style = d["style"]
                    style |= {"nonBreaking": True, "widthFactor": 1.0, "charSpaceFactor": 1.0}
                    run = {k: style[k] for k in d["runs"][0] if k in style}
                    d |= {"text": new["text"], "rawText": new["text"], "width": 0.0,
                          "paragraphCount": new["text"].count("\n") + 1,
                          "runs": [run | {"text": new["text"], "heightOverride": style["height"]}]}
            results.append({"success": True})
        return {"executionResults": results}

    # -- navigator / creation --
    def add_nav(self, map_id, item_type, name, ui_id="", parent=None, guid=None):
        guid = guid or self._new()
        node = {"navigatorItemId": {"guid": guid}, "type": item_type, "name": name, "uiId": ui_id, "prefix": "",
                "customUiId": False, "customName": False, "isIndependent": False}
        holder = parent if parent is not None else self.project_item(map_id)
        holder.setdefault("children", []).append({"navigatorItem": node})
        return node

    def _new(self):
        self._n += 1
        return g(self._n)

    def project_item(self, map_id):
        return self.trees[map_id]["children"][0]["navigatorItem"]

    def _t_GetNavigatorItemTree(self, p):
        name = self.project_location.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        self.project_item(p["navigatorMapId"])["name"] = name
        tree = self.trees[p["navigatorMapId"]]
        return {"navigatorItemTree": self._counted(tree) if p.get("includeChildCount") else tree}

    def _counted(self, node):
        """As Tapir: childCount on every item, and "children" only when there is something in it. A node that sets
        its own childCount stands for one whose children could not be read."""
        children = [{"navigatorItem": self._counted(c["navigatorItem"])} for c in node.get("children") or []]
        out = {k: v for k, v in node.items() if k != "children"}
        out.setdefault("childCount", len(children))
        return out | ({"children": children} if children else {})

    def _t_GetDatabaseIdFromNavigatorItemId(self, p):
        out = []
        for it in p["navigatorItemIds"]:
            db = self.databases.get(it["navigatorItemId"]["guid"])
            out.append({"databaseId": {"guid": db}} if db else {"error": {"code": -1, "message": "no db"}})
        return {"databases": out}

    def _created(self, etype, extra=None, floor=0):
        gid = self._new()
        if not self.silently_drop_writes:
            self.add_element(gid, etype, floor, extra or {})
        return {"elementId": {"guid": gid}}

    def _t_CreateDrawings(self, p):
        self.writes.append({"CreateDrawings": p})
        out = []
        self.window = "Layout"  # Archicad leaves the layout in front
        for d in p["drawingsData"]:
            pos = d["position"]
            r = self._created("Drawing", {"position": pos, "sourceNavigatorItemId": d["navigatorItemId"], "bounds": {
                "xMin": pos["x"], "yMin": pos["y"], "xMax": pos["x"] + 0.25, "yMax": pos["y"] + 0.15}})
            if not self.silently_drop_writes:
                self.elements[r["elementId"]["guid"]]["database"] = d["layoutDatabaseId"]["guid"]
            out.append(r)
        return {"elements": out}

    def _t_CreateSections(self, p):
        self.writes.append({"CreateSections": p})
        out = []
        for d in p["sectionsData"]:
            out.append(self._created("Section", d))
            if not self.silently_drop_writes:
                self.add_nav("ProjectMap", "SectionItem", d["name"], d["name"])
        return {"elements": out}

    def _t_CreateWallThicknessDimensions(self, p):
        self.writes.append({"CreateWallThicknessDimensions": p})
        return {"elements": [self._created("Dimension", d) if self.elements.get(d["wallId"]["guid"]) else
                             {"error": {"code": -1, "message": "no wall"}} for d in p["dimensionsData"]]}

    def _t_GetSnapPointsOfElements(self, p):
        """The corners of a column, given by the test as element["snaps"]; each counts from 1 as in Archicad."""
        rows = []
        for item in p["elements"]:
            e = self.elements[item["elementId"]["guid"]]
            rows.append({"snapPoints": [{"coordinate": {"x": x, "y": y, "z": 0.0}, "neigId": 7, "inIndex": i}
                                        for i, (x, y) in enumerate(e.get("snaps", []), 1)]})
        return {"snapPointsOfElements": rows}

    def _t_CreateAssociativeDimensions(self, p):
        """As Tapir 3.2.0: a dimension keeps what it is attached to and measures it whenever it is read."""
        self.writes.append({"CreateAssociativeDimensions": p})
        out = []
        for d in p["dimensionsData"]:
            if any(w["elementId"]["guid"] not in self.elements for w in d["witnessPoints"]):
                out.append({"error": {"code": -1, "message": "no element"}})
                continue
            made = self._created("Dimension", copy.deepcopy(d))
            if not self.silently_drop_writes:
                self.elements[made["elementId"]["guid"]]["floorIndex"] = d["floorIndex"]
            out.append(made)
        return {"elements": out}

    def _witness_at(self, w):
        """Where a witness point lies. For a wall the test gives element["faces"]: a point on face 10 and one on 20."""
        e = self.elements[w["elementId"]["guid"]]
        return e["faces"][w["inIndex"]] if w.get("line") else e["snaps"][w["inIndex"] - 1]

    def _associative_data(self, guid, d):
        n = d["direction"]
        points = sorted(((x * n["x"] + y * n["y"], (x, y), w) for w in d["witnessPoints"]
                         for x, y in [self._witness_at(w)]), key=lambda k: k[0])
        value = self.dimension_values.get(guid, points[1][0] - points[0][0])
        return {"elementId": {"guid": guid}, "direction": n, "witnessPoints": [
            {"dimensionValue": v, "content": "MeasuredValue", "line": w["line"], "inIndex": w["inIndex"],
             "coordinate": {"x": at[0], "y": at[1]}, "baseElementId": w["elementId"]}
            for v, (_, at, w) in zip((0, value), points)]}

    def _t_GetComposites(self, p):
        out = []
        for a in p["attributeIds"]:
            guid = a["attributeId"]["guid"]
            if guid not in self.composites:
                out.append({"error": {"code": -2130312312, "message": "Failed to retrieve attribute."}})
                continue
            out.append({"attributeId": {"guid": guid}, "index": 1, "name": "Composite", "skins": [
                {"type": kind, "framePen": 1, "thickness": t, "buildingMaterialId": {"attributeId": {"guid": g(9500 + i)}}}
                for i, (kind, t) in enumerate(self.composites[guid])]})
        return {"composites": out}

    def _t_GetDimensionData(self, p):
        """As Archicad 28 with Tapir 3.2.0: two witness points, the value on the second; composites show the core."""
        out = []
        for item in p["elements"]:
            guid = item["elementId"]["guid"]
            made = self.elements.get(guid)
            if made is None:
                out.append({"error": {"code": -2130313115, "message": "Failed to get element"}})
                continue
            if "witnessPoints" in made["details"]:
                out.append(self._associative_data(guid, made["details"]))
                continue
            wall = made["details"]["wallId"]["guid"]
            d = self.elements[wall]["details"]
            value = d["begThickness"]
            if d.get("structureType") == "Composite":
                value = sum(t for kind, t in self.composites[d["compositeId"]["guid"]] if kind == "Core")
            value = self.dimension_values.get(wall, value)
            out.append({"elementId": {"guid": guid}, "appearance": "Linear", "direction": made["details"]["direction"],
                        "witnessPoints": [
                {"dimensionValue": v, "content": "MeasuredValue", "customText": f"{v:.3f}", "line": True, "inIndex": i,
                 "baseElementId": {"guid": wall}} for v, i in ((0, 11), (value, 21))],
                "layeredElementDimensions": {"total": True, "core": False, "referenceLine": False}})
        return {"dimensionsData": out}

    def _t_GetModelSummary(self, p):
        from collections import Counter
        c = Counter(e["type"] for e in self.elements.values())
        return {"elementCount": len(self.elements), "byType": [{"elementType": k, "count": v} for k, v in c.items()],
                "byStory": [], "byLayer": [], "byRenovationStatus": []}

    def _t_GetUnusedLibraryParts(self, p):
        return {"unusedLibraryParts": getattr(self, "unused_libparts", []), "usedLibraryPartCount": 0,
                "scannedElementCount": len(self.elements), "complete": True, "warnings": []}

    def _t_GetUnusedAttributes(self, p):
        return {"attributeTypes": getattr(self, "unused_attrs", [])}

    def _t_GetAttributesByType(self, p):
        return {"attributes": getattr(self, "attributes", {}).get(p["attributeType"], [])}

    def _t_GetBuildingMaterials(self, p):
        mats = {m["attributeId"]["guid"]: m for m in getattr(self, "materials", [])}
        return {"buildingMaterials": [mats.get(a["attributeId"]["guid"], {"error": {"code": -1, "message": "x"}})
                                      for a in p["attributeIds"]]}

    def _t_GetMEPPreferenceTables(self, p):
        return getattr(self, "mep_tables", {}).get(p["domain"], {"tables": []})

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

    def _o_GetPropertyValuesOfElements(self, p):
        def cell(e, key):
            if key not in e["props"]:
                return {"error": {"code": -2, "message": "not available"}}
            v = e["props"][key]
            return {"propertyValue": {"status": "userUndefined"} if v is None else
                    {"status": "normal", "type": "string", "value": v}}
        return {"propertyValuesForElements": [
            {"propertyValues": [cell(self.elements[i["elementId"]["guid"]], self._prop_key(x["propertyId"]["guid"]))
                                for x in p["properties"]]} for i in p["elements"]]}

    def _o_GetLayerAttributes(self, p):
        names = getattr(self, "official_layer_names", {})
        return {"attributes": [{"layerAttribute": {"attributeId": a["attributeId"],
                                                   "name": names[a["attributeId"]["guid"]]}}
                               for a in p["attributeIds"]]}

    def _o_GetTypesOfElements(self, p):
        out = []
        for i in p["elements"]:
            e = self.elements.get(i["elementId"]["guid"])
            out.append({"typeOfElement": {"elementId": i["elementId"], "elementType": e["type"]}} if e else
                       {"error": {"code": -1, "message": "not found"}})
        return {"typesOfElements": out}

    def _o_GetSelectedElements(self, p):
        return {"elements": [{"elementId": {"guid": x}} for x in self.selection]}

    def _o_GetProfileAttributePreview(self, p):
        assert set(p) <= {"attributeIds", "imageWidth", "imageHeight", "backgroundColor"}
        return {"previewImages": [self.previews.get(a["attributeId"]["guid"], {"error": {"code": -1, "message": "none"}})
                                  for a in p["attributeIds"]]}

    def _o_GetAttributeFolderStructure(self, p):
        return {"attributeFolder": self.attribute_folders[p["attributeType"]]}

    def _o_GetAllClassificationSystems(self, p):
        return {"classificationSystems": self.classification_systems}

    def _o_GetAllClassificationsInSystem(self, p):
        return {"classificationItems": self.classification_items[p["classificationSystemId"]["guid"]]}

    def _o_GetClassificationsOfElements(self, p):
        """element["classification"]: the item GUID, None when unclassified, "error" when it cannot be read."""
        rows = []
        (system,) = p["classificationSystemIds"]
        for i in p["elements"]:
            item = self.elements[i["elementId"]["guid"]].get("classification")
            if item == "error":
                rows.append({"error": {"code": -1, "message": "no classification"}})
                continue
            cell = {"classificationSystemId": system["classificationSystemId"]}
            if item:
                cell["classificationItemId"] = {"guid": item}
            rows.append({"classificationIds": [{"classificationId": cell}]})
        return {"elementClassifications": rows}

    def _o_GetElementsRelatedToZones(self, p):
        want = p.get("elementTypes")
        out = []
        for z in p["zones"]:
            rel = self.zone_related.get(z["elementId"]["guid"])
            out.append({"error": {"code": -1, "message": "no zone"}} if rel is None else
                       {"elements": [{"elementId": {"guid": x}} for x in rel
                                     if not want or self.elements[x]["type"] in want]})
        return {"elementsRelatedToZones": out}
