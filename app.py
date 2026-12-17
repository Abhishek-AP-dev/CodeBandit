"""Streamlit page for Code Bandit AI: paste code, click Scan, read the AI's review."""

import streamlit as st

from ai_client import call_model
from prompts import SYSTEM_PROMPT


def main():
    """Draw the page and run a scan when the Scan button is clicked."""
    st.set_page_config(page_title="Code Bandit AI", page_icon="🛡️")
    st.title("Code Bandit AI")
    st.caption("Paste code you own and get a security review.")

    code = st.text_area("Your code", height=300, placeholder="Paste Python or C++ code here")

    if st.button("Scan", type="primary"):
        if not code.strip():
            st.warning("Paste some code first.")
            return
        try:
            with st.spinner("Reviewing your code..."):
                reply = call_model(SYSTEM_PROMPT, code)
        except SystemExit as stop:
            # config.load_settings() stops here when GEMINI_API_KEY is missing.
            st.error(str(stop))
            return
        st.subheader("AI review")
        st.markdown(reply)


main()
