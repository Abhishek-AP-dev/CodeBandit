"""Follow-up chat about a finished report: builds the AI's input from the findings, code and recent turns."""

import json
import re
from pathlib import PurePosixPath

import analyzer  # analyzer.call_model is used (not imported directly), so tests can swap in the fake AI.
from analyzer import estimate_tokens, number_lines
from prompts import CHAT_SYSTEM_PROMPT

CHAT_TEMPERATURE = 0.4  # A little higher than the scan (0.1), so answers read naturally.
RECENT_TURNS = 6        # Only the last 6 messages are sent: enough for follow-ups, small enough to stay cheap.
SMALL_PROJECT_TOKENS = 4000  # If the question names no file, a project this small is sent whole.
REFUSAL = "I can only help with the code you scanned and secure coding."
FINDING_NUMBER = re.compile(r"\b(?:finding|issue|number|#)\s*#?(\d+)", re.IGNORECASE)


def compact_findings(findings: list[dict]) -> str:
    """Turn the findings into short JSON, numbered like the table on the page."""
    rows = [{"number": n, "type": f.get("type"), "name": f.get("name"), "severity": f.get("severity"),
             "file": f.get("file"), "line": f.get("line"), "code": f.get("quoted_line"),
             "found_by": f.get("source"), "explanation": f.get("explanation"), "safer_code": f.get("safer_code")}
            for n, f in enumerate(findings, start=1)]
    return json.dumps(rows, separators=(",", ":"))


def mentioned_files(question: str, files: dict[str, str], findings: list[dict]) -> list[str]:
    """Pick the files a question is about: named in it, or holding a finding it refers to by number."""
    lowered = question.lower()
    chosen = [name for name in files
              if name.lower() in lowered or PurePosixPath(name).name.lower() in lowered]
    for number in FINDING_NUMBER.findall(question):
        index = int(number) - 1
        if 0 <= index < len(findings) and findings[index].get("file") in files:
            chosen.append(findings[index]["file"])
    if not chosen and sum(estimate_tokens(t) for t in files.values()) <= SMALL_PROJECT_TOKENS:
        chosen = list(files)  # Nothing named, but the whole project is small enough to send.
    return list(dict.fromkeys(chosen))  # Remove repeats, keep the order.


def build_chat_message(question: str, history: list[dict], files: dict[str, str], findings: list[dict]) -> str:
    """Build the user message: findings JSON, the relevant numbered code, recent turns, then the question."""
    code = "\n\n".join(number_lines(files[name], name) for name in mentioned_files(question, files, findings))
    recent = "\n".join(f"{turn['role'].upper()}: {turn['content']}" for turn in history[-RECENT_TURNS:])
    return (f"FINDINGS (JSON):\n{compact_findings(findings)}\n\n"
            f"CODE:\n{code or '(no file matched the question)'}\n\n"
            f"RECENT CONVERSATION:\n{recent or '(none)'}\n\n"
            f"QUESTION:\n{question}")


def ask_about_report(question: str, history: list[dict], files: dict[str, str], findings: list[dict]) -> str:
    """Send the question about the report to the AI and return its answer (raises AIError if it can't)."""
    message = build_chat_message(question, history, files, findings)
    return analyzer.call_model(CHAT_SYSTEM_PROMPT, message, temperature=CHAT_TEMPERATURE).strip()
