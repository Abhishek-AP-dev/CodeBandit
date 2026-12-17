"""Tests for scanners.py: real Bandit runs (offline) and pip-audit with a faked subprocess."""

import json
import subprocess
from types import SimpleNamespace

import scanners


def test_bandit_finds_issues_and_maps_them(tmp_path):
    """Bandit runs on a folder and its results come back as catalog findings labelled Bandit."""
    (tmp_path / "app.py").write_text("import pickle\npickle.loads(b'x')\n", encoding="utf-8")
    findings, warnings = scanners.run_bandit(str(tmp_path))
    assert warnings == []
    assert {"type": "SEC05", "line": 2, "source": "Bandit"}.items() <= findings[0].items()


def test_missing_tool_gives_warning_not_crash(monkeypatch, tmp_path):
    """If a scanner can't be started, the result is an empty list and a warning."""
    def missing(*args, **kwargs):
        """Pretend the program doesn't exist."""
        raise FileNotFoundError
    monkeypatch.setattr(scanners.subprocess, "run", missing)
    assert scanners.run_bandit(str(tmp_path)) == ([], ["Bandit was skipped: it isn't installed (pip install -r requirements.txt)."])


def test_timeout_gives_warning(monkeypatch, tmp_path):
    """A scanner that runs too long is skipped with a warning."""
    def slow(*args, **kwargs):
        """Pretend the program timed out."""
        raise subprocess.TimeoutExpired(cmd="bandit", timeout=60)
    monkeypatch.setattr(scanners.subprocess, "run", slow)
    findings, warnings = scanners.run_bandit(str(tmp_path))
    assert findings == [] and "60 seconds" in warnings[0]


def test_pip_audit_maps_vulnerable_package(monkeypatch, tmp_path):
    """A vulnerable pinned package becomes a DEP01 finding on its line, and unpinned lines are warned about."""
    req = tmp_path / "requirements.txt"
    req.write_text("streamlit\nrequests==2.19.0\n", encoding="utf-8")
    report = {"dependencies": [{"name": "requests", "version": "2.19.0",
                                "vulns": [{"id": "PYSEC-2018-28", "fix_versions": ["2.20.0"]}]}]}

    def fake_run(args, **kwargs):
        """Check we never use a shell, then return pip-audit's JSON."""
        assert isinstance(args, list) and "shell" not in kwargs
        return SimpleNamespace(returncode=1, stdout=json.dumps(report), stderr="")
    monkeypatch.setattr(scanners.subprocess, "run", fake_run)

    findings, warnings = scanners.run_pip_audit(str(req))
    assert findings[0]["type"] == "DEP01" and findings[0]["line"] == 2
    assert findings[0]["safer_code"] == "requests>=2.20.0"
    assert "streamlit" in warnings[0]
