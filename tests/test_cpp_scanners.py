"""Tests for the C++ scanners: flawfinder (run for real, offline) and cppcheck (faked, since it may not be installed)."""

from types import SimpleNamespace

import scanners
from scan import run_static_checks

CPP = '#include <cstring>\nvoid f(const char* s) {\n    char b[8];\n    strcpy(b, s);\n}\n'

CPPCHECK_XML = """<?xml version="1.0" encoding="UTF-8"?>
<results version="2"><cppcheck version="2.17.1"/><errors>
  <error id="deallocret" severity="error" msg="Returning p after it is deallocated" cwe="672">
    <location file="{path}" line="2" column="5"/></error>
  <error id="memleak" severity="error" msg="Memory leak: q" cwe="401"><location file="{path}" line="3"/></error>
  <error id="missingIncludeSystem" severity="information" msg="Include not found"><location file="{path}" line="1"/></error>
</errors></results>"""


def test_flawfinder_flags_strcpy_as_buffer_overflow(tmp_path):
    """strcpy into a small array is reported as MEM01 by flawfinder on the strcpy line."""
    (tmp_path / "a.cpp").write_text(CPP, encoding="utf-8")
    findings, warnings = scanners.run_flawfinder(str(tmp_path))
    assert warnings == []
    assert [(f["type"], f["line"], f["source"]) for f in findings] == [("MEM01", 4, "flawfinder")]


def test_map_cwe_uses_catalog_or_other():
    """Known CWEs map to catalog IDs; unknown ones become OTH01 so nothing is lost."""
    assert scanners.map_cwe("CWE-119!/CWE-120") == "MEM01"
    assert scanners.map_cwe("416") == "MEM02"
    assert scanners.map_cwe("190") == "MEM03"
    assert scanners.map_cwe("CWE-78") == "SEC03"
    assert scanners.map_cwe("401") == "OTH01"
    assert scanners.map_cwe("") == "OTH01"


def test_cppcheck_missing_gives_warning(monkeypatch, tmp_path):
    """Without cppcheck installed, the result is an empty list and a warning, not a crash."""
    monkeypatch.setattr(scanners, "find_cppcheck", lambda: None)
    findings, warnings = scanners.run_cppcheck(str(tmp_path))
    assert findings == [] and "cppcheck was skipped" in warnings[0]


def test_cppcheck_xml_is_mapped(monkeypatch, tmp_path):
    """cppcheck's XML becomes findings: use-after-free is MEM02, a leak is OTH01, info messages are skipped."""
    source = tmp_path / "a.cpp"
    source.write_text("int* f();\nreturn p;\nint* q = new int;\n", encoding="utf-8")
    monkeypatch.setattr(scanners, "find_cppcheck", lambda: "cppcheck")

    def fake_run(args, **kwargs):
        """Return cppcheck-style XML on stderr, as the real tool does."""
        assert isinstance(args, list) and "--xml" in args
        return SimpleNamespace(returncode=0, stdout="", stderr=CPPCHECK_XML.format(path=source))
    monkeypatch.setattr(scanners.subprocess, "run", fake_run)

    findings, warnings = scanners.run_cppcheck(str(tmp_path))
    assert warnings == []
    assert [(f["type"], f["line"]) for f in findings] == [("MEM02", 2), ("OTH01", 3)]
    assert findings[0]["quoted_line"] == "return p;"


def test_cpp_files_go_through_the_cpp_scanners(monkeypatch):
    """A .cpp file in a scan gets flawfinder findings with catalog severity, and no Python scanners."""
    monkeypatch.setattr(scanners, "find_cppcheck", lambda: None)
    findings, warnings = run_static_checks({"lib/a.cpp": CPP})
    assert [(f["type"], f["file"], f["severity"]) for f in findings] == [("MEM01", "lib/a.cpp", "High")]
    assert any("cppcheck was skipped" in w for w in warnings)
