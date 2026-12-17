"""Turns code into a prompt, asks the AI for findings as JSON, and parses them into Python dicts."""

import json
import re

from ai_client import call_model, last_call_info
from catalog import SEVERITY_RANK, catalog_for_prompt, get_issue
from prompts import ANALYSIS_SYSTEM_PROMPT

ANALYSIS_TEMPERATURE = 0.1  # Low, so the same code gives the same findings each time.
ISSUE_ID_PATTERN = re.compile(r"\b([A-Z]{3}\d{2})\b")  # Matches IDs like SEC03 or MEM01.


def number_lines(code: str, filename: str) -> str:
    """Prefix every line with "<file>:<line> | " so the AI can point at exact line numbers."""
    return "\n".join(
        f"{filename}:{number} | {line}" for number, line in enumerate(code.splitlines(), start=1)
    )


def build_system_prompt() -> str:
    """Fill the catalog into ANALYSIS_SYSTEM_PROMPT."""
    return ANALYSIS_SYSTEM_PROMPT.replace("{catalog}", catalog_for_prompt())


def build_user_message(numbered_code: str, scanner_findings: list | None = None) -> str:
    """Combine the scanner findings and the numbered code into one message."""
    scanner_text = json.dumps(scanner_findings) if scanner_findings else "none"
    return f"SCANNER FINDINGS:\n{scanner_text}\n\nCODE:\n{numbered_code}"


def parse_findings(reply: str) -> list[dict]:
    """Read the AI's JSON reply and return its list of findings, raising ValueError if it isn't valid."""
    text = reply.strip()
    if text.startswith("```"):
        # Strip a ```json ... ``` fence in case the model adds one anyway.
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise ValueError(f"The AI reply was not valid JSON: {err}") from err
    if isinstance(data, list):
        data = {"findings": data}  # Small local models sometimes return the bare list.
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise ValueError('The AI reply did not contain a "findings" list.')
    return [f for f in data["findings"] if isinstance(f, dict)]


def add_catalog_details(finding: dict) -> dict:
    """Attach the issue name, CWE and severity from the catalog, so the AI never decides severity."""
    # Models sometimes write "SEC01 Hard-coded secret (CWE-798)" instead of "SEC01",
    # so pull out just the ID before looking it up.
    match = ISSUE_ID_PATTERN.search(str(finding.get("type", "")))
    if match:
        finding["type"] = match.group(1)
    issue = get_issue(finding.get("type", ""))
    finding["name"] = issue["name"] if issue else "Unknown type"
    finding["cwe"] = f"CWE-{issue['cwe']}" if issue else ""
    finding["severity"] = issue["severity"] if issue else "Unknown"
    return finding


def sort_by_severity(findings: list[dict]) -> list[dict]:
    """Sort findings High, Medium, Low (unknown last), then by file and line number."""
    return sorted(
        findings,
        key=lambda f: (SEVERITY_RANK.get(f["severity"], 99), str(f.get("file", "")), int(f.get("line") or 0)),
    )


def _short_for_prompt(finding: dict) -> dict:
    """Keep only what the AI needs to know a scanner already reported this issue."""
    return {k: finding.get(k) for k in ("type", "file", "line", "source")}


def analyze_code(code: str, filename: str = "snippet.py", scanner_findings: list | None = None) -> list[dict]:
    """Run the AI review on one piece of code, telling it what scanners already found, and return its findings."""
    already_found = [_short_for_prompt(f) for f in scanner_findings or []]
    reply = call_model(
        build_system_prompt(),
        build_user_message(number_lines(code, filename), already_found),
        temperature=ANALYSIS_TEMPERATURE,
        json_mode=True,
    )
    source = f"AI ({last_call_info['model'].split(' ')[0]})"  # e.g. "AI (gemini-3.8-flash)"
    findings = []
    for finding in parse_findings(reply):
        finding["source"] = source
        findings.append(add_catalog_details(finding))
    return sort_by_severity(findings)
