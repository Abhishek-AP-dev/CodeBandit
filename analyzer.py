"""Asks the AI for findings as JSON, checks every AI finding against the real code, and merges all findings."""

import json
import re

from ai_client import AIError, call_model, last_call_info
from catalog import SEVERITY_RANK, catalog_for_prompt, get_issue
from prompts import ANALYSIS_SYSTEM_PROMPT

ANALYSIS_TEMPERATURE = 0.1  # Low, so the same code gives the same findings each time.
ISSUE_ID_PATTERN = re.compile(r"\b([A-Z]{3}\d{2})\b")  # Matches IDs like SEC03 or MEM01.
LINE_PREFIX = re.compile(r"^\S+:\d+ \| ")  # The "file:12 | " prefix, if the AI copies it.
BATCH_TOKEN_BUDGET = 5000  # Most code tokens per AI call, so prompt + code + reply fit the model.
JSON_RETRY_NOTE = ("\n\nYour previous reply was not valid JSON. Reply again with valid JSON only, "
                   'exactly in the format {"findings": [...]}, and no other text.')


# ---------- Building the prompt ----------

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


def estimate_tokens(text: str) -> int:
    """Roughly count tokens: about 4 characters of code make one token."""
    return len(text) // 4 + 1


def make_batches(files: dict[str, str], budget: int = BATCH_TOKEN_BUDGET) -> list[list[str]]:
    """Group file names into batches whose code fits the token budget; a file bigger than the budget goes alone."""
    batches, current, used = [], [], 0
    for name, code in files.items():
        size = estimate_tokens(code)
        if current and used + size > budget:
            batches.append(current)
            current, used = [], 0
        current.append(name)
        used += size
    if current:
        batches.append(current)
    return batches


# ---------- Reading the reply ----------

def parse_json_reply(reply: str, key: str) -> list[dict]:
    """Read a JSON reply and return the list under `key`, raising ValueError if it isn't there."""
    text = reply.strip()
    if text.startswith("```"):
        # Strip a ```json ... ``` fence in case the model adds one anyway.
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        raise ValueError(f"The AI reply was not valid JSON: {err}") from err
    if isinstance(data, list):
        data = {key: data}  # Small local models sometimes return the bare list.
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        # ValueError, not TypeError: every caller treats "unreadable AI reply" as one ValueError case.
        raise ValueError(f'The AI reply did not contain a "{key}" list.')  # noqa: TRY004
    return [item for item in data[key] if isinstance(item, dict)]


def parse_findings(reply: str) -> list[dict]:
    """Read the AI's findings reply and return its list of findings, raising ValueError if it isn't valid."""
    return parse_json_reply(reply, "findings")


def ask_for_json(system_prompt: str, user_text: str, key: str, temperature: float, retry_note: str) -> list[dict]:
    """Call the AI for JSON, and if the reply can't be read, ask once more with a reminder; raises on a second failure."""
    reply = call_model(system_prompt, user_text, temperature=temperature, json_mode=True)
    try:
        return parse_json_reply(reply, key)
    except ValueError:
        reply = call_model(system_prompt, user_text + retry_note, temperature=temperature, json_mode=True)
        return parse_json_reply(reply, key)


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


# ---------- Phase 4: checking and merging ----------

def validate_findings(findings: list[dict], files: dict[str, str]) -> tuple[list[dict], int]:
    """Keep only AI findings with a catalog type, a scanned file and a quoted line that matches the real line; return (kept, dropped count)."""
    kept = []
    for finding in findings:
        if get_issue(str(finding.get("type", ""))) is None:
            continue  # Not a catalog issue type.
        filename = str(finding.get("file", "")).removeprefix("./")
        if filename not in files:
            continue  # Points at a file that wasn't scanned.
        try:
            line = int(finding.get("line"))
        except (TypeError, ValueError):
            continue  # No usable line number.
        lines = files[filename].splitlines()
        if not 1 <= line <= len(lines):
            continue  # Line number outside the file.
        quoted = LINE_PREFIX.sub("", str(finding.get("quoted_line", ""))).strip()
        if not quoted or quoted != lines[line - 1].strip():
            continue  # The quote doesn't match the real code on that line.
        finding.update(file=filename, line=line, quoted_line=lines[line - 1].strip())
        kept.append(finding)
    return kept, len(findings) - len(kept)


def merge_findings(static_findings: list[dict], ai_findings: list[dict]) -> list[dict]:
    """Combine findings, treating the same file, line and type as one; keep the scanner's version and the AI's explanation."""
    merged: dict[tuple, dict] = {}
    # Scanner findings go first, so the first copy of a duplicate is always the scanner's.
    for finding in static_findings + ai_findings:
        key = (finding.get("file"), finding.get("line"), finding.get("type"))
        if key not in merged:
            merged[key] = dict(finding, sources=[finding.get("source", "")])
            continue
        kept = merged[key]
        if finding.get("source") not in kept["sources"]:
            kept["sources"].append(finding.get("source", ""))
        from_ai = str(finding.get("source", "")).startswith("AI")
        if from_ai and finding.get("explanation"):
            kept["explanation"] = finding["explanation"]  # The AI explains in plainer English.
        if finding.get("safer_code") and (from_ai or not kept.get("safer_code")):
            kept["safer_code"] = finding["safer_code"]
    for finding in merged.values():
        finding["source"] = " + ".join(s for s in finding["sources"] if s)
    return sort_by_severity(list(merged.values()))


# ---------- Running the AI review ----------

def analyze_files(files: dict[str, str], scanner_findings: list | None = None) -> tuple[list[dict], list[str]]:
    """Review the files with the AI in token-sized batches and return (catalog-checked AI findings, warnings)."""
    findings, warnings = [], []
    if not files:
        return findings, warnings
    system_prompt = build_system_prompt()
    for number, batch in enumerate(make_batches(files), start=1):
        already_found = [{k: f.get(k) for k in ("type", "file", "line", "source")}
                         for f in scanner_findings or [] if f.get("file") in batch]
        numbered = "\n\n".join(number_lines(files[name], name) for name in batch)
        label = f" (batch {number}: {', '.join(batch)})" if len(files) > 1 else ""
        try:
            replies = ask_for_json(system_prompt, build_user_message(numbered, already_found),
                                   "findings", ANALYSIS_TEMPERATURE, JSON_RETRY_NOTE)
        except AIError as err:
            warnings.append(f"The AI service didn't respond{label}: {err} Scanner results are shown below.")
            break  # If the AI is down, the other batches would fail the same way.
        except ValueError:
            warnings.append(f"The AI response couldn't be read{label}. Showing scanner results only.")
            continue
        source = f"AI ({last_call_info['model'].split(' ')[0]})"  # e.g. "AI (gemini-3.8-flash)"
        for finding in replies:
            finding["source"] = source
            findings.append(add_catalog_details(finding))
    return findings, warnings
