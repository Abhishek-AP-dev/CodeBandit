# How Code Bandit AI works

## How a scan works

1. **Input checks.** File types, UTF-8 text, size limits, unsafe zip paths, and "is this really code?".
2. **Non-AI checks.** These are exact, never make things up, and give the same answer every time.

   | Check | What it looks for |
   |---|---|
   | Pre-scan (`prescan.py`) | `eval`/`exec`, `shell=True`, `os.system`/`os.popen`, `pickle.load(s)`, unsafe `yaml.load`, `app.run(debug=True)`, MD5/SHA-1 on passwords, and hard-coded secrets (any language) |
   | [Bandit](https://bandit.readthedocs.io) | Known Python security problems, such as SQL built from strings |
   | [pip-audit](https://pypi.org/project/pip-audit/) | Packages in `requirements.txt` with known vulnerabilities (needs internet) |
   | [flawfinder](https://dwheeler.com/flawfinder/) | Risky C/C++ functions such as `strcpy`, `sprintf` and `system()` |
   | [cppcheck](https://cppcheck.sourceforge.io/) | C++ bugs such as use-after-free, out-of-bounds array access and null pointers (separate install, see below) |

3. **AI review.** The AI looks for anything else in the catalog, in batches that fit its token budget.
4. **Validation.** Code drops any AI finding whose quoted line doesn't match the real line, whose file wasn't scanned, or whose type isn't in the catalog. The page says how many were removed.
5. **Merging.** The same file, line and issue type from several checks becomes one finding, with all the sources listed in "Found by".
6. **Dynamic tests (optional, off by default).** Tick **Run dynamic tests** to run the code in the Docker sandbox (see below). A bug the sandbox proves is added to the matching finding as "Confirmed by running it", or added as a new finding.
7. **Score.** `100 - 15 per High - 7 per Medium - 2 per Low` (never below 0). Grade A 90+, B 75+, C 60+, D 40+, else F. Code computes this, never the AI, and the page shows the calculation.

If any step fails, the report still shows what the other steps found, with a warning saying what was skipped and why.

## Limits

Up to 50 files, 3,000 lines in total, and 200 KB per file. Supported files: `.py`, `.cpp`, `.h`, `.hpp`, `requirements.txt`, and `.zip`. C++ files get the secret check, flawfinder, cppcheck and the AI review. A C++ scanner result that fits no catalog type is reported as `OTH01 Other C++ risk`, so nothing is lost.

## Ask about the report (chat)

Under the report, type a question such as "Explain finding 2 and show the fix" or "Why is that better?".
- **What the AI gets:** the findings as compact JSON, numbered like the table; the line-numbered code of the files the question names, or the file of a finding it mentions by number (a small project is sent whole); and the last 6 messages, so follow-ups like "why?" work.
- **Only about this code:** anything else, like "What's the weather?", gets "I can only help with the code you scanned and secure coding."
- **Temperature 0.4:** a little higher than the scan's 0.1, so answers read naturally. The scan stays at 0.1, so its results repeat.
- A new scan starts a new conversation.


## Files in this project

| File / folder | Purpose |
|---|---|
| `app.py` | The Streamlit page: paste or upload tabs, Scan button, score and grade, warnings, file list, findings table, and the test plan with a download button |
| `inputs.py` | Checks and loads input: file types, UTF-8, size limits, zip reading with zip-slip protection, and the "is this code?" check |
| `scan.py` | Runs a whole scan: non-AI checks, the AI review, validation, merging, the optional dynamic tests and the score |
| `sandbox.py` | `run_in_sandbox(folder, command)`: runs one command in the locked-down Docker container with a 30-second limit |
| `dynamic.py` | The dynamic tests: the AI writes a C++ test driver, which is compiled with AddressSanitizer and UBSan and run case by case; `test_*.py` files are run with pytest. Reports become findings |
| `sandbox/Dockerfile` | The sandbox image: the official gcc image plus python3 and pytest, with an ordinary user (1000) |
| `prescan.py` | Fast checks without AI: `ast` rules for risky Python calls, and regex rules for hard-coded secrets |
| `scanners.py` | `run_bandit`, `run_pip_audit`, `run_flawfinder` and `run_cppcheck`: run each tool safely, read its JSON, CSV or XML output, and convert the results to catalog findings |
| `analyzer.py` | AI review in token-sized batches, with one retry if the JSON can't be read. Also `validate_findings()` and `merge_findings()` |
| `scoring.py` | The security score, grade and breakdown |
| `chat.py` | The follow-up chat: sends the numbered findings as compact JSON, the code of the files the question is about, and the last 6 messages |
| `test_plan.py` | Asks the AI for security test cases and builds a pytest file from a fixed template |
| `catalog.py` | The 15 issue types that may be reported (ID, name, CWE, severity, description with Python and C++ examples) |
| `prompts.py` | `ANALYSIS_SYSTEM_PROMPT`, `TEST_PLAN_SYSTEM_PROMPT`, `HARNESS_SYSTEM_PROMPT`, `SANITIZER_SYSTEM_PROMPT` and `CHAT_SYSTEM_PROMPT`, written in the ICCO format (Instruction, Context, Constraints, Output) |
| `ai_client.py` | `call_model(...)`, the only file that talks to an AI. Gemini with a 60-second timeout and one retry with backoff, falling back to the local Ollama model, with a friendly `AIError` for every failure |
| `config.py` | Loads `.env`, picks the AI provider, and stops with a clear message if a needed setting is missing |
| `.streamlit/config.toml` | Hides Python stack traces from the page |
| `requirements.txt` | Python packages: streamlit, google-genai, python-dotenv, pytest, requests, bandit, pip-audit, flawfinder, defusedxml (safe XML parsing for cppcheck and pytest reports) |
| `.env.example` | Template for your settings: `AI_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `OLLAMA_MODEL`, `OLLAMA_URL` |
| `.gitignore` | Keeps `.env`, `.venv/`, `__pycache__/`, `sandbox_runs/` and `.ruff_cache/` out of git |
| `Jenkinsfile`, `Dockerfile.jenkins` | The CI pipeline: install, lint, unit tests, prompt check, Bandit self-scan and smoke test |
| `Dockerfile`, `.dockerignore` | The app's own container (Python 3.11, cppcheck, an ordinary user). `.env` is never copied into it |
| `docker-compose.yml` | Two services: `jenkins` on port 60012 and `app` on port 60011 |
| `samples/vulnerable_login.py` | Deliberately insecure: f-string SQL, hard-coded key, MD5, `os.popen`, pickle, `debug=True` |
| `samples/file_handler.py` | Deliberately insecure: path traversal |
| `samples/safe_example.py` | The same jobs done securely; should score 100, grade A |
| `samples/demo_project.zip`, `samples/make_demo_zip.py` | The demo zip (the files above, `buffer.cpp`/`.hpp` and `samples/requirements.txt`), and the script that rebuilds it |
| `samples/sample_project/` | A deliberately insecure 5-file project to zip and upload |
| `samples/buffer.cpp`, `samples/buffer.hpp` | Deliberately insecure C++: buffer overflow, use-after-free, signed overflow and command injection |
| `samples/test_network.py` | A pytest file that tries to reach the internet, to prove the sandbox has no network |
| `tests/` | 109 unit tests, including `test_prompts.py` for the prompt check stage. `fake_ai_client.py` stands in for the AI, so the tests need no key or internet |
| `docs/` | These guides: how it works, the local model, the sandbox and the CI pipeline |
| `AI_USAGE.md` | How AI tools were used to build this project |
| `start.bat`, `SETUP.md` | One-click setup and start, and the setup guide |
| `.gitattributes` | Keeps Windows line endings in `.bat` files |
