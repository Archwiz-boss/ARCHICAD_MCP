from archicad_study_mcp.versions import (
    SUPPORTED_ARCHICAD_VERSIONS,
    VERIFICATION,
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


def test_tapir_minimum():
    assert tapir_meets_minimum("3.0.0") is True
    assert tapir_meets_minimum("3.1.2") is True
    assert tapir_meets_minimum("2.2.0") is False
    assert tapir_meets_minimum(None) is None
