"""Runs a whole scan: non-AI checks, then the AI review, then validation, merging and the score."""

import tempfile
from pathlib import Path

from analyzer import (
    add_catalog_details,
    analyze_files,
    merge_findings,
    sort_by_severity,
    validate_findings,
)
from dynamic import run_dynamic_tests
from inputs import is_requirements, is_unsafe_path, language_of
from prescan import prescan_python, scan_secrets, syntax_error_line
from scanners import run_bandit, run_cppcheck, run_flawfinder, run_pip_audit
from scoring import compute_score


def run_static_checks(files: dict[str, str]) -> tuple[list[dict], list[str]]:
    """Run the secret rules on all code, the pre-scan and Bandit on Python, flawfinder and cppcheck on C++, and pip-audit on requirements."""
    findings, warnings = [], []
    with tempfile.TemporaryDirectory() as tmp:
        python_written = cpp_written = False
        for name, text in files.items():
            if is_unsafe_path(name):  # Checked again here, right before writing to disk.
                warnings.append(f"{name} was skipped: unsafe file path.")
                continue
            target = Path(tmp) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

            if is_requirements(name):
                found, warned = run_pip_audit(str(target), display_name=name)
                findings += found
                warnings += warned
                continue
            findings += scan_secrets(text, name)  # Secrets can hide in any language.
            if language_of(name) == "Python":
                found, warned = prescan_python(text, name)
                findings += found
                warnings += warned
                python_written = True
            elif language_of(name) == "C++":
                cpp_written = True
        if python_written:
            # Bandit reads files from disk, so it scans the temporary copy of every Python file at once.
            found, warned = run_bandit(tmp)
            findings += found
            warnings += warned
        if cpp_written:
            # Each C++ tool scans the whole temporary folder once.
            for scanner in (run_flawfinder, run_cppcheck):
                found, warned = scanner(tmp)
                findings += found
                warnings += warned
    return [add_catalog_details(f) for f in findings], warnings


def add_dynamic_findings(findings: list[dict], dynamic_findings: list[dict]) -> list[dict]:
    """Add sandbox findings: one that matches an existing finding confirms it, a new one is added."""
    by_key = {(f["file"], f["line"], f["type"]): f for f in findings}
    for found in map(add_catalog_details, dynamic_findings):  # Severity comes from the catalog, as always.
        kept = by_key.get((found["file"], found["line"], found["type"]))
        if kept is None:
            findings.append(dict(found, sources=[found["source"]]))
            continue
        kept["source"] += " + " + found["source"]
        kept["explanation"] = f"{kept['explanation']} Confirmed by running it: {found['explanation']}"
        if found.get("safer_code") and not kept.get("safer_code"):
            kept["safer_code"] = found["safer_code"]
    return sort_by_severity(findings)


def run_scan(files: dict[str, str], dynamic: bool = False) -> dict:
    """Scan the files with every check (and the sandbox tests if asked) and return findings, score and warnings."""
    warnings = []
    try:
        static_findings, static_warnings = run_static_checks(files)
        warnings += static_warnings
    except Exception as err:  # noqa: BLE001  A broken scanner must never stop the rest of the report.
        static_findings = []
        warnings.append(f"The scanners were skipped: {err}")

    # Python files with syntax errors are left out of the AI review; the AI would only guess.
    ai_files = {}
    for name, text in files.items():
        if is_requirements(name):
            continue
        bad_line = syntax_error_line(text) if language_of(name) == "Python" else None
        if bad_line is not None:
            warnings.append(f"Syntax error in {name}, line {bad_line}; this file was skipped by the AI review.")
            continue
        ai_files[name] = text

    try:
        ai_findings, ai_warnings = analyze_files(ai_files, static_findings)
        warnings += ai_warnings
    except SystemExit as stop:  # config.load_settings() stops when a setting in .env is wrong.
        ai_findings = []
        warnings.append(f"AI review skipped: {stop}")
    except Exception as err:  # noqa: BLE001  Any AI failure still leaves the scanner results.
        ai_findings = []
        warnings.append(f"AI review skipped: {err}")

    checked_ai, removed = validate_findings(ai_findings, ai_files)
    findings = merge_findings(static_findings, checked_ai)

    # Dynamic tests actually run code, so they only happen when the user ticks the box.
    dynamic_result = {"results": [], "driver": "", "ran": False}
    if dynamic:
        try:
            result = run_dynamic_tests(files)
            findings = add_dynamic_findings(findings, result["findings"])
            warnings += result["warnings"]
            dynamic_result = {"results": result["results"], "driver": result["driver"], "ran": True}
        except Exception as err:  # noqa: BLE001  A sandbox failure must never hide the static results.
            warnings.append(f"Dynamic tests skipped: {err}")

    return {"findings": findings, "score": compute_score(findings), "warnings": warnings,
            "dynamic": dynamic_result,
            "removed_ai_findings": removed, "ai_ran": bool(ai_files) and not any(
                w.startswith(("The AI service", "AI review skipped")) for w in warnings)}
