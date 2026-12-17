"""Streamlit page for Code Bandit AI: paste code, click Scan, see the findings table."""

import streamlit as st

from ai_client import AIError, last_call_info
from analyzer import analyze_code, sort_by_severity
from scan import run_static_checks, safe_filename

SEVERITY_ICONS = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟡 Low"}


def findings_to_rows(findings: list[dict]) -> list[dict]:
    """Turn findings into table rows with friendly column names, keeping their severity order."""
    return [
        {
            "Severity": SEVERITY_ICONS.get(f["severity"], f["severity"]),
            "ID": f.get("type", ""),
            "Issue": f["name"],
            "CWE": f["cwe"],
            "File": f.get("file", ""),
            "Line": f.get("line", ""),
            "Found by": f.get("source", ""),
            "Code": f.get("quoted_line", ""),
            "Explanation": f.get("explanation", ""),
            "Safer code": f.get("safer_code", ""),
        }
        for f in findings
    ]


def run_ai_review(code: str, filename: str, scanner_findings: list[dict]) -> tuple[list[dict], str | None]:
    """Ask the AI for extra findings and return (findings, None), or ([], message) if the AI step fails."""
    try:
        return analyze_code(code, filename, scanner_findings), None
    except SystemExit as stop:
        # config.load_settings() stops here when a setting in .env is missing or wrong.
        return [], str(stop)
    except AIError as err:
        # Busy server, rate limit, bad key, timeout or empty reply.
        return [], f"AI review skipped: {err}"
    except ValueError as err:
        # The AI replied, but not with the JSON we asked for (Phase 5 adds a retry).
        return [], f"AI review skipped: the response couldn't be read. {err}"


def main():
    """Draw the page and run every check when the Scan button is clicked."""
    st.set_page_config(page_title="Code Bandit AI", page_icon="🛡️", layout="wide")
    st.title("Code Bandit AI")
    st.caption("Paste code you own and get a security review.")

    filename = st.text_input("File name", value="snippet.py")
    code = st.text_area("Your code", height=300, placeholder="Paste Python or C++ code here")
    requirements_text = st.text_area(
        "requirements.txt (optional)", height=100,
        placeholder="Paste your requirements.txt to check packages for known vulnerabilities")

    if not st.button("Scan", type="primary"):
        return
    if not code.strip():
        st.warning("Paste some code first.")
        return
    filename = safe_filename(filename)

    with st.spinner("Running the pre-scan, Bandit and pip-audit..."):
        scanner_findings, warnings = run_static_checks(code, filename, requirements_text)
    with st.spinner("Asking the AI for anything the scanners missed..."):
        ai_findings, ai_problem = run_ai_review(code, filename, scanner_findings)

    # If the AI step failed, the scanner results still show, with a note saying why.
    if ai_problem:
        st.warning(ai_problem)
    else:
        if last_call_info["fell_back"]:
            st.info(f"{last_call_info['reason']} Used the local model instead.")
        st.caption(f"AI answered by: {last_call_info['model']}")
    for warning in warnings:
        st.warning(warning)

    findings = sort_by_severity(scanner_findings + ai_findings)
    st.subheader(f"Findings ({len(findings)})")
    if not findings:
        st.success("No issues from the catalog were found.")
        return
    st.dataframe(findings_to_rows(findings), use_container_width=True, hide_index=True)


main()
