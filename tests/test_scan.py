"""End-to-end test of scan.run_scan with the fake AI: scanners, validation, merging and score together."""

import fake_ai_client

from inputs import load_inputs
from scan import run_scan, run_static_checks

APP = 'import os\nname = input()\nopen("uploads/" + name)\nos.system("ls " + name)\n'


def test_full_scan_merges_validates_and_scores():
    """Scanners and the fake AI combine into one report; the made-up AI finding is removed."""
    report = run_scan({"app.py": APP})
    types = sorted(f["type"] for f in report["findings"])
    assert types == ["SEC03", "SEC06"]           # command injection (scanners) + path traversal (AI)
    assert report["removed_ai_findings"] == 1    # the fake line-999 finding
    assert report["score"]["score"] == 70        # 100 - 2 High x 15
    command = next(f for f in report["findings"] if f["type"] == "SEC03")
    assert command["source"] == "Pre-scan + Bandit"


def test_syntax_error_file_is_skipped_by_ai():
    """A Python file that doesn't parse is not sent to the AI, and the user is told."""
    report = run_scan({"bad.py": "def broken(:\n    pass\n"})
    assert any("Syntax error in bad.py" in w and "skipped by the AI review" in w for w in report["warnings"])
    assert fake_ai_client.calls == []


def test_ai_failure_still_shows_scanner_results(monkeypatch):
    """If the AI raises, the scanner findings and a warning still come back."""
    import analyzer
    from ai_client import AIError

    def broken(*args, **kwargs):
        """Pretend the AI is down."""
        raise AIError("Gemini is busy.")
    monkeypatch.setattr(analyzer, "call_model", broken)
    report = run_scan({"app.py": APP})
    assert [f["type"] for f in report["findings"]] == ["SEC03"]
    assert any("didn't respond" in w for w in report["warnings"])


def test_windows_line_endings_keep_bandit_lines_right():
    """A file with \r\n line endings (any file saved on Windows) gets the same line numbers from every check."""
    code = "import sqlite3\r\n\r\n\r\ndef q(conn, name):\r\n    return conn.execute(\"SELECT * FROM t WHERE n = '%s'\" % name)\r\n"
    files, _ = load_inputs(uploads=[("db.py", code.encode())])
    assert "\r" not in files["db.py"]
    findings, _ = run_static_checks(files)
    assert [(f["type"], f["line"]) for f in findings if f["source"] == "Bandit"] == [("SEC02", 5)]
