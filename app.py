"""Streamlit page for Code Bandit AI: paste code, click Scan, see the findings table."""

import streamlit as st

from ai_client import AIError, last_call_info
from analyzer import analyze_code

SEVERITY_ICONS = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟡 Low"}


def findings_to_rows(findings: list[dict]) -> list[dict]:
    """Turn findings into table rows with friendly column names, keeping their severity order."""
    return [
        {
            "Severity": SEVERITY_ICONS.get(f["severity"], f["severity"]),
            "ID": f.get("type", ""),
            "Issue": f["name"],
            "CWE": f["cwe"],
            "Line": f.get("line", ""),
            "Code": f.get("quoted_line", ""),
            "Explanation": f.get("explanation", ""),
            "Safer code": f.get("safer_code", ""),
        }
        for f in findings
    ]


def main():
    """Draw the page and run a scan when the Scan button is clicked."""
    st.set_page_config(page_title="Code Bandit AI", page_icon="🛡️", layout="wide")
    st.title("Code Bandit AI")
    st.caption("Paste code you own and get a security review.")

    filename = st.text_input("File name", value="snippet.py")
    code = st.text_area("Your code", height=300, placeholder="Paste Python or C++ code here")

    if st.button("Scan", type="primary"):
        if not code.strip():
            st.warning("Paste some code first.")
            return
        try:
            with st.spinner("Reviewing your code..."):
                findings = analyze_code(code, filename.strip() or "snippet.py")
        except SystemExit as stop:
            # config.load_settings() stops here when a setting in .env is missing or wrong.
            st.error(str(stop))
            return
        except AIError as err:
            # Busy server, rate limit, bad key, timeout or empty reply: show why, don't crash.
            st.error(str(err))
            return
        except ValueError as err:
            # The AI replied, but not with the JSON we asked for (Phase 5 adds a retry).
            st.error(f"The AI response couldn't be read. {err}")
            return

        if last_call_info["fell_back"]:
            st.info(f"{last_call_info['reason']} Used the local model instead.")
        st.caption(f"Answered by: {last_call_info['model']}")

        st.subheader(f"Findings ({len(findings)})")
        if not findings:
            st.success("No issues from the catalog were found.")
            return
        st.dataframe(findings_to_rows(findings), use_container_width=True, hide_index=True)


main()
