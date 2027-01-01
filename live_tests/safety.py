"""Pin a local Archicad process and project before allowing model operations."""

from __future__ import annotations

import csv
import re
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PureWindowsPath

from .report import compare

PROJECT_MARKER = "MCP測試"
READ_TAPIR = frozenset({
    "GetProjectInfo", "GetCurrentWindowType", "GetStories", "GetElementsByType", "GetDetailsOfElements",
    "GetRelationsOfElements", "GetModelSummary", "GetAttributesByType", "GetPens", "GetCurrentPenTable", "GetPenTables", "GetBuildingMaterials",
    "GetUnusedAttributes", "GetMEPPreferenceTables", "GetNavigatorItemTree", "GetGridElements",
    "GetIFCTypeOfElements", "GetAllProperties", "GetPropertyValuesOfElements", "GetTypedPropertyValuesOfElements",
    "GetAddOnVersion", "GetLayers", "GetDatabases", "GetDatabaseIdFromNavigatorItemId",
    "GetSubelementsOfHierarchicalElements", "Get3DBoundingBoxes", "GetComposites", "GetDimensionData",
    "GetCategoryValuesOfElements", "GetContainingDatabases", "GetSnapPointsOfElements",
})
READ_OFFICIAL = frozenset({
    "API.GetPropertyIds", "API.GetPropertyValuesOfElements", "API.GetTypesOfElements",
    "API.GetAttributeFolderStructure", "API.GetAllClassificationSystems", "API.GetAllClassificationsInSystem",
    "API.GetElementsRelatedToZones", "API.GetProfileAttributePreview", "API.GetLayerAttributes",
    "API.GetTypesOfElements",
})
# Commands that need an approval. ChangeWindow changes no model data, but the runner leaves every window to the
# operator except where an approved apply switches the story or brings the floor plan back.
WRITES = frozenset({
    "ModifyZones", "ModifyTexts", "ModifyBeams", "ModifyLayers", "ModifyCurtainWalls", "SetPropertyValuesOfElements",
    "SetDetailsOfElements",
    "ExecuteCommands", "CreateWorksheets", "CreateLineElements", "CreateTexts", "CreateHatches", "CreateColumns", "CreateBeams",
    "CreateGridElements", "CreateMorphs", "CreateDrawings", "CreateSections", "CreateWallThicknessDimensions",
    "CreateAssociativeDimensions", "ChangeWindow",
})


@dataclass(frozen=True)
class Approval:
    """One request an approved preview may send. parameters is the exact request, or a function of the answers of the
    earlier requests of the same apply, for an identifier Archicad only gives then."""

    command: str
    parameters: object
    optional: bool = False
    any_window: bool = False  # the request follows one that leaves another window in front


class StopRun(Exception):
    """A failed safety check with a fixed, reportable message."""


def windows_archicad_pids() -> list[int]:
    if sys.platform != "win32":
        raise StopRun("目前只支援在 Windows 查核 Archicad 執行個體。")
    try:
        result = subprocess.run(["tasklist.exe", "/FO", "CSV", "/NH"], capture_output=True,
                                check=True, timeout=15)
        # Image name and PID are ASCII even when the surrounding output is localized.
        rows = list(csv.reader(result.stdout.decode("ascii", errors="replace").splitlines(), strict=True))
        if not rows or any(len(row) != 5 or not row[1].isascii() or not row[1].isdecimal() for row in rows):
            raise ValueError
        return [int(row[1]) for row in rows if row[0].casefold() == "archicad.exe"]
    except (OSError, ValueError, csv.Error, subprocess.SubprocessError):
        raise StopRun("無法確認 Windows 上的 Archicad 執行個體數量。") from None


class GuardedGateway:
    def __init__(self, gateway_factory, process_ids):
        self._factory = gateway_factory
        self._process_ids = process_ids
        self._gateway = None
        self._pid = None
        self.instance = None
        self._identity = None
        self._queue: list[Approval] = []
        self._answers: list = []
        self.write_dispatched = False  # a request that changes model data went out
        self.dry_run_dispatched = False  # a trial run, which Archicad rolls back, went out
        self.blocked = 0  # requests that were not approved
        self.calls = 0  # every command asked of Archicad through this gateway

    def _one_process(self) -> int:
        pids = self._process_ids()
        if len(pids) > 1:
            raise StopRun("有多個 Archicad 執行個體，已停止。")
        if not pids:
            raise StopRun("未偵測到 Archicad 執行個體，已停止。")
        return pids[0]

    def open(self) -> None:
        self._pid = self._one_process()
        self._gateway = self._factory()
        instances = self._gateway.discover()
        if len(instances) != 1:
            raise StopRun("連線探索未找到唯一的 Archicad 執行個體。")
        self.instance = instances[0]
        if (not self.instance.ready or self.instance.archicad_version != 28
                or not self.instance.build_number or self.instance.project_type != "solo"):
            raise StopRun("需要已儲存的 Archicad 28 單人專案，並可讀取 build 與 Tapir。")
        version = self.instance.tapir_version
        if (not isinstance(version, str) or not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}", version)
                or int(version.split(".", 1)[0]) < 3):
            raise StopRun("需要可辨識的 Tapir 3.0.0 以上版本。")
        self.check_anchor()

    @property
    def port(self) -> int:
        return self.instance.port

    def check_anchor(self) -> None:
        if self._one_process() != self._pid:
            raise StopRun("Archicad 執行個體已變更，已停止。")
        info = self._gateway.tapir(self.port, "GetProjectInfo", {})
        if info.get("isUntitled") is not False or info.get("isTeamwork") is not False:
            raise StopRun("需要已儲存的單人測試專案。")
        name, path, location = (info.get(key) for key in ("projectName", "projectPath", "projectLocation"))
        file_names = [PureWindowsPath(value).name for value in (name, path, location)
                      if isinstance(value, str) and PureWindowsPath(value).suffix.lower() == ".pln"]
        if (not file_names or len(set(n.casefold() for n in file_names)) != 1
                or PROJECT_MARKER not in file_names[0] or not (path or location)):
            raise StopRun("專案檔名必須可辨識，且含有「MCP測試」並以 .pln 結尾。")
        identity = (name, path, location)
        if self._identity is not None and self._identity != identity:
            raise StopRun("目前專案已變更，已停止。")
        if self._one_process() != self._pid:
            raise StopRun("Archicad 執行個體已變更，已停止。")
        self._identity = identity

    @contextmanager
    def approved(self, approvals):
        """Permit the listed requests, each once and in this order, and nothing else."""
        self.check_anchor()
        self.require_floor_plan()
        self._queue, self._answers = list(approvals), []
        try:
            yield
        finally:
            self._queue = []

    @property
    def pending(self) -> list[str]:
        """Approved requests that have not been sent."""
        return [a.command for a in self._queue if not a.optional]

    def require_floor_plan(self) -> None:
        if self.tapir(self.port, "GetCurrentWindowType", {})["currentWindowType"] != "FloorPlan":
            raise StopRun("請先在 Archicad 開啟測試模型的平面圖，再執行腳本。")

    def _take(self, command, parameters) -> Approval:
        while self._queue:
            approval = self._queue.pop(0)
            if approval.command == command:
                expected = approval.parameters
                if callable(expected):
                    expected = expected(self._answers)
                if compare(expected, parameters, 0.000001):
                    return approval
            if not approval.optional:
                break
        self._queue = []
        self.blocked += 1
        raise StopRun("Tapir 指令未經本次核准，已停止。")

    def tapir(self, port: int, command: str, parameters: dict | None = None) -> dict:
        if self._identity is None or port != self.port:
            raise StopRun("指令的連線與已確認的專案不同。")
        if command in READ_TAPIR:
            self.calls += 1
            return self._gateway.tapir(port, command, parameters)
        if command not in WRITES:
            self.blocked += 1
            raise StopRun("Tapir 指令未經本次核准，已停止。")
        approval = self._take(command, parameters)
        self.check_anchor()
        if not approval.any_window:
            self.require_floor_plan()
        if (parameters or {}).get("dryRun"):
            self.dry_run_dispatched = True
        elif command != "ChangeWindow":
            self.write_dispatched = True
        self.calls += 1
        answer = self._gateway.tapir(port, command, parameters)
        self._answers.append(answer)
        return answer

    def official(self, port: int, command: str, parameters: dict | None = None) -> dict:
        if self._identity is None or port != self.port or command not in READ_OFFICIAL:
            raise StopRun("官方 API 指令未經本次核准，已停止。")
        self.calls += 1
        return self._gateway.official(port, command, parameters)
