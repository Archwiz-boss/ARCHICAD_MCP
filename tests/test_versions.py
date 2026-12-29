import re
from pathlib import Path

import pytest

from archicad_study_mcp.versions import (
    SUPPORTED_ARCHICAD_VERSIONS,
    TOOL_MIN_ARCHICAD,
    VERIFICATION,
    ArchicadVersionError,
    check_archicad_version,
    tapir_meets_minimum,
)


def test_matrix_covers_25_to_29():
    assert SUPPORTED_ARCHICAD_VERSIONS == (25, 26, 27, 28, 29)
    assert set(VERIFICATION) == set(SUPPORTED_ARCHICAD_VERSIONS)


def test_check_supported_and_unsupported():
    assert check_archicad_version(28).status == "supported"
    assert check_archicad_version(24).status == "unsupported"
    assert check_archicad_version(None).status == "unknown"


def test_offline_versions_say_so():
    vc = check_archicad_version(25)
    if vc.verification == "offline":
        assert "Not yet verified" in vc.message


def test_live_results_name_every_tool_once():
    from archicad_study_mcp.tools.registry import TOOL_POLICY
    from archicad_study_mcp.versions import LIVE_TOOLS

    for version, tools in LIVE_TOOLS.items():
        assert VERIFICATION[version] != "offline" and set(tools) == set(TOOL_POLICY)
        if "retest" in tools.values():
            assert VERIFICATION[version] == "partial-windows"
            assert "Only part of the tools" in check_archicad_version(version).message
        page = (Path(__file__).parents[1] / "docs" / "version-support.md").read_text(encoding="utf-8")
        section = {"passed": "### 通過", "ran": "### 可執行", "retest": "### 待重測"}
        for result, head in section.items():
            text = page.split(head, 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
            assert set(re.findall(r"`(\w+)`", text)) == {t for t, x in tools.items() if x == result}, result
            assert f"（{sum(x == result for x in tools.values())} 支）" in page.split(head, 1)[1].split("\n", 1)[0], result


def test_readmes_give_the_live_counts():
    from collections import Counter

    from archicad_study_mcp.versions import LIVE_TOOLS

    n, root = Counter(LIVE_TOOLS[28].values()), Path(__file__).parents[1]
    retest_verb = "needs" if n["retest"] == 1 else "need"
    zh = f"有 {n['passed']} 支通過，{n['ran']} 支可以執行但數值未核對，{n['retest']} 支待重測"
    en = f"{n['passed']} of {sum(n.values())} tools passed live testing, {n['ran']} ran with output values still to be " \
         f"checked, and {n['retest']} {retest_verb} retesting"
    # plugin/README.md is hand-written and carries both languages in one file.
    for name, counts in (("README.md", zh), ("README.en.md", en), ("plugin/README.md", zh), ("plugin/README.md", en)):
        assert counts in (root / name).read_text(encoding="utf-8"), f"{name}: expected {counts!r}"


def test_tapir_minimum():
    assert tapir_meets_minimum("3.0.0") is True
    assert tapir_meets_minimum("3.1.2") is True
    assert tapir_meets_minimum("2.2.0") is False
    assert tapir_meets_minimum(None) is None


def test_tool_requirements_match_the_code():
    from tool_versions import derive

    assert TOOL_MIN_ARCHICAD == derive()


def test_command_too_new_is_refused_before_it_is_sent():
    from types import SimpleNamespace

    from archicad_study_mcp.connection import MultiConnGateway

    sent = []
    core = SimpleNamespace(post_tapir_command=lambda c, p: sent.append(c) or {},
                           post_command=lambda c, p: sent.append(c) or {})

    def gateway(version):
        gw = MultiConnGateway.__new__(MultiConnGateway)
        gw._header = lambda port: SimpleNamespace(core=core, product_info=SimpleNamespace(version=version))
        return gw

    with pytest.raises(ArchicadVersionError, match="needs Archicad 26 or later.*connected Archicad is 25"):
        gateway(25).tapir(1, "GetRelationsOfElements", {})
    assert sent == []
    gateway(26).tapir(1, "GetRelationsOfElements", {})
    gateway(25).tapir(1, "GetStories", {})
    gateway(None).tapir(1, "GetRelationsOfElements", {})
    assert sent == ["GetRelationsOfElements", "GetStories", "GetRelationsOfElements"]
    with pytest.raises(ArchicadVersionError, match="needs Archicad 27"):
        gateway(26).official(1, "API.GetAttributeFolderStructure", {})
    gateway(27).official(1, "API.GetAttributeFolderStructure", {})
    assert sent[-1] == "API.GetAttributeFolderStructure" and len(sent) == 4


def test_instances_list_unavailable_tools():
    from types import SimpleNamespace

    from archicad_study_mcp.connection import InstanceInfo
    from archicad_study_mcp.tools.instances import list_archicad_instances_impl

    infos = [InstanceInfo(port=v, ready=True, archicad_version=v, tapir_version="3.0.0") for v in (25, 27, 28)]
    rows = list_archicad_instances_impl(SimpleNamespace(discover=lambda: infos))["instances"]
    assert set(rows[0]["unavailable_tools"]) == set(TOOL_MIN_ARCHICAD)
    assert rows[1]["unavailable_tools"] == {"get_mep_preference_tables": "needs Archicad 28+"}
    assert rows[2]["unavailable_tools"] == {}
