"""Streamlit page for Code Bandit AI: give it code, click Scan, read the scored security report."""

import streamlit as st

from ai_client import AIError, last_call_info
from chat import ask_about_report
from inputs import InputError, file_summary, load_inputs
from scan import run_scan
from scoring import explain_score
from test_plan import build_pytest_file, build_test_plan, is_valid_python

SEVERITY_ICONS = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟡 Low"}
UPLOAD_TYPES = ["py", "cpp", "h", "hpp", "txt", "zip"]


def findings_to_rows(findings: list[dict]) -> list[dict]:
    """Turn findings into numbered table rows with friendly column names, keeping their severity order."""
    return [
        {
            "#": number,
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
        for number, f in enumerate(findings, start=1)
    ]


def read_inputs() -> tuple[dict[str, str], list[str]] | None:
    """Draw the input tabs and, when Scan is clicked, return the checked files and warnings (None otherwise)."""
    paste_tab, upload_tab = st.tabs(["Paste code", "Upload files or a .zip"])
    with paste_tab:
        filename = st.text_input("File name", value="snippet.py")
        code = st.text_area("Your code", height=280, placeholder="Paste Python or C++ code here")
        requirements_text = st.text_area(
            "requirements.txt (optional)", height=90,
            placeholder="Paste your requirements.txt to check packages for known vulnerabilities")
    with upload_tab:
        uploaded = st.file_uploader(
            "Upload .py, .cpp, .h, .hpp, requirements.txt, or one .zip of a project",
            type=UPLOAD_TYPES, accept_multiple_files=True)
        st.caption("Limits: 50 files, 3,000 lines in total, 200 KB per file.")

    st.checkbox("Run dynamic tests", value=False, key="run_dynamic",
                help="Compiles and runs your C++ with AddressSanitizer and UBSan, and runs your "
                     "test_*.py files with pytest, inside a locked-down Docker sandbox (no network, "
                     "no root, 30-second limit). Needs Docker. Only use it on code you own.")
    if not st.button("Scan", type="primary"):
        return None
    uploads = [(f.name, f.getvalue()) for f in uploaded or []]
    try:
        return load_inputs(code, filename, requirements_text, uploads)
    except InputError as err:
        st.warning(str(err))
        return None


def show_report(report: dict) -> None:
    """Draw the score, warnings, file list and findings table from a finished scan."""
    score = report["score"]
    col_score, col_grade, col_counts = st.columns(3)
    col_score.metric("Security score", f"{score['score']} / 100")
    col_grade.metric("Grade", score["grade"])
    col_counts.metric("Findings", len(report["findings"]),
                      help="High, Medium and Low counts are in the breakdown below.")
    st.caption(f"How it's worked out: {explain_score(score)}. "
               "High = 15, Medium = 7, Low = 2 points each. A 90+, B 75+, C 60+, D 40+, else F.")

    if report["ai_model"]:
        if report["fell_back"]:
            st.info(f"{report['fall_back_reason']} Used the local model instead.")
        st.caption(f"AI answered by: {report['ai_model']}")
    for warning in report["warnings"]:
        st.warning(warning)

    with st.expander(f"Files scanned ({len(report['files'])})"):
        st.dataframe(file_summary(report["files"]), hide_index=True, use_container_width=True)

    st.subheader(f"Findings ({len(report['findings'])})")
    if report["findings"]:
        st.dataframe(findings_to_rows(report["findings"]), hide_index=True, use_container_width=True)
    else:
        st.success("No issues from the catalog were found.")
    if report["removed_ai_findings"]:
        st.caption(f"{report['removed_ai_findings']} unverified AI findings were removed "
                   "(wrong line, unknown file or a type outside the catalog).")
    show_dynamic_results(report["dynamic"])


def show_dynamic_results(dynamic: dict) -> None:
    """Show what happened in the sandbox: each test run's result and the generated C++ test driver."""
    if not dynamic["ran"] or not (dynamic["results"] or dynamic["driver"]):
        return
    st.subheader("Dynamic test results (Docker sandbox)")
    if dynamic["results"]:
        st.dataframe([{"Test": r["test"], "Result": r["result"], "Details": r["message"]}
                      for r in dynamic["results"]], hide_index=True, use_container_width=True)
    if dynamic["driver"]:
        with st.expander("C++ test driver written by the AI"):
            st.code(dynamic["driver"], language="cpp")


def show_test_plan(report: dict) -> None:
    """Offer a button that builds the AI security test plan, then show it with a download button."""
    if not report["findings"]:
        return
    st.subheader("Security test plan")
    if st.button("Generate test plan"):
        try:
            with st.spinner("Asking the AI for security tests..."):
                tests = build_test_plan(report["findings"], report["files"])
            st.session_state["test_plan"] = tests
        except AIError as err:
            st.warning(f"Test plan skipped: {err}")
        except ValueError:
            st.warning("Test plan skipped: the AI response couldn't be read.")

    tests = st.session_state.get("test_plan")
    if not tests:
        return
    st.dataframe([{"Finding #": t["finding_id"], "Test": t["name"], "What it tests": t["what_to_test"],
                   "Input": t["test_input"], "Expected safe behaviour": t["expected_safe_behaviour"],
                   "How to check": t["how_to_check"]} for t in tests],
                 hide_index=True, use_container_width=True)
    source = build_pytest_file(tests, report["findings"])
    if source.count("def test_") == 0:
        st.caption("No Python findings, so there is no pytest file to download.")
    elif is_valid_python(source):
        st.download_button("Download test file", source, file_name="test_security.py",
                           mime="text/x-python", on_click="ignore")
    else:
        st.warning("The generated test file wasn't valid Python, so it isn't offered for download.")


def show_chat(report: dict) -> None:
    """Draw the follow-up chat: earlier turns from session_state, then answer a new question."""
    st.subheader("Ask about this report")
    st.caption('For example: "Explain finding 2 and show the fix". Only the last 6 messages are sent to the AI.')
    history = st.session_state.setdefault("chat", [])
    for turn in history:
        with st.chat_message(turn["role"]):
            st.markdown(turn["content"])

    question = st.chat_input("Ask about a finding, the code or secure coding")
    if not question:
        return
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                answer = ask_about_report(question, history, report["files"], report["findings"])
        except AIError as err:
            answer = f"Sorry, I couldn't answer that: {err}"
        st.markdown(answer)
    # Saved after answering, so the history sent with this question didn't include it twice.
    history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


def main() -> None:
    """Draw the page, run a scan when asked, and show the saved report."""
    st.set_page_config(page_title="Code Bandit AI", page_icon="🛡️", layout="wide")
    st.title("Code Bandit AI")
    st.caption("Checks code you own for security problems. Static checks only read your code; nothing is run unless you tick 'Run dynamic tests'.")

    loaded = read_inputs()
    if loaded:
        files, input_warnings = loaded
        dynamic = st.session_state.get("run_dynamic", False)
        message = "Running the scanners, the AI review and the sandbox tests..." if dynamic else \
            "Running the scanners and the AI review..."
        with st.spinner(message):
            report = run_scan(files, dynamic=dynamic)
        ai_ran = report.pop("ai_ran")
        report.update(files=files, warnings=input_warnings + report["warnings"],
                      ai_model=last_call_info["model"] if ai_ran else "",
                      fell_back=last_call_info["fell_back"], fall_back_reason=last_call_info["reason"])
        # Saved in session_state so the report survives the next click (Streamlit reruns the script).
        st.session_state["report"] = report
        st.session_state.pop("test_plan", None)
        st.session_state.pop("chat", None)  # A new report starts a new conversation.

    if "report" in st.session_state:
        show_report(st.session_state["report"])
        show_test_plan(st.session_state["report"])
        show_chat(st.session_state["report"])


try:
    main()
except Exception:  # noqa: BLE001  Last safety net: the user never sees a stack trace.
    st.error("Something went wrong while drawing the page. Please try again.")
