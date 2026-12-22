"""Archicad / Tapir version support matrix.

This is the single source of truth for which Archicad versions this server
claims to support. Docs (docs/version-support.md) and tests read it from here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SupportStatus = Literal["supported", "unsupported", "unknown"]

# Archicad versions this project targets. Tapir publishes Add-On builds for
# Archicad 25-29 on Windows and macOS (see Tapir README, "archicad-versions").
SUPPORTED_ARCHICAD_VERSIONS: tuple[int, ...] = (25, 26, 27, 28, 29)

# Lowest Tapir release this project is written against. Older Tapir builds may
# lack commands; the server reports that instead of failing silently.
MIN_TAPIR_VERSION = "3.0.0"

# Each Archicad version is verified on real hardware separately. "offline"
# means only unit tests have run; it is NOT a claim that the version works.
VerificationLevel = Literal["offline", "live-windows", "live-macos", "live-both"]
VERIFICATION: dict[int, VerificationLevel] = {v: "offline" for v in SUPPORTED_ARCHICAD_VERSIONS}

# Lowest Archicad version of the Tapir and official JSON API ("API.") commands this server uses, for commands that
# need more than Archicad 25. Sources: the Tapir command documentation shipped with multiconn_archicad 0.11.2, and
# the per-version command lists in Graphisoft's `archicad` Python packages. The gateway
# enforces it for every call, so a tool cannot reach an unavailable command.
COMMAND_MIN_ARCHICAD: dict[str, int] = {
    "GetRelationsOfElements": 26,
    "GetGridElements": 26,
    "CreateGridElements": 26,
    "GetUnusedAttributes": 27,
    "GetDrawingContentBoxes": 27,
    "GetMEPPreferenceTables": 28,
    "API.GetAttributeFolderStructure": 27,
}

# The same requirement seen from the tools, for get_version_support and the docs. Tools not listed work with
# every supported version as far as the documentation says. tests/test_versions.py derives this from the code.
TOOL_MIN_ARCHICAD: dict[str, int] = {
    "check_wall_orientation": 26,
    "count_openings_by_zone": 26,
    "get_zone_takeoff": 26,
    "get_exterior_openings_by_zone": 26,
    "find_tall_walls": 26,
    "get_grids": 26,
    "preview_create_grids": 26,
    "apply_create_grids": 26,
    "check_walking_distance": 26,
    "get_unused_attributes": 27,
    "get_mep_preference_tables": 28,
    "get_attribute_folders": 27,
}


class ArchicadVersionError(RuntimeError):
    """The running Archicad is too old for a command."""


def require_command_version(command: str, archicad_version: int | None) -> None:
    """Raise if the command needs a newer Archicad. An unreadable version is let through to Archicad."""
    need = COMMAND_MIN_ARCHICAD.get(command)
    if need is not None and archicad_version is not None and archicad_version < need:
        raise ArchicadVersionError(
            f"This needs Archicad {need} or later (command {command}); "
            f"the connected Archicad is {archicad_version}. Nothing was changed by this command.")


@dataclass(frozen=True)
class VersionCheck:
    archicad_version: int | None
    status: SupportStatus
    verification: VerificationLevel | None
    message: str


def check_archicad_version(version: int | None) -> VersionCheck:
    """Classify an Archicad major version against the support matrix."""
    if version is None:
        return VersionCheck(None, "unknown", None, "Archicad version could not be read.")
    if version in SUPPORTED_ARCHICAD_VERSIONS:
        level = VERIFICATION[version]
        note = "" if level != "offline" else " Not yet verified on a live Archicad; treat results with care."
        return VersionCheck(version, "supported", level, f"Archicad {version} is in the support matrix.{note}")
    return VersionCheck(
        version,
        "unsupported",
        None,
        f"Archicad {version} is outside the support matrix "
        f"({SUPPORTED_ARCHICAD_VERSIONS[0]}-{SUPPORTED_ARCHICAD_VERSIONS[-1]}).",
    )


def _parse(v: str) -> tuple[int, ...]:
    parts = []
    for p in v.split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def tapir_meets_minimum(tapir_version: str | None) -> bool | None:
    """True/False if comparable, None if the version is missing."""
    if not tapir_version:
        return None
    return _parse(tapir_version) >= _parse(MIN_TAPIR_VERSION)
