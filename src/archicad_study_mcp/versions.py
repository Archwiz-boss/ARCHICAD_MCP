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
