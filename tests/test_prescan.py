"""Tests for prescan.py: each ast rule and the secret regexes."""

import pytest

from prescan import prescan_python, scan_secrets


def types_found(code: str) -> list[str]:
    """Return the catalog IDs the pre-scan reports for a snippet."""
    findings, _ = prescan_python(code, "t.py")
    return [f["type"] for f in findings]


@pytest.mark.parametrize("code, expected", [
    ("eval(user_input)", "SEC04"),
    ("exec(code)", "SEC04"),
    ("import subprocess\nsubprocess.run(cmd, shell=True)", "SEC03"),
    ("import os\nos.system('ls ' + d)", "SEC03"),
    ("import pickle\npickle.loads(data)", "SEC05"),
    ("import yaml\nyaml.load(text)", "SEC05"),
    ("app.run(debug=True)", "SEC09"),
    ("import hashlib\nhashlib.md5(password.encode())", "SEC08"),
])
def test_risky_calls_are_found(code, expected):
    """Each risky pattern from the build prompt is reported with the right catalog ID."""
    assert expected in types_found(code)


@pytest.mark.parametrize("code", [
    "import subprocess\nsubprocess.run(['ls', d])",           # list, no shell
    "import yaml\nyaml.load(text, Loader=yaml.SafeLoader)",   # safe loader
    "app.run(debug=False)",
    "import hashlib\nhashlib.md5(file_bytes)",                # md5 for a checksum, not a password
    "print(len(items))",
])
def test_safe_code_is_not_reported(code):
    """Safe versions of the same calls give no findings."""
    assert types_found(code) == []


def test_syntax_error_gives_warning_not_crash():
    """Broken Python is skipped with a clear warning."""
    findings, warnings = prescan_python("def broken(:\n", "bad.py")
    assert findings == [] and "Syntax error in bad.py" in warnings[0]


def test_finding_has_line_and_quoted_code():
    """Findings point at the right line and copy that line's code."""
    findings, _ = prescan_python("x = 1\neval(y)\n", "t.py")
    assert findings[0]["line"] == 2 and findings[0]["quoted_line"] == "eval(y)"
    assert findings[0]["source"] == "Pre-scan"


@pytest.mark.parametrize("line", [
    'password = "hunter2"',
    'API_KEY = "sk-demo-1234567890abcdef"',
    'aws = "AKIAABCDEFGHIJKLMNOP"',
    'const char* token = "abc123secretvalue";',   # C++ works too
])
def test_secrets_are_found(line):
    """Hard-coded secrets are reported as SEC01 in Python or C++."""
    assert [f["type"] for f in scan_secrets(line, "t")] == ["SEC01"]


@pytest.mark.parametrize("line", [
    'GEMINI_API_KEY = "your-key-here"',
    'password = os.getenv("PASSWORD")',
    'token = ""',
])
def test_placeholders_and_env_lookups_are_not_secrets(line):
    """Placeholders, empty strings and values read from the environment are not reported."""
    assert scan_secrets(line, "t") == []
