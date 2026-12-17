# AI usage notes

This project uses AI in different ways: as part of the app, and as a tool to help build it.

## AI inside the app

| Where | Model | What it does | What it may not do |
|---|---|---|---|
| Code review (`analyzer.py`) | Gemini, or the local `qwen2.5-coder:7b` | Finds catalog issues the scanners missed, and explains scanner findings in plain English | Decide severity or the score, or report a type outside the catalog. Any finding whose quoted line doesn't match the real line is removed |
| Test plan (`test_plan.py`) | Same | Suggests security test cases | Write code: its text only goes into a fixed pytest template as strings |
| C++ test driver (`dynamic.py`) | Same | Writes a `main()` that calls the user's functions with edge-case inputs | Run outside the sandbox. It's syntax-checked first |
| Sanitizer explanations (`dynamic.py`) | Same | Explains an ASan or UBSan report | Decide the file, line or type: code reads those from the report |
| Chat (`chat.py`) | Same | Answers questions about the report | Discuss anything other than the scanned code and secure coding |

All five prompts are in `prompts.py`, written in the ICCO format. Temperature is 0.1 for everything except the chat (0.4), so scan results repeat.

