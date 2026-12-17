"""A fake call_model() that returns fixed JSON, so tests never call Gemini or Ollama and need no key or internet."""

import json

from ai_client import last_call_info

# What the fake "AI" reports for samples/vulnerable_login.py-style code. The second finding
# is deliberately made up (line 999), so tests can check the validator removes it.
FINDINGS_REPLY = {"findings": [
    {"type": "SEC06", "file": "app.py", "line": 3, "quoted_line": 'open("uploads/" + name)',
     "explanation": "A name with ../ could read files outside uploads.", "safer_code": "Use os.path.basename(name)."},
    {"type": "SEC02", "file": "app.py", "line": 999, "quoted_line": "made up", "explanation": "x", "safer_code": "x"},
]}
TEST_PLAN_REPLY = {"tests": [
    {"finding_id": 1, "name": "path traversal is blocked", "what_to_test": "../ is refused",
     "test_input": "../../etc/passwd", "expected_safe_behaviour": "File is not read",
     "how_to_check": "Assert an error is raised"},
    {"finding_id": 42, "name": "points at nothing", "what_to_test": "x", "test_input": "x",
     "expected_safe_behaviour": "x", "how_to_check": "x"},
]}

# A tiny C++ test driver and a sanitizer explanation, for the Phase 9 dynamic tests.
DRIVER_REPLY = """```cpp
#include "buffer.hpp"
#include <cstdlib>
int main(int argc, char** argv) {
    switch (std::atoi(argv[1])) {
        case 1: greet("a name that is far too long"); break;
        case 2: read_after_delete(3); break;
    }
    return 0;
}
```"""
SANITIZER_REPLY = {"error_type": "stack-buffer-overflow", "file": "buffer.cpp", "line": 10,
                   "explanation": "strcpy writes past the end of an 8-byte buffer.",
                   "fix": "Use std::string instead of a fixed char array."}

calls: list[dict] = []


def call_model(system_prompt: str, user_text: str, temperature: float = 0.2, json_mode: bool = False) -> str:
    """Record the call and return the fixed reply that fits the prompt (findings, test plan, driver or sanitizer)."""
    calls.append({"system_prompt": system_prompt, "user_text": user_text, "temperature": temperature})
    last_call_info.update(model="fake-model (test)", fell_back=False, reason="")
    if "Answer questions about the scanned code" in system_prompt:
        return "Finding 1 is a path traversal in app.py line 3."
    if "Write a C++17 main()" in system_prompt:
        return DRIVER_REPLY
    if "UndefinedBehaviorSanitizer report" in system_prompt:
        reply = SANITIZER_REPLY
    else:
        reply = TEST_PLAN_REPLY if "security test cases" in system_prompt else FINDINGS_REPLY
    return json.dumps(reply)
