"""Archicad connection layer.

All Archicad access goes through `ArchicadGateway`. Tools never talk to
`multiconn_archicad` directly, so tests can inject a fake gateway and the
server stays runnable without Archicad installed.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from archicad_study_mcp.versions import require_command_version

log = logging.getLogger(__name__)


@dataclass
class InstanceInfo:
    port: int
    ready: bool
    archicad_version: int | None = None
    build_number: int | None = None
    tapir_version: str | None = None
    project_name: str | None = None
    project_type: str | None = None  # solo | teamwork | untitled
    problem: str | None = None  # why the instance is not ready
    extras: dict[str, Any] = field(default_factory=dict)


class ArchicadGateway(Protocol):
    def discover(self) -> list[InstanceInfo]: ...

    def tapir(self, port: int, command: str, parameters: dict | None = None) -> dict[str, Any]: ...

    def official(self, port: int, command: str, parameters: dict | None = None) -> dict[str, Any]: ...


class MultiConnGateway:
    """Gateway backed by multiconn_archicad (Tapir + official JSON API)."""

    def __init__(self) -> None:
        from multiconn_archicad import MultiConn

        self._mc = MultiConn()

    def discover(self) -> list[InstanceInfo]:
        from multiconn_archicad import ProductInfo, SoloProjectID, TapirInfo, TeamworkProjectID

        self._mc.refresh.all_ports()
        self._mc.connect.all()
        out: list[InstanceInfo] = []
        for port, header in self._mc.open_port_headers.items():
            info = InstanceInfo(port=int(port), ready=False)
            product = header.product_info
            if not isinstance(product, ProductInfo):
                info.problem = f"unresponsive: {getattr(product, 'message', product)}"
                out.append(info)
                continue
            info.archicad_version = product.version
            info.build_number = product.buildNumber
            tapir = header.tapir_info
            if not isinstance(tapir, TapirInfo) or not tapir.is_installed or not tapir.version:
                info.problem = "missing_tapir"
                out.append(info)
                continue
            info.tapir_version = tapir.version
            pid = header.archicad_id
            if isinstance(pid, TeamworkProjectID):
                info.project_type = "teamwork"
            elif isinstance(pid, SoloProjectID):
                info.project_type = "solo"
            else:
                info.project_type = "untitled"
            info.project_name = getattr(pid, "projectName", None)
            info.ready = True
            out.append(info)
        return out

    def _header(self, port: int):
        from multiconn_archicad import Port

        try:
            return self._mc.open_port_headers[Port(port)]
        except KeyError:
            raise LookupError(f"Port {port} is not an active Archicad connection. Call list_archicad_instances first.")

    def tapir(self, port: int, command: str, parameters: dict | None = None) -> dict[str, Any]:
        header = self._header(port)
        require_command_version(command, getattr(header.product_info, "version", None))
        return header.core.post_tapir_command(command, parameters)

    def official(self, port: int, command: str, parameters: dict | None = None) -> dict[str, Any]:
        header = self._header(port)
        require_command_version(command, getattr(header.product_info, "version", None))
        return header.core.post_command(command, parameters)
