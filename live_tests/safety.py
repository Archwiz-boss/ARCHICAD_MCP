"""Pin a local Archicad process and project before allowing model operations."""

from __future__ import annotations

import csv
import re
import subprocess
import sys
from pathlib import PureWindowsPath

PROJECT_MARKER = "MCP測試"
READ_TAPIR = frozenset({
    "GetProjectInfo", "GetCurrentWindowType", "GetStories", "GetElementsByType", "GetDetailsOfElements",
    "GetRelationsOfElements", "GetModelSummary", "GetAttributesByType", "GetBuildingMaterials",
    "GetUnusedAttributes", "GetMEPPreferenceTables", "GetNavigatorItemTree", "GetGridElements",
    "GetIFCTypeOfElements", "GetAllProperties", "GetPropertyValuesOfElements", "GetTypedPropertyValuesOfElements",
})
READ_OFFICIAL = frozenset({
    "API.GetPropertyIds", "API.GetPropertyValuesOfElements", "API.GetTypesOfElements",
    "API.GetAttributeFolderStructure", "API.GetAllClassificationSystems", "API.GetAllClassificationsInSystem",
    "API.GetElementsRelatedToZones", "API.GetProfileAttributePreview",
})
WRITES = frozenset({"ModifyZones", "ModifyTexts"})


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
        self._approved_write = None
        self.write_dispatched = False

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

    def apply(self, operation, command: str, parameters: dict):
        """Permit exactly one request matching the checked and confirmed preview."""
        self.check_anchor()
        self.require_floor_plan()
        self._approved_write = (command, parameters)
        try:
            return operation()
        finally:
            self._approved_write = None

    def require_floor_plan(self) -> None:
        if self.tapir(self.port, "GetCurrentWindowType", {})["currentWindowType"] != "FloorPlan":
            raise StopRun("請先在 Archicad 開啟測試模型的平面圖，再執行腳本。")

    def tapir(self, port: int, command: str, parameters: dict | None = None) -> dict:
        if self._identity is None or port != self.port:
            raise StopRun("指令的連線與已確認的專案不同。")
        if command in READ_TAPIR:
            return self._gateway.tapir(port, command, parameters)
        if command in WRITES and self._approved_write == (command, parameters):
            self._approved_write = None
            self.check_anchor()
            self.require_floor_plan()
            self.write_dispatched = True
            return self._gateway.tapir(port, command, parameters)
        raise StopRun("Tapir 指令未經本次核准，已停止。")

    def official(self, port: int, command: str, parameters: dict | None = None) -> dict:
        if self._identity is None or port != self.port or command not in READ_OFFICIAL:
            raise StopRun("官方 API 指令未經本次核准，已停止。")
        return self._gateway.official(port, command, parameters)
