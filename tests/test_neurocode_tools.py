import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import neurocode_tools

def test_syntax_valid():
    code = "import os\ndef foo(): return 42\n"
    res = neurocode_tools.validate_python_syntax(code)
    assert res["valid"] is True

def test_syntax_invalid():
    code = "def foo( return 42"
    res = neurocode_tools.validate_python_syntax(code)
    assert res["valid"] is False

def test_ifc_globalid_check():
    bad_code = "model.create_entity('IfcProject', Name='Test')\n"
    res = neurocode_tools.validate_python_syntax(bad_code)
    assert res["valid"] is True
    assert "ifc_warnings" in res
    assert len(res["ifc_warnings"]) > 0

    good_code = "model.create_entity('IfcProject', GlobalId=ifcopenshell.guid.new(), Name='Test')\n"
    res_good = neurocode_tools.validate_python_syntax(good_code)
    assert res_good["valid"] is True
    assert len(res_good.get("ifc_warnings", [])) == 0

if __name__ == "__main__":
    test_syntax_valid()
    test_syntax_invalid()
    test_ifc_globalid_check()
    print("ALL TESTS PASSED")
