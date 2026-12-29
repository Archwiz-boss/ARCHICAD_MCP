"""Run declared scenarios against the existing tool implementations. Only the check of extra apply settings goes
through an in-process MCP server, because that refusal lives in the server's tool registration."""

from __future__ import annotations

import asyncio
import base64
import copy
from collections import Counter

from mcp.server.mcpserver.exceptions import ToolError

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.server import MODULES, build_server
from archicad_study_mcp.tools.instances import get_version_support_impl
from archicad_study_mcp.tools.registry import TOOL_POLICY

from .reader import MissingFixture, Reader
from .report import FAILED, MATCH, MISMATCH, SKIPPED, compare, project, public_value, vocabulary
from .safety import GuardedGateway, StopRun
from .scenarios import SCENARIOS, Scenario
from .writes import BY_TOOL, REJECTIONS, WRITE_CASES, PreviewRejection, Rejection, WriteCase

TOOLS = {name: getattr(module, f"{name}_impl") for module in MODULES for name in TOOL_POLICY
         if hasattr(module, f"{name}_impl")}
ALL_CASES = (*SCENARIOS, *REJECTIONS, *WRITE_CASES)
NOT_RUN = {
    "read": "本批沒有固定案例；目前標為通過的唯讀工具不在這次重測範圍。",
    "write": "需另補專用副本、核准後讀回及清理案例。",
    "visual": "涉及選取與畫面更新；需另有操作與觀察案例。",
}
PARTIAL_OR_OFFLINE = {
    "get_library_part_usage": "已涵蓋已放置物件；未使用庫件還要對照完整的庫件與引用範圍。",
    "get_unused_attributes": "已涵蓋一個人工建立的未使用圖層；各屬性的引用類型與掃描總數待補。",
    "get_mep_preference_tables": "已涵蓋一張管線表；風管、電纜架與無效列另建案例。",
    "get_profile_preview": "已核對官方 API 圖檔一致性；編輯器內的斷面外觀需人工核對。",
    "check_zone_area_definitions": "已涵蓋已知自訂面積值；內建面積的扣除規則與單位切換待補。",
    "check_walking_distance": "已涵蓋單一 Zone 與指定出口門；樓梯 Zone、通道、兩層牆與走不到的情況見人工步驟。",
    "apply_command_batch": "已涵蓋一筆修改加一個新元件、一道牆的絕對高程，以及不存在的樓層；刪除核准與 resultOf 見人工步驟。",
    "apply_green_material_write": "已涵蓋一個是／否欄位；過期標章的 allow_expired 見人工步驟。",
}
COVERED = {tool for case in ALL_CASES for tool in case.tools}
DEFERRED = {name: PARTIAL_OR_OFFLINE.get(name, NOT_RUN[access]) for name, access in TOOL_POLICY.items()
            if name not in COVERED or name in PARTIAL_OR_OFFLINE}


def call_tool(name, gw, params):
    return TOOLS[name](gw, gw.port, **params)


def apply_tool(name, gw, token):
    """An apply tool takes the port and the token of its preview only: the settings are those of the preview."""
    return TOOLS[name](gw, gw.port, token)


def refused(name, gw, token, phrase) -> bool:
    """Nothing is approved here, so a tool that tried to write would be stopped at the gateway and counted."""
    blocked = gw.blocked
    try:
        apply_tool(name, gw, token)
    except ArchicadDataError as exc:
        return gw.blocked == blocked and phrase.lower() in str(exc).lower()
    return False


def raw_elements(gw, kind, fields):
    for guid, row in Reader(gw).elements(kind, fields):
        yield guid, row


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


def check_walking_fixture(gw, case):
    """The expected distance holds for this geometry only."""
    read = Reader(gw)
    index = read.story(case.inputs["story"])[0]
    on_story = {kind: [(g, r) for g, r in read.elements(kind) if r["floorIndex"] == index]
                for kind in ("Zone", "Wall", "Door")}
    if [len(on_story[kind]) for kind in ("Zone", "Wall", "Door")] != [1, 1, 1]:
        raise MissingFixture("MCP-LIVE-03 應恰有一個 Zone、一道牆、一扇門。")
    zone, wall, door = (on_story[kind][0] for kind in ("Zone", "Wall", "Door"))
    outline = {(round(p["x"], 6), round(p["y"], 6)) for p in zone[1]["details"]["polygonOutline"]}
    w, d = wall[1]["details"], door[1]["details"]
    got = [w["begCoordinate"]["x"], w["begCoordinate"]["y"], w["endCoordinate"]["x"], w["endCoordinate"]["y"],
           w["begThickness"], d["width"], d["centerOffset"]]
    if (outline != {(0, 0), (10, 0), (10, 4), (0, 4)} or door[1]["id"] != "MCP-LIVE-EXIT"
            or d["ownerElementId"]["guid"].lower() != wall[0].lower()
            or any(abs(a - b) > 0.000001 for a, b in zip(got, [-0.2, 0, -0.2, 4, 0.2, 1.0, 1.5], strict=True))):
        raise MissingFixture("Zone、牆或門的尺寸與測試模型不同。")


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
        Reader(gw).story(case.inputs["story"])
    expected = case.expected
    if case.adapter == "no_gateway":
        result = get_version_support_impl()
    elif case.adapter == "profile":
        reference = profile_reference(gw, case)
        info, picture, fmt = call_tool(case.tool, gw, case.inputs)
        result = info | {"matches_official_image": (picture, fmt) == reference}
    else:
        if case.adapter == "zone_contents":
            expected = zone_reference(gw, case)
        elif case.adapter == "walking":
            check_walking_fixture(gw, case)
        inputs = case.inputs
        if case.adapter == "wall_guid":
            inputs = inputs | {"wall_guid": Reader(gw).one("Wall", inputs["wall_guid"])[0]}
        result = call_tool(case.tool, gw, inputs)
    row["observed"] = project(expected, select_fixture_rows(result, case.rows))
    return MATCH if compare(expected, row["observed"], case.tolerance) else MISMATCH


def fixture_state(case: WriteCase, read: Reader):
    """The plan of a write case in this project, with the model in its starting values."""
    plan = case.prepare(read)
    before = plan.state()
    if not compare(case.expected["before"], before, case.tolerance):
        raise MissingFixture("寫入目標的原值不符合案例；請準備乾淨副本。")
    return plan, before


def rejection_scenario(gw, case: Rejection, row):
    read = Reader(gw)
    source, target = BY_TOOL[case.preview_of], BY_TOOL[case.apply]
    plans = [fixture_state(source, read)]
    if target is not source and case.apply != "apply_command_batch":
        plans.append(fixture_state(target, read))
    plan = plans[0][0]
    with gw.approved(plan.dry_runs):
        preview = call_tool(source.preview, gw, plan.inputs)
    token = preview.get("plan_token")
    if not isinstance(token, str) or not token:
        row["reason"] = "預覽沒有給憑證。"
        return MISMATCH
    observed = row["observed"] = {}
    calls, blocked = gw.calls, gw.blocked
    if case.extra_settings:
        server = build_server(lambda: gw)
        try:
            asyncio.run(server.call_tool(case.apply, {"port": gw.port, "plan_token": token} | plan.inputs))
            observed["refused"] = False
        except ToolError as exc:
            observed["refused"] = case.expect in str(exc)
        observed["asked_archicad"] = gw.calls - calls
    else:
        observed["refused"] = refused(case.apply, gw, token, case.expect)
    observed["writes_sent"] = int(gw.write_dispatched) + gw.blocked - blocked
    observed["model_unchanged"] = all(compare(before, p.state(), 0.000001) for p, before in plans)
    return MATCH if compare(row["expected"], observed) else MISMATCH


def preview_rejection_scenario(gw, case: PreviewRejection, row):
    """Nothing is approved here: a trial run or a write would be stopped at the gateway, counted, and end the run."""
    read = Reader(gw)
    if case.absent_story in [int(story["index"]) for story in read.stories()["stories"]]:
        raise MissingFixture(f"專案有 index {case.absent_story} 的樓層。")

    def walls():
        return sorted(guid for guid, _ in read.elements("Wall", ["type"]))

    before, blocked = walls(), gw.blocked
    observed = row["observed"] = {}
    try:
        call_tool(case.preview, gw, case.inputs)
        observed["refused"] = False
    except ArchicadDataError as exc:
        observed["refused"] = case.expect in str(exc)
    observed["writes_sent"] = int(gw.write_dispatched) + int(gw.dry_run_dispatched) + gw.blocked - blocked
    observed["model_unchanged"] = walls() == before
    return MATCH if compare(row["expected"], observed) else MISMATCH


def show_required_story(gw, case: WriteCase, pause):
    """Creating on a story that is not shown can open a dialog in Archicad. The operator switches, not the script."""
    read = Reader(gw)
    index = read.story(case.story)[0]
    if read.shown_story() != index:
        if not pause(f"請在 Archicad 切到樓層 {case.story} 的平面圖，完成後按 Enter"):
            raise MissingFixture("操作者跳過此案例。")
        gw.check_anchor()
        gw.require_floor_plan()
        if read.shown_story() != index:
            raise MissingFixture(f"畫面上的樓層不是 {case.story}。")


def write_scenario(gw, case: WriteCase, row, confirm, pause):
    if case.min_tapir and tuple(map(int, gw.instance.tapir_version.split("."))) < case.min_tapir:
        raise MissingFixture("Tapir 版本低於此工具的需求。")
    if case.story:
        show_required_story(gw, case, pause)
    plan, before = fixture_state(case, Reader(gw))

    gw.check_anchor()
    observed = row["observed"] = {"before": before}
    with gw.approved(plan.dry_runs * (2 if case.stale else 1)):
        preview = call_tool(case.preview, gw, plan.inputs)
        second = call_tool(case.preview, gw, plan.inputs) if case.stale else None
    observed["preview"] = project(case.expected["preview"], preview)
    observed["after_preview"] = plan.state()
    token = preview.get("plan_token")
    if not compare(before, observed["after_preview"], case.tolerance):
        gw.blocked += 1  # a preview changed the model: stop the other cases
        row["reason"] = "預覽後讀回和原值不同。"
        return MISMATCH
    if (not isinstance(token, str) or not token or not plan.targets(preview)
            or not compare(case.expected["preview"], observed["preview"], case.tolerance)):
        row["reason"] = "預覽的目標或變更內容有差異。"
        return MISMATCH
    if not confirm(case, observed["preview"]):
        row["reason"] = "操作者沒有核准這份預覽。"
        return SKIPPED

    gw.check_anchor()
    if not compare(before, plan.state(), case.tolerance):
        row["reason"] = "核准前後目標的原始資料有變更，已停止套用。"
        return MISMATCH
    row["reason"] = "可能已變更測試副本。請檢查副本；腳本不存檔或自動復原。"
    with gw.approved(plan.writes):
        answer = apply_tool(case.tool, gw, token)
        unsent = gw.pending
    gw.check_anchor()
    observed["after"] = plan.state()
    observed["apply_success"] = answer.get("success")
    observed["write_failed"] = len(answer.get("write_failed") or [])
    if "apply" in case.expected:
        observed["apply"] = project(case.expected["apply"], answer)
    if not gw.write_dispatched or unsent or observed["write_failed"]:
        return FAILED
    if (not compare(case.expected["after"], observed["after"], case.tolerance) or answer.get("success") is not True
            or ("apply" in case.expected and not compare(case.expected["apply"], observed["apply"]))):
        return MISMATCH
    observed["token_reuse_refused"] = refused(case.tool, gw, token, "plan_token is used")
    gw.check_anchor()
    if not observed["token_reuse_refused"]:
        row["reason"] = "同一張憑證第二次套用沒有被拒絕。"
        return MISMATCH
    if case.stale:
        observed["stale_token_refused"] = (refused(case.tool, gw, second.get("plan_token"), "preview again")
                                           and compare(observed["after"], plan.state(), case.tolerance))
        if not observed["stale_token_refused"]:
            row["reason"] = "模型改變後，改變前的預覽沒有被拒絕。"
            return MISMATCH
    row["reason"] = "變更留在未存檔的測試副本。"
    return MATCH


def initial_row(case) -> dict:
    if isinstance(case, Scenario):
        inputs, expected, tolerance = copy.deepcopy(case.inputs), copy.deepcopy(case.expected), case.tolerance
    elif isinstance(case, PreviewRejection):
        inputs, tolerance = copy.deepcopy(case.inputs), 0.0
        expected = {"refused": True, "writes_sent": 0, "model_unchanged": True}
    elif isinstance(case, Rejection):
        inputs = {"preview": BY_TOOL[case.preview_of].preview, "apply": case.apply}
        expected = {"refused": True, "writes_sent": 0, "model_unchanged": True}
        if case.extra_settings:
            expected["asked_archicad"] = 0
        tolerance = 0.0
    else:
        inputs, tolerance = copy.deepcopy(case.inputs), case.tolerance
        expected = copy.deepcopy(case.expected)
        expected.update(after_preview=copy.deepcopy(expected["before"]), apply_success=True, write_failed=0,
                        token_reuse_refused=True)
        if case.stale:
            expected["stale_token_refused"] = True
    return {"id": case.id, "tools": case.tools, "preconditions": case.preconditions, "input": inputs,
            "oracle": case.oracle, "tolerance": tolerance, "expected": expected, "observed": None,
            "status": SKIPPED, "reason": None, "wrote": False, "cleanup": None}


def run(gateway_factory, process_ids, *, date, commit, selected=(), write=False, confirm=None, pause=None,
        cases=ALL_CASES):
    guard = GuardedGateway(gateway_factory, process_ids)
    rows = [initial_row(case) for case in cases]
    report = {"schema_version": 2, "date": date, "commit": commit,
              "environment": {"archicad": None, "build": None, "tapir": None},
              "stop_reason": None, "scenarios": rows, "deferred_tools": DEFERRED}
    for case, row in zip(cases, rows):
        if selected and not set(selected).intersection(case.tools):
            row["reason"] = "本次未選擇此案例。"
        elif not isinstance(case, Scenario) and not write:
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
        guard.write_dispatched = guard.dry_run_dispatched = False
        blocked = guard.blocked
        try:
            guard.check_anchor()
            guard.require_floor_plan()
            if isinstance(case, WriteCase):
                row["status"] = write_scenario(guard, case, row, confirm or (lambda *_: False),
                                               pause or (lambda *_: False))
            elif isinstance(case, PreviewRejection):
                row["status"] = preview_rejection_scenario(guard, case, row)
            elif isinstance(case, Rejection):
                row["status"] = rejection_scenario(guard, case, row)
            else:
                row["status"] = read_scenario(guard, case, row)
            guard.check_anchor()
        except MissingFixture as exc:
            row.update(status=FAILED if guard.write_dispatched else SKIPPED, reason=str(exc))
        except StopRun as exc:
            report["stop_reason"] = str(exc)
            row.update(status=FAILED if row["observed"] is not None else SKIPPED, reason=str(exc))
        except KeyboardInterrupt:
            report["stop_reason"] = "操作者已中止。"
            row.update(status=FAILED, reason=report["stop_reason"])
        except Exception:
            row.update(status=FAILED, reason="工具或獨立讀值失敗。記錄省略底層例外中的模型資料。")
        # A tool may turn the gateway's refusal into its own error, so the counter decides, not the exception.
        unsafe = guard.blocked > blocked or (guard.write_dispatched and row["status"] != MATCH) or (
            guard.dry_run_dispatched and row["status"] == FAILED)
        if unsafe:
            report["stop_reason"] = "寫入結果未確認，請檢查測試副本。其餘案例已停止。"
            row["reason"] = report["stop_reason"]
        if guard.write_dispatched:
            row.update(wrote=True, cleanup=case.cleanup)
        allowed = vocabulary(row["expected"])
        row["observed"] = public_value(row["observed"], allowed)
    return report
