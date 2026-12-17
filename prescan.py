"""Fast, non-AI checks: Python ast rules for risky calls, and regex rules for hard-coded secrets."""

import ast
import re

SOURCE = "Pre-scan"

# Calls that run a shell or start a process; shell=True on these is command injection risk.
SUBPROCESS_CALLS = {"subprocess.run", "subprocess.call", "subprocess.Popen",
                    "subprocess.check_call", "subprocess.check_output"}
# These always go through the system shell, so they don't need shell=True to be risky.
SHELL_CALLS = {"os.system", "os.popen"}
PICKLE_CALLS = {"pickle.load", "pickle.loads", "cPickle.load", "cPickle.loads"}
SAFE_YAML_LOADERS = {"SafeLoader", "CSafeLoader"}
WEAK_HASHES = {"hashlib.md5", "hashlib.sha1"}
PASSWORD_WORDS = re.compile(r"pass|pwd|pw\b", re.IGNORECASE)

# Regex rules for secrets. Each is (name, pattern). They work on any language, not just Python.
SECRET_PATTERNS = [
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("API key starting with sk-", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    # A variable whose name sounds secret, set to a literal string: password = "hunter2"
    ("secret-looking variable", re.compile(
        r"""(?i)\b\w*(?:password|passwd|pwd|secret|token|api_?key|access_?key|auth_?key)\w*\s*[:=]\s*["'][^"'\s]{4,}["']""")),
]
# Values that are obviously placeholders, so they aren't reported as real secrets.
PLACEHOLDER = re.compile(r"your[-_]|example|changeme|placeholder|xxxx|<.*>", re.IGNORECASE)


def make_finding(issue_type: str, filename: str, line: int, code_lines: list[str],
                 explanation: str, safer_code: str, source: str = SOURCE) -> dict:
    """Build a finding in the same shape the AI uses, so all findings can share one table."""
    quoted = code_lines[line - 1] if 0 < line <= len(code_lines) else ""
    return {"type": issue_type, "file": filename, "line": line, "quoted_line": quoted.strip(),
            "explanation": explanation, "safer_code": safer_code, "source": source}


def _call_name(node: ast.Call) -> str:
    """Return a call's dotted name, like "os.system" for os.system(...), or "" if it has none."""
    parts = []
    target = node.func
    while isinstance(target, ast.Attribute):
        parts.append(target.attr)
        target = target.value
    if isinstance(target, ast.Name):
        parts.append(target.id)
        return ".".join(reversed(parts))
    return ""


def _keyword_is_true(node: ast.Call, name: str) -> bool:
    """Return True if the call passes name=True, for example shell=True."""
    return any(k.arg == name and isinstance(k.value, ast.Constant) and k.value.value is True
               for k in node.keywords)


def _yaml_loader_is_safe(node: ast.Call) -> bool:
    """Return True if a yaml.load call passes a SafeLoader as its Loader."""
    loaders = [k.value for k in node.keywords if k.arg == "Loader"] + node.args[1:2]
    for loader in loaders:
        name = loader.attr if isinstance(loader, ast.Attribute) else getattr(loader, "id", "")
        if name in SAFE_YAML_LOADERS:
            return True
    return False


def _check_call(node: ast.Call, filename: str, lines: list[str]) -> dict | None:
    """Return a finding if this one function call matches a risky pattern, else None."""
    name = _call_name(node)
    line = node.lineno

    if name in ("eval", "exec"):
        return make_finding("SEC04", filename, line, lines,
                            f"{name}() runs text as Python code, so if a user controls that text they can run anything.",
                            "Use ast.literal_eval() for data, or avoid evaluating text at all.")
    if name in SUBPROCESS_CALLS and _keyword_is_true(node, "shell"):
        return make_finding("SEC03", filename, line, lines,
                            "shell=True sends the command through the system shell, so user input can add extra commands.",
                            'Pass a list and drop shell=True, e.g. subprocess.run(["ping", "-c", "1", host])')
    if name in SHELL_CALLS:
        return make_finding("SEC03", filename, line, lines,
                            f"{name}() always runs through the system shell, so user input can add extra commands.",
                            'Use subprocess.run([...]) with a list of arguments instead.')
    if name in PICKLE_CALLS:
        return make_finding("SEC05", filename, line, lines,
                            "Unpickling (loading pickle data) can run code hidden in the data, so never load untrusted pickle data.",
                            "Use json.loads() for data from users or the network.")
    if name == "yaml.load" and not _yaml_loader_is_safe(node):
        return make_finding("SEC05", filename, line, lines,
                            "yaml.load without SafeLoader can create arbitrary Python objects from the YAML text.",
                            "Use yaml.safe_load(data).")
    if name.endswith(".run") and _keyword_is_true(node, "debug"):
        return make_finding("SEC09", filename, line, lines,
                            "Debug mode shows detailed errors and an interactive debugger that attackers can use.",
                            "app.run(debug=False), and turn debug on only on your own machine.")
    if name in WEAK_HASHES and PASSWORD_WORDS.search(ast.unparse(node)):
        return make_finding("SEC08", filename, line, lines,
                            f"{name.split('.')[1].upper()} is fast to crack, so it is unsafe for passwords.",
                            "Use a password hash such as hashlib.scrypt, bcrypt or argon2.")
    return None


def syntax_error_line(code: str) -> int | None:
    """Return the line of the first Python syntax error, or None if the code parses."""
    try:
        ast.parse(code)
    except SyntaxError as err:
        return err.lineno or 0
    return None


def prescan_python(code: str, filename: str) -> tuple[list[dict], list[str]]:
    """Parse Python code with ast and return (findings for risky calls, warnings)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as err:
        return [], [f"Syntax error in {filename}, line {err.lineno}; the pre-scan skipped this file."]
    lines = code.splitlines()
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            finding = _check_call(node, filename, lines)
            if finding:
                findings.append(finding)
    return sorted(findings, key=lambda f: f["line"]), []


def scan_secrets(code: str, filename: str) -> list[dict]:
    """Check every line with the secret regexes and return a finding for each likely secret."""
    lines = code.splitlines()
    findings = []
    for number, text in enumerate(lines, start=1):
        for label, pattern in SECRET_PATTERNS:
            match = pattern.search(text)
            if match and not PLACEHOLDER.search(match.group(0)):
                findings.append(make_finding(
                    "SEC01", filename, number, lines,
                    f"This looks like a hard-coded {label}. Anyone who can read the code or its Git history can use it.",
                    'Load it from the environment instead, e.g. os.getenv("API_KEY")'))
                break  # One secret finding per line is enough.
    return findings
