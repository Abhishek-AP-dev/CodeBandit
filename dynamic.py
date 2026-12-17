"""Dynamic tests: run C++ with AddressSanitizer/UBSan and Python with pytest, inside the Docker sandbox."""

import ast
import json
import re
import shlex
import tempfile
from pathlib import Path, PurePosixPath

import defusedxml.ElementTree as ET  # Safe against XML attacks (Bandit B314); same API as xml.etree.

import analyzer  # analyzer.call_model is used (not imported directly), so tests can swap in the fake AI.
from ai_client import AIError
from catalog import get_issue
from inputs import language_of
from prescan import make_finding
from prompts import HARNESS_SYSTEM_PROMPT, SANITIZER_SYSTEM_PROMPT
from sandbox import run_in_sandbox, sandbox_problem

RUNS_FOLDER = Path(__file__).resolve().parent / "sandbox_runs"  # Ignored by git.
DRIVER_NAME = "codebandit_driver.cpp"
COMPILE_FAILED = "The generated test didn't compile, so dynamic tests were skipped for this file."
SANITIZER_ENV = {"ASAN_OPTIONS": "detect_leaks=0",  # LeakSanitizer doesn't work inside containers.
                 "UBSAN_OPTIONS": "print_stacktrace=1:halt_on_error=1"}
COMPILE_FLAGS = "-std=c++17 -g -O1 -fno-omit-frame-pointer -fsanitize=address,undefined"
MAX_CASES = 20
MAIN_FUNCTION = re.compile(r"\bint\s+main\s*\(")
CASE_LABEL = re.compile(r"\bcase\s+(\d+)\s*:")
ASAN_ERROR = re.compile(r"ERROR: AddressSanitizer: (.+?)(?: on |$)", re.MULTILINE)
UBSAN_ERROR = re.compile(r"(/src/[^\s:]+):(\d+):\d+: runtime error: (.+)")
STACK_FRAME = re.compile(r"#\d+ 0x[0-9a-f]+ in .*?(/src/[^\s:]+):(\d+)")
SOURCES = {"asan": "AddressSanitizer (sandbox)", "ubsan": "UBSan (sandbox)", "pytest": "pytest (sandbox)"}


# ---------- Shared helpers ----------

def write_files(folder: Path, files: dict[str, str]) -> None:
    """Write the scanned files into the run folder, keeping their relative paths."""
    for name, text in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def strip_fences(reply: str) -> str:
    """Remove a ``` code fence around a reply, in case the model adds one anyway."""
    text = reply.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip() + "\n"


# ---------- C++: test driver, sanitizers and their reports ----------

def build_harness_message(files: dict[str, str]) -> str:
    """Build the AI's input for the test driver: which header to include, and the user's C++ code."""
    headers = [name for name in files if name.endswith((".h", ".hpp"))]
    if headers:
        include = "Include the user's header(s) like this: " + " ".join(
            f'#include "{name}"' for name in headers)
    else:
        include = "There is no header file: declare each function you call above main()."
    code = "\n\n".join(f"// File: {name}\n{text}" for name, text in files.items())
    return f"{include}\n\nThe user's C++ code:\n\n{code}"


def count_cases(driver: str) -> int:
    """Count the numbered cases in the driver's switch, so each one can run as its own process."""
    return min(len(set(CASE_LABEL.findall(driver))), MAX_CASES)


def classify_asan(kind: str) -> str:
    """Map an AddressSanitizer error kind (e.g. "heap-use-after-free") to a catalog ID."""
    if "overflow" in kind or "underflow" in kind:
        return "MEM01"
    if any(word in kind for word in ("use-after", "double-free", "free on address")):
        return "MEM02"
    if "SEGV" in kind:
        return "MEM03"  # Usually a null or wild pointer, which is undefined behaviour.
    return "OTH01"


def parse_sanitizer_report(output: str, user_files: set[str]) -> dict | None:
    """Find the first ASan or UBSan error in a run's output and return its type, file, line and kind."""
    asan = ASAN_ERROR.search(output)
    ubsan = UBSAN_ERROR.search(output)
    if not asan and not ubsan:
        return None
    if asan and (not ubsan or asan.start() < ubsan.start()):
        kind = asan.group(1).strip()
        # The first stack frame inside the user's files (not the driver) is where the bug is.
        for path, line in STACK_FRAME.findall(output[asan.start():]):
            name = str(PurePosixPath(path).relative_to("/src"))
            if name in user_files:
                return {"tool": "asan", "type": classify_asan(kind), "file": name, "line": int(line), "kind": kind}
        return {"tool": "asan", "type": classify_asan(kind), "file": None, "line": None, "kind": kind}
    name = str(PurePosixPath(ubsan.group(1)).relative_to("/src"))
    kind = ubsan.group(3).strip()
    catalog_type = "MEM01" if "out of bounds" in kind else "MEM03"
    return {"tool": "ubsan", "type": catalog_type, "file": name if name in user_files else None,
            "line": int(ubsan.group(2)), "kind": kind}


def explain_report(report: str) -> tuple[str, str]:
    """Ask the AI to explain a raw sanitizer report; return (explanation, fix), or ("", "") if it can't."""
    try:
        # The memory map after "Shadow bytes" is long and only useful to experts, so it's left out.
        short_report = report.split("Shadow bytes around", 1)[0][:4000]
        reply = analyzer.call_model(SANITIZER_SYSTEM_PROMPT, short_report, temperature=0.1, json_mode=True)
        data = json.loads(strip_fences(reply))
    except (AIError, ValueError):
        return "", ""
    if not isinstance(data, dict):
        return "", ""
    return str(data.get("explanation", "")), str(data.get("fix", ""))


def split_cases(output: str) -> list[tuple[int, str]]:
    """Split the combined output of all runs into (case number, that case's output)."""
    parts = re.split(r"^=== CASE (\d+) ===$", output, flags=re.MULTILINE)
    return [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def run_cpp_dynamic(files: dict[str, str]) -> dict:
    """Build a test driver for the C++ files, run it with sanitizers in the sandbox, and return findings."""
    out = {"findings": [], "results": [], "warnings": [], "driver": ""}
    cpp_files = {n: t for n, t in files.items() if language_of(n) == "C++"}
    sources = [n for n in cpp_files if n.endswith(".cpp")]
    if not sources:
        return out

    with_main = [n for n in sources if MAIN_FUNCTION.search(cpp_files[n])]
    if with_main:
        driver = ""  # The code already has its own main(), so it's run as it is.
    else:
        try:
            reply = analyzer.call_model(HARNESS_SYSTEM_PROMPT, build_harness_message(cpp_files), temperature=0.1)
        except AIError as err:
            out["warnings"].append(f"C++ dynamic tests skipped: {err}")
            return out
        driver = strip_fences(reply)
        out["driver"] = driver

    RUNS_FOLDER.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNS_FOLDER) as tmp:
        folder = Path(tmp)
        write_files(folder, cpp_files)
        compile_list = list(sources)
        if driver:
            (folder / DRIVER_NAME).write_text(driver, encoding="utf-8")
            compile_list.append(DRIVER_NAME)
        quoted = " ".join(shlex.quote(f"/src/{n}") for n in compile_list)  # File names never run as code.
        include_dirs = sorted({str(PurePosixPath("/src", n).parent) for n in cpp_files})
        includes = " ".join(f"-I{shlex.quote(d)}" for d in include_dirs)

        # Step 1: only check the syntax, so a broken driver gives a clear message.
        check = run_in_sandbox(str(folder), ["sh", "-c", f"g++ -std=c++17 -fsyntax-only {includes} {quoted}"])
        if check["skipped"] or check["timed_out"]:
            out["warnings"].append(check["message"])
            return out
        if check["exit_code"] != 0:
            out["warnings"].append(COMPILE_FAILED)
            return out

        # Step 2: compile with the sanitizers, then run each test case as its own process.
        cases = count_cases(driver) if driver else 0
        numbers = " ".join(str(n) for n in range(1, cases + 1)) or "1"
        script = (f"g++ {COMPILE_FLAGS} {includes} {quoted} -o /work/test 2>&1 || exit 97\n"
                  f'for i in {numbers}; do echo "=== CASE $i ==="; /work/test "$i" 2>&1; done')
        run = run_in_sandbox(str(folder), ["sh", "-c", script], env=SANITIZER_ENV)

    if run["skipped"] or run["timed_out"]:
        out["warnings"].append(run["message"])
        return out
    if run["exit_code"] == 97:
        out["warnings"].append(COMPILE_FAILED)
        return out

    seen = set()
    for number, case_output in split_cases(run["stdout"]):
        report = parse_sanitizer_report(case_output, set(cpp_files))
        label = f"C++ case {number}" if driver else ", ".join(with_main)
        if report is None:
            out["results"].append({"test": label, "result": "passed", "message": "No sanitizer errors"})
            continue
        where = f"{report['file']} line {report['line']}" if report["file"] else "the generated test driver"
        out["results"].append({"test": label, "result": "failed", "message": f"{report['kind']} in {where}"})
        key = (report["file"], report["line"], report["type"])
        if report["file"] is None or key in seen:
            continue  # A bug in the driver itself isn't the user's, and one finding per line is enough.
        seen.add(key)
        explanation, fix = explain_report(case_output)
        tool_name = "AddressSanitizer" if report["tool"] == "asan" else "UBSan"
        lines = cpp_files[report["file"]].splitlines()
        out["findings"].append(make_finding(
            report["type"], report["file"], report["line"], lines,
            explanation=explanation or f"{tool_name} reported: {report['kind']}.",
            safer_code=fix, source=SOURCES[report["tool"]]))
    return out


# ---------- Python: pytest files ----------

def is_test_file(name: str) -> bool:
    """Return True for pytest files: test_*.py or *_test.py."""
    base = PurePosixPath(name).name
    return base.endswith(".py") and (base.startswith("test_") or base.endswith("_test.py"))


def finding_links(test_files: dict[str, str]) -> dict[str, tuple[str, str, int]]:
    """Read the Phase 7 template variables (finding = ..., location = ...) to link each test to a finding."""
    links = {}
    for text in test_files.values():
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            values = {target.id: stmt.value.value for stmt in node.body if isinstance(stmt, ast.Assign)
                      for target in stmt.targets if isinstance(target, ast.Name)
                      and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)}
            place = re.fullmatch(r"(.+) line (\d+)", values.get("location", ""))
            issue = values.get("finding", "").split(" ")[0]
            if place and get_issue(issue):
                links[node.name] = (issue, place.group(1), int(place.group(2)))
    return links


def parse_junit(xml_text: str) -> list[dict]:
    """Read pytest's JUnit XML report and return one result (passed, failed, skipped) per test."""
    results = []
    for case in ET.fromstring(xml_text).iter("testcase"):
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        if problem is not None:
            message = (problem.get("message") or "").strip().splitlines()
            results.append({"test": case.get("name"), "result": "failed", "message": message[0][:200] if message else ""})
        elif case.find("skipped") is not None:
            results.append({"test": case.get("name"), "result": "skipped",
                            "message": (case.find("skipped").get("message") or "")[:200]})
        else:
            results.append({"test": case.get("name"), "result": "passed", "message": ""})
    return results


def run_python_dynamic(files: dict[str, str]) -> dict:
    """Run the uploaded pytest files in the sandbox; failing tests linked to a finding become findings."""
    out = {"findings": [], "results": [], "warnings": []}
    python_files = {n: t for n, t in files.items() if language_of(n) == "Python"}
    tests = {n: t for n, t in python_files.items() if is_test_file(n)}
    if not python_files:
        return out
    if not tests:
        out["warnings"].append("No pytest files (test_*.py) were included, so Python dynamic tests were skipped.")
        return out

    RUNS_FOLDER.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNS_FOLDER) as tmp:
        write_files(Path(tmp), python_files)
        quoted = " ".join(shlex.quote(f"/src/{n}") for n in tests)
        script = (f"cd /src && python3 -m pytest -q -p no:cacheprovider --junitxml=/work/report.xml {quoted}"
                  " > /work/output.txt 2>&1; echo '<<<JUNIT>>>'; cat /work/report.xml")
        run = run_in_sandbox(tmp, ["sh", "-c", script], env={"PYTHONDONTWRITEBYTECODE": "1"})

    if run["skipped"] or run["timed_out"]:
        out["warnings"].append(run["message"])
        return out
    try:
        results = parse_junit(run["stdout"].split("<<<JUNIT>>>", 1)[1].strip())
    except (IndexError, ET.ParseError):
        out["warnings"].append("pytest didn't produce a report, so Python dynamic tests were skipped.")
        return out

    out["results"] = results
    links = finding_links(tests)
    for result in results:
        link = links.get(result["test"])
        if result["result"] != "failed" or not link or link[1] not in python_files:
            continue
        issue, name, line = link
        out["findings"].append(make_finding(
            issue, name, line, python_files[name].splitlines(),
            explanation=f"Your security test {result['test']} failed: {result['message']}",
            safer_code="", source=SOURCES["pytest"]))
    return out


# ---------- Both ----------

def run_dynamic_tests(files: dict[str, str]) -> dict:
    """Run every dynamic test that fits the files and return {findings, results, warnings, driver}."""
    problem = sandbox_problem()
    if problem:
        return {"findings": [], "results": [], "warnings": [problem], "driver": ""}
    cpp = run_cpp_dynamic(files)
    python = run_python_dynamic(files)
    return {"findings": cpp["findings"] + python["findings"], "results": cpp["results"] + python["results"],
            "warnings": cpp["warnings"] + python["warnings"], "driver": cpp["driver"]}
