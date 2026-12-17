# Code Bandit AI

## 1. Project Title and Description

**Code Bandit AI checks how secure your AI-written code is, and explains every problem in plain English.**

Paste code or upload a project (Python or C++), click **Scan**, and get one report with a security score from 0 to 100 and a grade. Every finding shows which check found it, why it's dangerous and a safer version of the line. You can then:

- run the code in a locked-down Docker sandbox, to prove memory bugs with AddressSanitizer and UBSan,
- generate a security test plan and download it as a pytest file,
- ask follow-up questions about the report in a chat.

Code Bandit AI only checks code you own. Static checks read the code. Dynamic checks (sanitizers and tests) run inside a locked-down Docker sandbox with no network. It never attacks a running system. The name comes from [Bandit](https://bandit.readthedocs.io), the Python scanner it builds on and goes beyond.

How each part works is explained in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## 2. Problem Statement

More and more code is written with AI help, and it often ships with security mistakes nobody reviewed: hard-coded keys, injectable queries, unsafe memory use. Existing scanners each catch one kind of problem and produce reports beginners struggle to read. Code Bandit AI runs several security checks on a codebase you own, uses AI to explain and test what they find, and gives one clear report with a security score, so you know how safe your AI-written code is before you ship it.

It's for students and junior developers who build with AI coding tools in Python or C++.

## 3. Technology Stack

| Part | Technology |
|---|---|
| Language and web app | Python 3.11, [Streamlit](https://streamlit.io) |
| AI | Google Gemini (`google-genai`, free tier), with a local [Ollama](https://ollama.com) model (`qwen2.5-coder:7b`) as the fallback |
| Python checks | Own `ast` and regex pre-scan, [Bandit](https://bandit.readthedocs.io), [pip-audit](https://pypi.org/project/pip-audit/) |
| C++ checks | [flawfinder](https://dwheeler.com/flawfinder/), [cppcheck](https://cppcheck.sourceforge.io/) |
| Dynamic tests | Docker sandbox with g++ AddressSanitizer and UndefinedBehaviorSanitizer, and pytest |
| Testing and CI | pytest (109 tests, with a fake AI client), ruff, Jenkins in Docker |
| Packaging | Docker and Docker Compose |

## 4. Setup Instructions

**Quickest way:** after cloning, double-click `start.bat`. It does steps 2 to 8 for you, and starts the app. See [SETUP.md](SETUP.md).

You need Windows with [Python 3.11](https://www.python.org/downloads/) and [Git](https://git-scm.com). The steps by hand use PowerShell.

1. Get the code:

   ```powershell
   git clone https://github.com/Abhishek-AP-dev/CodeBandit.git
   cd CodeBandit
   ```

2. Create a virtual environment and install the packages:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

   `python -m pip` always uses the venv's own pip. In the fresh-clone test, plain `pip` was blocked from running ("Access is denied"). If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

3. Create your settings file:

   ```powershell
   copy .env.example .env
   ```

   Open `.env` and replace `your-key-here` with your own free key from [Google AI Studio](https://aistudio.google.com/apikey). Never commit `.env`. If the default model is busy, set `GEMINI_MODEL=gemini-3.5-flash-lite`.

4. Optional: install the local model, so the app still works when Gemini is busy or offline. Install [Ollama](https://ollama.com/download), then run `ollama pull qwen2.5-coder:7b`. Which model fits your computer, and what to change in `.env`, is in [docs/OLLAMA.md](docs/OLLAMA.md).

5. Optional: install cppcheck for complete C++ scans:

   ```powershell
   winget install --id Cppcheck.Cppcheck --exact
   ```

6. Optional: for dynamic tests, start [Docker Desktop](https://www.docker.com/products/docker-desktop/) and build the sandbox image once (about 2 GB). See [docs/SANDBOX.md](docs/SANDBOX.md).

   ```powershell
   docker build -t codebandit-sandbox sandbox
   ```

7. Check the setup. This prints which AI will be used (`gemini` once your key is in `.env`, or `ollama`), or says which setting is missing:

   ```powershell
   python -c "import config; print(config.load_settings()['provider'])"
   ```

8. Start the app:

   ```powershell
   python -m streamlit run app.py
   ```

   Your browser opens at http://localhost:8501.

To run the tests: `python -m pytest tests` and `python -m ruff check .` (install ruff with `python -m pip install ruff`). The Jenkins pipeline is explained in [docs/CI.md](docs/CI.md).

### Option B: run the app in Docker

After steps 1 and 3, with Docker Desktop running:

```powershell
docker compose up --build -d app
```

Open http://localhost:60011. Your `.env` is read when the container starts, and `.dockerignore` keeps it out of the image. Stop it with `docker compose stop app`. Dynamic tests don't run inside the app container, because giving a container control of Docker is itself a security risk. To use the sandbox, run the app with `python -m streamlit run app.py`.

## 5. Usage Examples

### Example 1: an insecure project

Upload `samples/demo_project.zip` in the **Upload files or a .zip** tab, tick **Run dynamic tests**, and click **Scan**. It contains `vulnerable_login.py`, `file_handler.py`, `buffer.cpp` with `buffer.hpp`, `safe_example.py` and a `requirements.txt` with old packages.

Output:
- **Security score 0 / 100, grade F**, with the working shown, for example `100 - 8 High x 15 - 5 Medium x 7 - 1 Low x 2 = 0`.
- About 14 to 16 findings, depending on which AI answers. Some examples:

  | Severity | Issue | Where | Found by |
  |---|---|---|---|
  | High | MEM01 Buffer overflow | `buffer.cpp` line 10 (`strcpy`) | flawfinder + AddressSanitizer (sandbox) |
  | High | MEM02 Use-after-free | `buffer.cpp` line 17 | cppcheck + AddressSanitizer (sandbox) |
  | High | SEC02 SQL injection | `vulnerable_login.py` line 16 (f-string query) | Bandit + AI |
  | High | SEC06 Path traversal | `file_handler.py` line 10 | AI (Gemini) |
  | Medium | DEP01 Vulnerable dependency | `requirements.txt` line 1 (`flask==0.12`) | pip-audit |
  | Medium | MEM03 Undefined behaviour | `buffer.cpp` line 21 (signed overflow) | UBSan (sandbox) |

- The **Dynamic test results** table lists each C++ test case, such as "stack-buffer-overflow in buffer.cpp line 10", and shows the test driver the AI wrote.
- **Generate test plan** gives security test cases and a `test_security.py` download.
- In the chat, "Why is finding 1 dangerous, and how do I fix it?" explains the `strcpy` overflow and suggests `snprintf(buffer, sizeof(buffer), "%s", name);`. "What's the weather?" gets "I can only help with the code you scanned and secure coding."

### Example 2: safe code

Paste `samples/safe_example.py` in the **Paste code** tab (file name `safe_example.py`) and click **Scan**. It does the same jobs as `vulnerable_login.py`, securely: parameterised SQL, PBKDF2 password hashing, `secrets` tokens, a checked file path and the key read from the environment.

Output: **Security score 100 / 100, grade A**, and "No issues from the catalog were found."

## 6. Known Limitations

- It can miss issues outside its 15-item catalog, and it may flag safe code as risky. For example, the local 7B model reported a path traversal in `safe_example.py` on a line that already checks the path; Gemini doesn't. The validator removes AI findings that quote a wrong line, but not wrong judgements about a real line.
- It isn't a replacement for a professional security review.
- Sanitizers only catch bugs on code paths the generated test driver actually runs, and leak detection is off inside the sandbox (LeakSanitizer often fails in containers).
- Docker isolation is strong but not perfect, so only scan code you own and trust enough to run.
- pip-audit needs internet access and only checks pinned versions (`name==1.2.3`). cppcheck needs a separate install.
- Gemini's free tier has daily limits and is sometimes busy. Then the app waits up to about 60 seconds before switching to the local model, which finds fewer issues.

## 7. Future Improvements

- Save scan history in SQLite, to compare scores before and after fixes.
- A GitHub Action that runs Code Bandit AI on every pull request.
- More languages, such as JavaScript with ESLint security rules and `npm audit`.
- Remember for a few minutes when Gemini is busy, and go straight to the local model, so scans don't wait 60 seconds first.
