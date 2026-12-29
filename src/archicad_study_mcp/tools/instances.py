"""Discovery tools: which Archicad instances are running and are they supported."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Callable

from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.versions import (
    LIVE_TOOLS,
    MIN_TAPIR_VERSION,
    SUPPORTED_ARCHICAD_VERSIONS,
    TOOL_MIN_ARCHICAD,
    VERIFICATION,
    check_archicad_version,
    tapir_meets_minimum,
)


def list_archicad_instances_impl(gateway: ArchicadGateway) -> dict[str, Any]:
    instances = []
    for info in gateway.discover():
        row = asdict(info)
        row.pop("extras", None)
        vc = check_archicad_version(info.archicad_version)
        row["support"] = vc.status
        row["verification"] = vc.verification
        row["support_message"] = vc.message
        if vc.status == "supported":
            row["unavailable_tools"] = {t: f"needs Archicad {v}+" for t, v in sorted(TOOL_MIN_ARCHICAD.items())
                                        if info.archicad_version < v}
        ok = tapir_meets_minimum(info.tapir_version)
        if ok is False:
            row["tapir_warning"] = (
                f"Tapir {info.tapir_version} is older than {MIN_TAPIR_VERSION}; some workflows may fail. "
                "Ask the user to update Tapir."
            )
        instances.append(row)
    return {
        "instances": instances,
        "ready_count": sum(1 for r in instances if r["ready"]),
        "hint": "Pass the 'port' of the instance you want to work on to every other tool.",
    }


def get_version_support_impl() -> dict[str, Any]:
    return {
        "archicad_versions": list(SUPPORTED_ARCHICAD_VERSIONS),
        "min_tapir_version": MIN_TAPIR_VERSION,
        "verification": {str(k): v for k, v in VERIFICATION.items()},
        "tools_needing_newer_archicad": dict(sorted(TOOL_MIN_ARCHICAD.items())),
        "live_tool_results": {str(v): {k: sorted(t for t, x in tools.items() if x == k)
                                       for k in ("passed", "ran", "retest")} for v, tools in LIVE_TOOLS.items()},
        "note": "live_tool_results: passed = checked on a live Archicad; ran = worked, values not checked; retest = "
                "failed or changed since, so offline-tested only. 'offline' means only unit tests ran for that version; it is not a live-verified claim.",
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def list_archicad_instances() -> dict[str, Any]:
        """Open-source Archwiz Bridge tool: list running Archicad instances with their port, Archicad version, Tapir version,
        project name and whether this server supports them. Call this first."""
        return list_archicad_instances_impl(gateway_provider())

    def get_version_support() -> dict[str, Any]:
        """Return the Archicad versions this server targets, the minimum Tapir version,
        and how far each version has been verified."""
        return get_version_support_impl()

    return add_tools(server, [
        (list_archicad_instances, "List Archicad Instances"),
        (get_version_support, "Get Version Support Matrix"),
    ])
