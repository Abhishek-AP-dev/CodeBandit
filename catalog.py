"""The list of security issue types Code Bandit AI is allowed to report."""

CATALOG = [
    {"id": "SEC01", "name": "Hard-coded secret", "cwe": 798, "severity": "High",
     "description": "A password, API key or token is written directly in the code (Python: API_KEY = \"sk-...\"; C++: const char* key = \"...\")."},
    {"id": "SEC02", "name": "SQL injection", "cwe": 89, "severity": "High",
     "description": "User input is joined into an SQL query instead of passed as a parameter."},
    {"id": "SEC03", "name": "Command injection", "cwe": 78, "severity": "High",
     "description": "User input reaches a shell command, so extra commands can be run (Python: os.system, shell=True; C++: system(), popen())."},
    {"id": "SEC04", "name": "Code injection via eval/exec", "cwe": 94, "severity": "High",
     "description": "eval() or exec() runs text that a user can control as code."},
    {"id": "SEC05", "name": "Unsafe deserialisation", "cwe": 502, "severity": "High",
     "description": "Untrusted data is loaded with pickle or unsafe YAML, which can run code."},
    {"id": "SEC06", "name": "Path traversal", "cwe": 22, "severity": "High",
     "description": "A user-supplied path with ../ can read or write files outside the intended folder."},
    {"id": "SEC07", "name": "Missing input validation", "cwe": 20, "severity": "Medium",
     "description": "Input is used without checking its type, length or range (C++: using argv or a size from the user unchecked)."},
    {"id": "SEC08", "name": "Weak hashing", "cwe": 327, "severity": "Medium",
     "description": "MD5 or SHA-1 is used for passwords or security checks."},
    {"id": "SEC09", "name": "Debug mode or verbose errors", "cwe": 489, "severity": "Medium",
     "description": "Debug mode or full error details are exposed to users."},
    {"id": "SEC10", "name": "Insecure randomness", "cwe": 330, "severity": "Low",
     "description": "Predictable random numbers are used for tokens or passwords (Python: random instead of secrets; C++: rand())."},
    {"id": "MEM01", "name": "Buffer overflow", "cwe": 120, "severity": "High",
     "description": "C++: data is copied into a buffer without checking it fits, or an array is read or written past its end (strcpy, strcat, sprintf, gets, buf[10] on char buf[4])."},
    {"id": "MEM02", "name": "Use-after-free", "cwe": 416, "severity": "High",
     "description": "C++: memory is used after delete or free, or freed twice (delete p; then *p, or returning a deleted pointer)."},
    {"id": "MEM03", "name": "Undefined behaviour", "cwe": 758, "severity": "Medium",
     "description": "C++: code relies on behaviour the language does not define (signed integer overflow, shifting by too many bits, null pointer dereference, uninitialised variables)."},
    {"id": "DEP01", "name": "Vulnerable dependency", "cwe": 1395, "severity": "Medium",
     "description": "A package version with a known security vulnerability is used."},
    # Catch-all, so a C++ scanner result that fits none of the types above is never lost.
    {"id": "OTH01", "name": "Other C++ risk", "cwe": 710, "severity": "Low",
     "description": "C++: another risky pattern a scanner reported, such as a memory leak or a format string bug."},
]

# Lower number = more serious, used to sort findings.
SEVERITY_RANK = {"High": 0, "Medium": 1, "Low": 2}

_BY_ID = {issue["id"]: issue for issue in CATALOG}


def get_issue(issue_id: str) -> dict | None:
    """Return the catalog entry for an issue ID such as "SEC03", or None if it isn't in the catalog."""
    return _BY_ID.get(issue_id)


def catalog_for_prompt() -> str:
    """Return the catalog as short text lines that can be pasted into a system prompt."""
    return "\n".join(
        f"  {i['id']} {i['name']} (CWE-{i['cwe']}): {i['description']}" for i in CATALOG
    )
