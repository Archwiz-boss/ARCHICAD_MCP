"""What the DXF readers say when the optional ezdxf package is not installed. The import is blocked here, so this gives
the same answer with or without ezdxf; CI also runs it in an environment that really lacks the package."""

import sys

import pytest

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools import dxf


@pytest.mark.parametrize("read", [
    lambda path: dxf.read_dxf_layers_impl(path),
    lambda path: dxf.read_dxf_columns_impl(path, "S-COL"),
    lambda path: dxf.read_dxf_beams_impl(path, "S-BEAM"),
], ids=["layers", "columns", "beams"])
def test_missing_ezdxf_names_the_extra_to_install(monkeypatch, read):
    monkeypatch.setitem(sys.modules, "ezdxf", None)  # makes `import ezdxf` raise ImportError
    with pytest.raises(ac.ArchicadDataError, match=r"optional 'ezdxf' package \(install the 'dxf' extra\)"):
        read("plan.dxf")
