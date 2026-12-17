"""Runs all the non-AI checks on one piece of code and collects their findings and warnings."""

import tempfile
from pathlib import Path

from analyzer import add_catalog_details
from prescan import prescan_python, scan_secrets
from scanners import run_bandit, run_pip_audit


def safe_filename(filename: str, default: str = "snippet.py") -> str:
    """Keep only the last part of a file name, so a name like ../../evil.py can't write outside the temp folder."""
    name = Path(filename.strip().replace("\\", "/")).name
    return name or default


def run_static_checks(code: str, filename: str, requirements_text: str = "") -> tuple[list[dict], list[str]]:
    """Run the secret rules on any code, the pre-scan and Bandit on Python, and pip-audit on requirements."""
    findings, warnings = [], []
    findings += scan_secrets(code, filename)  # Secrets can hide in any language.

    with tempfile.TemporaryDirectory() as tmp:
        if filename.endswith(".py"):
            found, warned = prescan_python(code, filename)
            findings += found
            warnings += warned
            # Bandit reads files from disk, so write the pasted code into a temporary folder.
            (Path(tmp) / filename).write_text(code, encoding="utf-8")
            found, warned = run_bandit(tmp)
            findings += found
            warnings += warned
        if requirements_text.strip():
            req_path = Path(tmp) / "requirements.txt"
            req_path.write_text(requirements_text, encoding="utf-8")
            found, warned = run_pip_audit(str(req_path))
            findings += found
            warnings += warned

    return [add_catalog_details(f) for f in findings], warnings
