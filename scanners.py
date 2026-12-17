"""Runs the external scanners (Bandit, pip-audit, flawfinder, cppcheck) and turns their output into findings."""

import csv
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import defusedxml.ElementTree as ET  # Safe against XML attacks (Bandit B314); same API as xml.etree.

from prescan import make_finding

TIMEOUT_SECONDS = 60

# Bandit test IDs mapped to our catalog. Bandit results not listed here are skipped,
# because the app may only report catalog issue types.
BANDIT_TO_CATALOG = {
    "B105": "SEC01", "B106": "SEC01", "B107": "SEC01",  # hard-coded passwords
    "B608": "SEC02",                                    # SQL built from strings
    "B602": "SEC03", "B604": "SEC03", "B605": "SEC03", "B609": "SEC03",  # shell commands
    "B102": "SEC04", "B307": "SEC04",                   # exec, eval
    "B301": "SEC05", "B302": "SEC05", "B506": "SEC05",  # pickle, marshal, yaml.load
    "B201": "SEC09",                                    # Flask debug=True
    "B303": "SEC08", "B324": "SEC08",                   # MD5 / SHA-1
    "B311": "SEC10",                                    # random for security
}

# flawfinder and cppcheck report CWE numbers; these map them to our catalog.
CWE_TO_CATALOG = {
    120: "MEM01", 119: "MEM01", 121: "MEM01", 122: "MEM01", 125: "MEM01", 126: "MEM01",
    131: "MEM01", 785: "MEM01", 787: "MEM01", 788: "MEM01",          # buffer overflows
    416: "MEM02", 415: "MEM02", 672: "MEM02", 825: "MEM02",           # use-after-free, double free
    758: "MEM03", 190: "MEM03", 476: "MEM03", 457: "MEM03", 369: "MEM03", 908: "MEM03",  # undefined behaviour
    78: "SEC03", 22: "SEC06", 20: "SEC07", 327: "SEC08", 330: "SEC10", 338: "SEC10", 798: "SEC01",
}
OTHER_CPP = "OTH01"  # Anything unmapped goes here, so no scanner result is lost.
# flawfinder rule FF1013 flags every fixed-size array declaration (char buf[8];). It fires on almost
# all C++ code, so it is skipped; the real overflow (strcpy into it) is still reported on its own line.
FLAWFINDER_SKIP = {"char"}
# cppcheck messages that are about the scan itself, not about your code.
CPPCHECK_SKIP = {"missingInclude", "missingIncludeSystem", "checkersReport", "toomanyconfigs",
                 "normalCheckLevelMaxBranches", "unmatchedSuppression"}
CPP_EXTENSIONS = {".cpp", ".h", ".hpp"}

PINNED = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)(\[[^\]]*\])?\s*==\s*([^\s;#]+)")


def _run_tool(args: list[str], tool: str, use_stderr: bool = False) -> tuple[str | None, str | None]:
    """Run a scanner as a subprocess and return (its output, None), or (None, warning) if it can't run."""
    try:
        # A list of arguments and no shell=True, so file names can never be run as commands.
        # check=False: exit code 1 means "found problems", which is handled below, not an error.
        result = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False)
    except FileNotFoundError:
        return None, f"{tool} was skipped: it isn't installed (pip install -r requirements.txt)."
    except subprocess.TimeoutExpired:
        return None, f"{tool} was skipped: it took longer than {TIMEOUT_SECONDS} seconds."
    output = result.stderr if use_stderr else result.stdout  # cppcheck writes its XML to stderr.
    # Bandit and pip-audit exit with code 1 when they find problems, so only higher codes are failures.
    if result.returncode not in (0, 1) or not output.strip():
        reason = (result.stderr.strip().splitlines() or ["no output"])[-1]
        return None, f"{tool} was skipped: {reason}"
    return output, None


def _relative_name(path: Path, folder: str) -> str:
    """Return the file's path inside the scanned folder, like "app/login.py", using forward slashes."""
    try:
        return path.resolve().relative_to(Path(folder).resolve()).as_posix()
    except ValueError:
        return path.name


def run_bandit(folder: str) -> tuple[list[dict], list[str]]:
    """Run Bandit on every Python file in a folder and return (catalog findings, warnings)."""
    stdout, warning = _run_tool(
        [sys.executable, "-m", "bandit", "-r", folder, "-f", "json", "-q"], "Bandit")
    if warning:
        return [], [warning]
    try:
        report = json.loads(stdout)
    except json.JSONDecodeError:
        return [], ["Bandit was skipped: its output couldn't be read."]

    findings = []
    for result in report.get("results", []):
        issue_type = BANDIT_TO_CATALOG.get(result.get("test_id"))
        if not issue_type:
            continue
        path = Path(result["filename"])
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        findings.append(make_finding(
            issue_type, _relative_name(path, folder), result["line_number"], lines,
            explanation=f"{result['issue_text']} (Bandit {result['test_id']})",
            safer_code="", source="Bandit"))
    return findings, []


def run_pip_audit(requirements_path: str, display_name: str = "") -> tuple[list[dict], list[str]]:
    """Check the pinned packages in a requirements file for known vulnerabilities and return (findings, warnings)."""
    req_file = Path(requirements_path)
    display_name = display_name or req_file.name
    lines = req_file.read_text(encoding="utf-8", errors="replace").splitlines()

    # pip-audit can only look up an exact version, so audit the pinned lines (name==1.2.3)
    # and list the others in a warning instead of letting them fail the whole run.
    pinned, unpinned, line_of = [], [], {}
    for number, text in enumerate(lines, start=1):
        clean = text.split("#")[0].strip()
        if not clean or clean.startswith("-"):
            continue
        match = PINNED.match(clean)
        if match:
            pinned.append(f"{match.group(1)}=={match.group(3)}")
            line_of[match.group(1).lower().replace("_", "-")] = number
        else:
            unpinned.append(clean)

    warnings = []
    if unpinned:
        warnings.append(f"pip-audit only checks pinned versions (name==1.2.3). Not checked in {display_name}: "
                        + ", ".join(unpinned))
    if not pinned:
        return [], warnings

    with tempfile.TemporaryDirectory() as tmp:
        pinned_file = Path(tmp) / "requirements.txt"
        pinned_file.write_text("\n".join(pinned), encoding="utf-8")
        # --no-deps --disable-pip: look the versions up without installing anything.
        stdout, warning = _run_tool(
            [sys.executable, "-m", "pip_audit", "-r", str(pinned_file), "-f", "json",
             "--progress-spinner", "off", "--no-deps", "--disable-pip"], "pip-audit")
    if warning:
        return [], warnings + [warning + " (pip-audit needs internet)"]
    try:
        report = json.loads(stdout)
    except json.JSONDecodeError:
        return [], warnings + ["pip-audit was skipped: its output couldn't be read."]

    findings = []
    for dep in report.get("dependencies", []):
        vulns = dep.get("vulns", [])
        if not vulns:
            continue
        ids = sorted({v["id"] for v in vulns})
        fixes = sorted({fv for v in vulns for fv in v.get("fix_versions", [])},
                       key=lambda v: [int(p) if p.isdigit() else 0 for p in v.split(".")])
        line = line_of.get(dep["name"].lower().replace("_", "-"), 0)
        findings.append(make_finding(
            "DEP01", display_name, line, lines,
            explanation=(f"{dep['name']} {dep['version']} has {len(ids)} known "
                         f"vulnerabilit{'y' if len(ids) == 1 else 'ies'}: {', '.join(ids[:5])}"
                         f"{' and more' if len(ids) > 5 else ''}."),
            safer_code=f"{dep['name']}>={fixes[-1]}" if fixes else "Upgrade to the latest version.",
            source="pip-audit"))
    return findings, warnings


def map_cwe(cwe_text: str) -> str:
    """Turn a CWE list such as "CWE-119!/CWE-120" into a catalog ID, or "OTH01" if none of them fit."""
    for number in re.findall(r"\d+", cwe_text or ""):
        if int(number) in CWE_TO_CATALOG:
            return CWE_TO_CATALOG[int(number)]
    return OTHER_CPP


def run_flawfinder(folder: str) -> tuple[list[dict], list[str]]:
    """Run flawfinder on the C++ files in a folder and return (catalog findings, warnings)."""
    stdout, warning = _run_tool(
        [sys.executable, "-m", "flawfinder", "--csv", "--minlevel=2", "--quiet", "--dataonly", folder],
        "flawfinder")
    if warning:
        return [], [warning]
    findings = []
    for row in csv.DictReader(io.StringIO(stdout)):
        if row.get("Name") in FLAWFINDER_SKIP:
            continue
        path = Path(row["File"])
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        findings.append(make_finding(
            map_cwe(row.get("CWEs", "")), _relative_name(path, folder), int(row["Line"]), lines,
            explanation=f"{row['Name']}(): {row['Warning']} (flawfinder level {row['Level']})",
            safer_code=row.get("Suggestion", ""), source="flawfinder"))
    return findings, []


def find_cppcheck() -> str | None:
    """Return the path to cppcheck, looking on PATH and in the usual Windows install folder."""
    found = shutil.which("cppcheck")
    if found:
        return found
    windows_default = Path("C:/Program Files/Cppcheck/cppcheck.exe")
    return str(windows_default) if windows_default.exists() else None


def run_cppcheck(folder: str) -> tuple[list[dict], list[str]]:
    """Run cppcheck on the C++ files in a folder and return (catalog findings, warnings)."""
    cppcheck = find_cppcheck()
    if not cppcheck:
        return [], ["cppcheck was skipped: it isn't installed (see the README for how to install it)."]
    xml_text, warning = _run_tool(
        [cppcheck, "--enable=warning,portability", "--xml", "--xml-version=2", "--quiet", folder],
        "cppcheck", use_stderr=True)
    if warning:
        return [], [warning]
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return [], ["cppcheck was skipped: its output couldn't be read."]

    findings = []
    for error in root.iter("error"):
        location = error.find("location")  # The first location is where the problem is.
        if error.get("id") in CPPCHECK_SKIP or error.get("severity") == "information" or location is None:
            continue
        path = Path(location.get("file"))
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        findings.append(make_finding(
            map_cwe(error.get("cwe", "")), _relative_name(path, folder), int(location.get("line", 0)), lines,
            explanation=f"{error.get('msg')} (cppcheck {error.get('id')}, CWE-{error.get('cwe', '?')})",
            safer_code="", source="cppcheck"))
    return findings, []
