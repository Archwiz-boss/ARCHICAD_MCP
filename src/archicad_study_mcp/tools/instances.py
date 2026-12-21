"""Discovery tools: which Archicad instances are running and are they supported."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Callable

from mcp.types import ToolAnnotations

from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.registry import annotations_for
from archicad_study_mcp.versions import (
    MIN_TAPIR_VERSION,
    SUPPORTED_ARCHICAD_VERSIONS,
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
        "note": "'offline' means only unit tests ran for that version; it is not a live-verified claim.",
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def list_archicad_instances() -> dict[str, Any]:
        """List running Archicad instances with their port, Archicad version, Tapir version,
        project name and whether this server supports them. Call this first."""
        return list_archicad_instances_impl(gateway_provider())

    def get_version_support() -> dict[str, Any]:
        """Return the Archicad versions this server targets, the minimum Tapir version,
        and how far each version has been verified."""
        return get_version_support_impl()

    for fn, title in (
        (list_archicad_instances, "List Archicad Instances"),
        (get_version_support, "Get Version Support Matrix"),
    ):
        server.add_tool(
            fn,
            name=fn.__name__,
            title=title,
            annotations=ToolAnnotations(**annotations_for(fn.__name__), openWorldHint=False),
        )
    return [list_archicad_instances.__name__, get_version_support.__name__]
