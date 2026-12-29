"""Run declared scenarios against the existing tool implementations, without an MCP server."""

from __future__ import annotations

import base64
import copy
from collections import Counter

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import checks, consistency, edits, library, official, review, sheets, structure
from archicad_study_mcp.tools.registry import TOOL_POLICY

from .report import FAILED, MATCH, MISMATCH, SKIPPED, compare, project, public_value, vocabulary
from .safety import GuardedGateway, StopRun
from .scenarios import SCENARIOS, Scenario

MODULES = (checks, consistency, edits, library, official, review, sheets, structure)
TOOLS = {name: getattr(module, f"{name}_impl") for module in MODULES for name in TOOL_POLICY
         if hasattr(module, f"{name}_impl")}
NOT_RUN = {
    "read": "首批優先核對已有獨立預期值的案例；此工具需另補固定輸入與對照值。",
    "write": "需另補專用副本、核准後讀回及清理案例。",
    "visual": "涉及選取、畫面更新或試執行；需另有操作與觀察案例。",
}
PARTIAL_OR_OFFLINE = {
    "get_version_support": "回傳 repo 的版本宣告，屬於現有離線測試範圍。",
    "get_library_part_usage": "已涵蓋已放置物件；未使用庫件還要對照完整的庫件與引用範圍。",
    "get_unused_attributes": "已涵蓋一個人工建立的未使用圖層；各屬性的引用類型與掃描總數待補。",
    "get_mep_preference_tables": "已涵蓋一張管線表；風管、電纜架與無效列另建案例。",
    "get_profile_preview": "已核對官方 API 圖檔一致性；編輯器內的斷面外觀需人工核對。",
    "check_zone_area_definitions": "已涵蓋已知自訂面積值；內建面積的扣除規則與單位切換待補。",
}
COVERED = {tool for scenario in SCENARIOS for tool in scenario.tools}
DEFERRED = {name: PARTIAL_OR_OFFLINE.get(name, NOT_RUN[access]) for name, access in TOOL_POLICY.items()
            if name not in COVERED or name in PARTIAL_OR_OFFLINE}


class MissingFixture(Exception):
    """A known fixture prerequisite is absent."""


def call_tool(name, gw, params):
    return TOOLS[name](gw, gw.port, **params)


def apply_tool(name, gw, token):
    """An apply tool takes the port and the token of its preview only: the settings are those of the preview."""
    return TOOLS[name](gw, gw.port, token)


def reuse_refused(name, gw, token) -> bool:
    """The token is single-use. No write is approved here, so a second write would stop the run at the gateway."""
    try:
        apply_tool(name, gw, token)
    except ArchicadDataError:
        return True
    return False


def raw_elements(gw, kind, fields):
    result = gw.tapir(gw.port, "GetElementsByType", {"elementType": kind})
    if result.get("cancelled"):
        raise ValueError("incomplete enumeration")
    elements = result["elements"]
    for start in range(0, len(elements), 100):
        batch = elements[start:start + 100]
        details = read_details(gw, batch, fields)
        for item, detail in zip(batch, details, strict=True):
            yield item["elementId"]["guid"], detail


def raw_detail(gw, guid, fields):
    (row,) = read_details(gw, [{"elementId": {"guid": guid}}], fields)
    return row


def read_details(gw, elements, fields):
    result = gw.tapir(gw.port, "GetDetailsOfElements", {"elements": elements, "fields": fields})
    rows = result["detailsOfElements"]
    if result.get("cancelled") or any("error" in row for row in rows):
        raise ValueError("detail not available")
    return rows


def profile_reference(gw, case):
    params = case.inputs
    heads = gw.tapir(gw.port, "GetAttributesByType", {"attributeType": "Profile"})["attributes"]
    found = [row["attributeId"] for row in heads if row["name"] == params["profile"]]
    if len(found) != 1:
        raise MissingFixture("找不到唯一的測試斷面。")
    response = gw.official(gw.port, "API.GetProfileAttributePreview", {
        "attributeIds": [{"attributeId": found[0]}], "imageWidth": params["width"], "imageHeight": params["height"],
        "backgroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
    })
    (item,) = response["previewImages"]
    content = item["image"]["content"]
    payload = content.split(",", 1)[1] if content.startswith("data:") else content
    image = base64.b64decode(payload, validate=True)
    signatures = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg", b"GIF87a": "gif", b"GIF89a": "gif"}
    fmt = next(kind for sig, kind in signatures.items() if image.startswith(sig))
    return image, fmt


def zone_reference(gw, case):
    stories = gw.tapir(gw.port, "GetStories", {})["stories"]
    (story,) = [row["index"] for row in stories if row["name"] == case.inputs["story"]]
    zones = [(guid, row["details"]["numberStr"]) for guid, row in raw_elements(gw, "Zone", ["floorIndex", "details"])
             if row["floorIndex"] == story]
    if len(zones) != case.expected["zone_count"]:
        raise MissingFixture("測試樓層的 Zone 數與案例前置條件不同。")
    result = gw.official(gw.port, "API.GetElementsRelatedToZones", {
        "zones": [{"elementId": {"guid": guid}} for guid, _ in zones], "elementTypes": ["Wall"],
    })["elementsRelatedToZones"]
    if len(result) != len(zones):
        raise ValueError("zone reference read not aligned")
    hits = Counter()
    expected = copy.deepcopy(case.expected)
    expected["zones"] = []
    for (_, number), row in zip(zones, result):
        ids = [record["elementId"]["guid"].lower() for record in row["elements"]]
        hits.update(set(ids))
        expected["zones"].append({"number": number, "counts": {"Wall": len(ids)} if ids else {}})
    expected["distinct_elements"] = {"Wall": len(hits)} if hits else {}
    expected["elements_in_more_than_one_zone"] = sum(n > 1 for n in hits.values())
    if not compare(case.expected, expected):
        raise MissingFixture("官方 API 讀到的 Zone 與邊界牆關係不符合測試模型設定。")
    return expected


def select_fixture_rows(result, rules):
    result = copy.deepcopy(result)
    for path, (key, labels) in rules.items():
        parent = result
        parts = path.split(".")
        for part in parts[:-1]:
            if isinstance(parent, list) and int(part) < len(parent):
                parent = parent[int(part)]
            elif isinstance(parent, dict):
                parent = parent.get(part)
            else:
                break
        if isinstance(parent, dict) and isinstance(parent.get(parts[-1]), list):
            rows = parent[parts[-1]]
            parent[parts[-1]] = [row for label in labels for row in rows if row.get(key) == label]
    return result


def read_scenario(gw, case, row):
    if "story" in case.inputs:
        stories = gw.tapir(gw.port, "GetStories", {})["stories"]
        if sum(story["name"] == case.inputs["story"] for story in stories) != 1:
            raise MissingFixture("缺少唯一的測試樓層。")
    expected = case.expected
    if case.adapter == "profile":
        reference = profile_reference(gw, case)
        info, picture, fmt = call_tool(case.tool, gw, case.inputs)
        result = info | {"matches_official_image": (picture, fmt) == reference}
    else:
        if case.adapter == "zone_contents":
            expected = zone_reference(gw, case)
        result = call_tool(case.tool, gw, case.inputs)
    row["observed"] = project(expected, select_fixture_rows(result, case.rows))
    return MATCH if compare(expected, row["observed"], case.tolerance) else MISMATCH


def write_scenario(gw, case, row, confirm):
    kind, target, prop = case.target
    targets = [(guid, detail) for guid, detail in raw_elements(gw, kind, ["id", "floorIndex", "details", "hotlinkId"])
               if detail["id"] == target]
    story = [s["index"] for s in gw.tapir(gw.port, "GetStories", {})["stories"] if s["name"] == case.inputs["story"]]
    if len(targets) != 1 or len(story) != 1:
        raise MissingFixture("找不到唯一的寫入目標或測試樓層。")
    guid, detail = targets[0]
    before = detail["details"][prop]
    if (detail["floorIndex"] != story[0] or detail.get("hotlinkId") or detail["details"].get("relativeTopStory")
            or not compare(case.expected["before"], before, case.tolerance)):
        raise MissingFixture("寫入目標的樓層、連結或原值不符合案例；請準備乾淨副本。")

    gw.check_anchor()
    observed = row["observed"] = {"before": before}
    preview = call_tool(case.preview, gw, case.inputs)
    plan = preview["plan"]
    expected_plan = [case.expected["preview"]]
    observed["preview"] = project(expected_plan, plan)
    observed["after_preview"] = raw_detail(gw, guid, ["details"])["details"][prop]
    if (preview.get("preview_only") is not True or preview.get("skipped")
            or not isinstance(preview.get("plan_token"), str) or not preview["plan_token"]
            or [item.get("guid") for item in plan] != [guid]
            or not compare(expected_plan, observed["preview"], case.tolerance)
            or not compare(before, observed["after_preview"], case.tolerance)):
        row["reason"] = "預覽的目標、變更內容或預覽後讀回有差異。"
        return MISMATCH
    if not confirm(case, observed["preview"]):
        row["reason"] = "操作者沒有核准這份預覽。"
        return SKIPPED

    gw.check_anchor()
    if raw_detail(gw, guid, ["id", "floorIndex", "details", "hotlinkId"]) != detail:
        row["reason"] = "核准前後目標的原始資料有變更，已停止套用。"
        return MISMATCH
    command, key = {"Zone": ("ModifyZones", "zonesWithDetails"), "Text": ("ModifyTexts", "textsWithDetails")}[kind]
    payload = {key: [{"elementId": {"guid": guid}, prop: case.expected["after"]}]}
    row["reason"] = "可能已變更測試副本。請檢查副本；腳本不存檔或自動復原。"
    response = gw.apply(lambda: apply_tool(case.tool, gw, preview["plan_token"]), command, payload)
    gw.check_anchor()
    observed["after"] = raw_detail(gw, guid, ["details"])["details"][prop]
    observed["tool_attempted"] = response.get("attempted")
    observed["tool_write_failed"] = len(response.get("write_failed", []))
    if not gw.write_dispatched or response.get("attempted") != 1 or response.get("write_failed"):
        return FAILED
    if not compare(case.expected["after"], observed["after"], case.tolerance) or response.get("success") is not True:
        return MISMATCH
    observed["token_reuse_refused"] = reuse_refused(case.tool, gw, preview["plan_token"])
    gw.check_anchor()
    if not observed["token_reuse_refused"]:
        row["reason"] = "同一張憑證第二次套用沒有被拒絕。"
        return MISMATCH
    row["reason"] = "變更留在未存檔的測試副本。"
    return MATCH


def initial_row(case: Scenario) -> dict:
    inputs = copy.deepcopy(case.inputs)
    expected = copy.deepcopy(case.expected)
    if case.preview:
        inputs["target_element_id"] = case.target[1]
        expected["preview"] = [expected["preview"]]
        expected.update(after_preview=expected["before"], tool_attempted=1, tool_write_failed=0,
                        token_reuse_refused=True)
    return {"id": case.tool, "tools": case.tools, "preconditions": case.preconditions, "input": inputs,
            "oracle": case.oracle, "tolerance": case.tolerance, "expected": expected, "observed": None,
            "status": SKIPPED, "reason": None}


def run(gateway_factory, process_ids, *, date, commit, selected=(), write=False, confirm=None, cases=SCENARIOS):
    guard = GuardedGateway(gateway_factory, process_ids)
    rows = [initial_row(case) for case in cases]
    report = {"schema_version": 1, "date": date, "commit": commit,
              "environment": {"archicad": None, "build": None, "tapir": None},
              "stop_reason": None, "scenarios": rows, "deferred_tools": DEFERRED}
    for case, row in zip(cases, rows):
        if selected and not set(selected).intersection(case.tools):
            row["reason"] = "本次未選擇此案例。"
        elif case.preview and not write:
            row["reason"] = "寫入案例需要 --write。"

    if not any(row["reason"] is None for row in rows):
        return report
    try:
        guard.open()
    except StopRun as exc:
        report["stop_reason"] = str(exc)
    except KeyboardInterrupt:
        report["stop_reason"] = "操作者已中止。"
    except Exception:
        report["stop_reason"] = "無法讀取連線資訊或安全閘門所需的專案資料。"

    instance = guard.instance
    if instance is not None:
        report["environment"] = {
            "archicad": instance.archicad_version if type(instance.archicad_version) is int else None,
            "build": instance.build_number if type(instance.build_number) is int else None,
            "tapir": instance.tapir_version if isinstance(instance.tapir_version, str)
            and instance.tapir_version.isascii() and instance.tapir_version.replace(".", "").isdigit() else None,
        }
    for case, row in zip(cases, rows):
        if row["reason"] is not None:
            continue
        if report["stop_reason"]:
            row["reason"] = report["stop_reason"]
            continue
        guard.write_dispatched = False
        try:
            guard.check_anchor()
            guard.require_floor_plan()
            if case.preview:
                row["status"] = write_scenario(guard, case, row, confirm or (lambda *_: False))
            else:
                row["status"] = read_scenario(guard, case, row)
            guard.check_anchor()
        except MissingFixture as exc:
            row.update(status=SKIPPED, reason=str(exc))
        except StopRun as exc:
            report["stop_reason"] = str(exc)
            row.update(status=FAILED if row["observed"] is not None else SKIPPED, reason=str(exc))
        except KeyboardInterrupt:
            report["stop_reason"] = "操作者已中止。"
            row.update(status=FAILED, reason=report["stop_reason"])
        except Exception:
            row.update(status=FAILED, reason="工具或獨立讀值失敗。記錄省略底層例外中的模型資料。")
        if guard.write_dispatched and row["status"] != MATCH:
            report["stop_reason"] = "寫入結果未確認，請檢查測試副本。其餘案例已停止。"
            row["reason"] = report["stop_reason"]
        allowed = vocabulary(row["expected"])
        row["observed"] = public_value(row["observed"], allowed)
    return report
