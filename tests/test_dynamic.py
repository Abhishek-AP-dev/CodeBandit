"""Tests for dynamic.py: reading sanitizer and pytest reports, and linking failed tests to findings.

The sandbox itself is faked here, so these tests need no Docker; the README shows the real run.
"""

import dynamic
from scan import add_dynamic_findings

ASAN_REPORT = """==14==ERROR: AddressSanitizer: stack-buffer-overflow on address 0x7b2dc2c00048 at pc 0x7f2d
WRITE of size 22 at 0x7b2dc2c00048 thread T0
    #0 0x7f2dc57c4fc3  (/usr/local/lib64/libasan.so.8+0xb0fc3)
    #1 0x0000004025bf in greet[abi:cxx11](char const*) /src/buffer.cpp:10
    #2 0x0000004041ee in main /src/codebandit_driver.cpp:4
SUMMARY: AddressSanitizer: stack-buffer-overflow /src/buffer.cpp:10 in greet
Shadow bytes around the buggy address:
  0x7b2dc2bffd80: 00 00 00 00
"""
UAF_REPORT = """==15==ERROR: AddressSanitizer: heap-use-after-free on address 0x798e76de0010 at pc 0x4023c2
    #0 0x0000004023c1 in read_after_delete(int) /src/buffer.cpp:17
    #1 0x000000404280 in main /src/codebandit_driver.cpp:5
"""
UBSAN_REPORT = """/src/buffer.cpp:21:20: runtime error: signed integer overflow: 2147483647 + 1 cannot be represented
    #0 0x0000004023e8 in add_bonus(int, int) /src/buffer.cpp:21
"""
CPP = {"buffer.hpp": "#pragma once\nvoid greet(const char* name);\n",
       "buffer.cpp": "\n".join(f"// line {n}" for n in range(1, 25))}


def test_asan_report_points_at_the_users_line():
    """The first stack frame in the user's file (not libasan, not the driver) gives the file and line."""
    report = dynamic.parse_sanitizer_report(ASAN_REPORT, {"buffer.cpp"})
    assert report == {"tool": "asan", "type": "MEM01", "file": "buffer.cpp", "line": 10,
                      "kind": "stack-buffer-overflow"}


def test_use_after_free_and_ubsan_are_classified():
    """heap-use-after-free is MEM02 and a UBSan signed overflow is MEM03."""
    assert dynamic.parse_sanitizer_report(UAF_REPORT, {"buffer.cpp"})["type"] == "MEM02"
    ubsan = dynamic.parse_sanitizer_report(UBSAN_REPORT, {"buffer.cpp"})
    assert (ubsan["tool"], ubsan["type"], ubsan["line"]) == ("ubsan", "MEM03", 21)
    assert dynamic.parse_sanitizer_report("all good", {"buffer.cpp"}) is None


def test_bug_only_in_driver_has_no_user_file():
    """An error whose frames are all in the generated driver isn't blamed on the user's code."""
    report = dynamic.parse_sanitizer_report(ASAN_REPORT.replace("/src/buffer.cpp:10", "/src/x.cpp:1"),
                                            {"buffer.cpp"})
    assert report["file"] is None


def test_cpp_run_turns_reports_into_findings(monkeypatch):
    """With a faked sandbox, each failing case becomes a finding with the AI's explanation."""
    outputs = iter([{"skipped": False, "timed_out": False, "exit_code": 0, "stdout": "", "message": ""},
                    {"skipped": False, "timed_out": False, "exit_code": 0, "message": "",
                     "stdout": f"=== CASE 1 ===\n{ASAN_REPORT}=== CASE 2 ===\n{UAF_REPORT}"}])
    commands = []

    def fake_sandbox(folder, command, env=None):
        """Record the command and return the next canned sandbox result."""
        commands.append((command, env))
        return next(outputs)
    monkeypatch.setattr(dynamic, "run_in_sandbox", fake_sandbox)

    out = dynamic.run_cpp_dynamic(CPP)
    assert "-fsyntax-only" in commands[0][0][2]
    assert "-fsanitize=address,undefined" in commands[1][0][2]
    assert commands[1][1]["ASAN_OPTIONS"] == "detect_leaks=0"
    assert [(f["type"], f["line"], f["source"]) for f in out["findings"]] == [
        ("MEM01", 10, "AddressSanitizer (sandbox)"), ("MEM02", 17, "AddressSanitizer (sandbox)")]
    assert out["findings"][0]["explanation"] == "strcpy writes past the end of an 8-byte buffer."
    assert '#include "buffer.hpp"' in out["driver"] and "```" not in out["driver"]
    assert [r["result"] for r in out["results"]] == ["failed", "failed"]


def test_driver_that_does_not_compile_is_reported(monkeypatch):
    """If the syntax check fails, the plan's "didn't compile" message is shown and nothing else runs."""
    monkeypatch.setattr(dynamic, "run_in_sandbox", lambda folder, command, env=None: {
        "skipped": False, "timed_out": False, "exit_code": 1, "stdout": "", "message": ""})
    out = dynamic.run_cpp_dynamic(CPP)
    assert out["warnings"] == [dynamic.COMPILE_FAILED] and out["findings"] == []


JUNIT = """<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">
<testcase classname="test_security" name="test_login_rejects_injection">
  <failure message="AssertionError: logged in with ' OR '1'='1">trace</failure></testcase>
<testcase classname="test_network" name="test_can_reach_the_internet">
  <failure message="urllib.error.URLError: &lt;urlopen error [Errno -3] Temporary failure in name resolution&gt;">t</failure>
</testcase>
<testcase classname="test_security" name="test_hash_is_strong"><skipped message="Not filled in yet"/></testcase>
<testcase classname="test_security" name="test_ok"/>
</testsuite></testsuites>"""

TEST_FILE = '''
def test_login_rejects_injection():
    """Security test for finding 1 (SEC02)."""
    finding = 'SEC02 SQL injection'
    location = 'app.py line 2'
    assert False
'''


def test_python_run_links_failed_test_to_its_finding(monkeypatch):
    """A failing Phase 7 template test becomes a finding; the network test shows up as a failed result."""
    monkeypatch.setattr(dynamic, "run_in_sandbox", lambda folder, command, env=None: {
        "skipped": False, "timed_out": False, "exit_code": 1, "message": "", "stdout": "<<<JUNIT>>>\n" + JUNIT})
    files = {"app.py": "import sqlite3\nq = 'SELECT ' + name\n", "test_security.py": TEST_FILE,
             "test_network.py": "def test_can_reach_the_internet():\n    pass\n"}
    out = dynamic.run_python_dynamic(files)
    assert [(f["type"], f["file"], f["line"], f["source"]) for f in out["findings"]] == [
        ("SEC02", "app.py", 2, "pytest (sandbox)")]
    results = {r["test"]: (r["result"], r["message"]) for r in out["results"]}
    assert results["test_can_reach_the_internet"][0] == "failed"
    assert "name resolution" in results["test_can_reach_the_internet"][1]
    assert results["test_hash_is_strong"][0] == "skipped" and results["test_ok"][0] == "passed"


def test_python_without_test_files_is_explained():
    """Python code with no test_*.py file gets a clear note instead of an empty run."""
    out = dynamic.run_python_dynamic({"app.py": "print(1)\n"})
    assert "No pytest files" in out["warnings"][0]


def test_matching_dynamic_finding_confirms_static_one():
    """A sandbox finding on the same file, line and type is added to the existing finding's sources."""
    static = [{"type": "MEM01", "file": "buffer.cpp", "line": 10, "severity": "High", "source": "flawfinder",
               "explanation": "strcpy is risky.", "safer_code": ""}]
    found = [{"type": "MEM01", "file": "buffer.cpp", "line": 10,
              "source": "AddressSanitizer (sandbox)", "explanation": "It overflowed.", "safer_code": "Use std::string"}]
    merged = add_dynamic_findings(static, found)
    assert len(merged) == 1
    assert merged[0]["source"] == "flawfinder + AddressSanitizer (sandbox)"
    assert "Confirmed by running it: It overflowed." in merged[0]["explanation"]
    assert merged[0]["safer_code"] == "Use std::string"


def test_new_dynamic_finding_gets_catalog_severity():
    """A sandbox-only finding gets its name and severity from the catalog, like every other finding."""
    found = [{"type": "MEM02", "file": "buffer.cpp", "line": 17, "source": "AddressSanitizer (sandbox)",
              "explanation": "Read after delete.", "safer_code": ""}]
    merged = add_dynamic_findings([], found)
    assert (merged[0]["severity"], merged[0]["name"]) == ("High", "Use-after-free")
