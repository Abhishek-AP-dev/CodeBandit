"""Tests for test_plan.py: dropping bad finding IDs and building a safe pytest file (Phase 7)."""

import ast
import py_compile

from analyzer import add_catalog_details
from test_plan import (
    build_pytest_file,
    build_test_plan,
    clean_tests,
    is_valid_python,
    safe_test_name,
)

FINDINGS = [add_catalog_details({"type": "SEC02", "file": "login.py", "line": 4,
                                 "quoted_line": "query = '...' + username"})]
FILES = {"login.py": "import sqlite3\n\n\nquery = '...' + username\n"}


def test_tests_for_missing_findings_are_dropped():
    """The fake AI's test with finding_id 42 is dropped; the real one is kept."""
    tests = build_test_plan(FINDINGS, FILES)
    assert [t["finding_id"] for t in tests] == [1]


def test_clean_tests_drops_bad_ids():
    """Non-numbers and out-of-range IDs are removed."""
    assert clean_tests([{"finding_id": "x"}, {"finding_id": 0}, {"finding_id": 1, "name": "ok"}], 1)[0]["name"] == "ok"


def test_pytest_file_is_valid_and_compiles(tmp_path):
    """The generated file passes ast.parse and python -m py_compile, with the SQL injection input inside."""
    tests = [{"finding_id": 1, "name": "SQL injection is blocked", "what_to_test": "login refuses it",
              "test_input": "' OR '1'='1", "expected_safe_behaviour": "No user returned", "how_to_check": "assert"}]
    source = build_pytest_file(tests, FINDINGS)
    assert is_valid_python(source)
    path = tmp_path / "test_security.py"
    path.write_text(source, encoding="utf-8")
    py_compile.compile(str(path), doraise=True)
    assert "\"' OR '1'='1\"" in source and "def test_sql_injection_is_blocked():" in source


def test_ai_text_cannot_inject_code():
    """Quotes, newlines and code in the AI's text stay inside strings; no extra code appears."""
    evil = '"""\nimport os\nos.system("rm -rf /")\n"""'
    tests = [{"finding_id": 1, "name": 'x(); os.system("bad")', "what_to_test": evil, "test_input": evil,
              "expected_safe_behaviour": evil, "how_to_check": evil}]
    tree = ast.parse(build_pytest_file(tests, FINDINGS))
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert calls == ["skip"]  # The only call in the whole file is pytest.skip(...).


def test_test_names_are_safe_and_unique():
    """Any text becomes a valid, unique test_ function name."""
    used = set()
    assert safe_test_name("SQL Injection!!", used) == "test_sql_injection"
    assert safe_test_name("sql injection", used) == "test_sql_injection_2"
    assert safe_test_name("", used) == "test_security_check"
