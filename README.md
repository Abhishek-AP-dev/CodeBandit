# Code Bandit AI

A Streamlit app that uses the Gemini API (through the `google-genai` SDK), or a local model through Ollama, to find security problems in code you own.

**Status: Phase 8 done.** Paste code or upload files (or a `.zip` of a small project), click **Scan**, and get a scored security report. Then generate a security test plan and download it as a pytest file.

### How a scan works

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
6. **Score.** `100 - 15 per High - 7 per Medium - 2 per Low` (never below 0). Grade A 90+, B 75+, C 60+, D 40+, else F. Code computes this, never the AI, and the page shows the calculation.

If any step fails, the report still shows what the other steps found, with a warning saying what was skipped and why.

### Limits

Up to 50 files, 3,000 lines in total, and 200 KB per file. Supported files: `.py`, `.cpp`, `.h`, `.hpp`, `requirements.txt`, and `.zip`. C++ files get the secret check, flawfinder, cppcheck and the AI review. A C++ scanner result that fits no catalog type is reported as `OTH01 Other C++ risk`, so nothing is lost.

## What's here so far

| File / folder | Purpose |
|---|---|
| `app.py` | The Streamlit page: paste or upload tabs, Scan button, score and grade, warnings, file list, findings table, and the test plan with a download button |
| `inputs.py` | Checks and loads input: file types, UTF-8, size limits, zip reading with zip-slip protection, and the "is this code?" check |
| `scan.py` | Runs a whole scan: non-AI checks, the AI review, validation, merging and the score |
| `prescan.py` | Fast checks without AI: `ast` rules for risky Python calls, and regex rules for hard-coded secrets |
| `scanners.py` | `run_bandit`, `run_pip_audit`, `run_flawfinder` and `run_cppcheck`: run each tool safely, read its JSON, CSV or XML output, and convert the results to catalog findings |
| `analyzer.py` | AI review in token-sized batches, with one retry if the JSON can't be read. Also `validate_findings()` and `merge_findings()` |
| `scoring.py` | The security score, grade and breakdown |
| `test_plan.py` | Asks the AI for security test cases and builds a pytest file from a fixed template |
| `catalog.py` | The 15 issue types that may be reported (ID, name, CWE, severity, description with Python and C++ examples) |
| `prompts.py` | `ANALYSIS_SYSTEM_PROMPT` and `TEST_PLAN_SYSTEM_PROMPT`, written in the ICCO format (Instruction, Context, Constraints, Output) |
| `ai_client.py` | `call_model(...)`, the only file that talks to an AI. Gemini with a 60-second timeout and one retry with backoff, falling back to the local Ollama model, with a friendly `AIError` for every failure |
| `config.py` | Loads `.env`, picks the AI provider, and stops with a clear message if a needed setting is missing |
| `.streamlit/config.toml` | Hides Python stack traces from the page |
| `requirements.txt` | Python packages: streamlit, google-genai, python-dotenv, pytest, requests, bandit, pip-audit, flawfinder |
| `.env.example` | Template for your settings: `AI_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `OLLAMA_MODEL`, `OLLAMA_URL` |
| `.gitignore` | Keeps `.env`, `.venv/`, `__pycache__/`, `sandbox_runs/` and `.ruff_cache/` out of git |
| `Jenkinsfile`, `Dockerfile.jenkins`, `docker-compose.yml` | The CI pipeline: install, lint with ruff, run the tests |
| `samples/vulnerable_login.py` | A deliberately insecure single file to scan |
| `samples/sample_project/` | A deliberately insecure 5-file project to zip and upload |
| `samples/buffer.cpp`, `samples/buffer.hpp` | Deliberately insecure C++: buffer overflow, use-after-free, signed overflow and command injection |
| `tests/` | 88 unit tests. `fake_ai_client.py` stands in for the AI, so the tests need no key or internet |

## Setup (Windows, PowerShell)

Requires Python 3.11.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Then open `.env` and replace `your-key-here` with your own key from [Google AI Studio](https://aistudio.google.com/apikey). Never commit `.env`.

`GEMINI_MODEL` defaults to `gemini-3.8-flash`, a free-tier Flash model as of December 2026. If Google retires it, pick a current Flash model from the AI Studio models page.

### Choosing the AI (`AI_PROVIDER` in `.env`)

| Value | What happens |
|---|---|
| `auto` (default) | Uses Gemini. If Gemini is busy, rate-limited, times out or can't be reached, uses the local Ollama model instead and says so on the page. With no Gemini key, uses only the local model |
| `gemini` | Gemini only. Needs `GEMINI_API_KEY` |
| `ollama` | Local model only. No key or internet needed |

## Setting up the local model (Ollama)

The local model is the backup for when Gemini is busy, and it lets the app work with no key or internet. It runs on your own computer through [Ollama](https://ollama.com), a free program that downloads open AI models and serves them at `http://localhost:11434`.

### 1. Install Ollama

Download the Windows installer from [ollama.com/download](https://ollama.com/download) and run it. Ollama then starts by itself and runs in the background, with a llama icon in the system tray. Check it's working:

```powershell
ollama --version
```

### 2. Pick a model for your computer

The default is **`qwen2.5-coder:7b`**, a model trained specially on code, which matters for spotting security bugs. The number before the `b` is how many billion parameters it has. More parameters means better reviews, but it needs more memory and runs slower.

| Your computer | Model to use | Download size |
|---|---|---|
| NVIDIA graphics card with 8 GB or more, or 16 GB+ RAM (the default) | `qwen2.5-coder:7b` | about 4.7 GB |
| 8 GB RAM, no separate graphics card | `qwen2.5-coder:3b` | about 1.9 GB |
| Older or low-memory laptop | `qwen2.5-coder:1.5b` | about 1 GB |

To check your computer: open Task Manager (Ctrl+Shift+Esc), go to **Performance**, and look at **Memory** for RAM and **GPU** for "Dedicated GPU memory". Models with `coder` in the name do better on this app than general chat models of the same size.

### 3. Download the model

```powershell
ollama pull qwen2.5-coder:7b
```

You only do this once. To see which models you have, run `ollama list`.

### 4. Tell the app which model to use

Open your **`.env`** file. This is the only file you change. Set:

```
AI_PROVIDER=auto
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_URL=http://localhost:11434
```

- Use the exact name you pulled in step 3, including the part after the colon.
- If you leave `OLLAMA_MODEL` out, the app uses `qwen2.5-coder:7b`.
- To use only the local model, set `AI_PROVIDER=ollama`.
- Restart the app (`streamlit run app.py`) after changing `.env`.

### 5. Check it works

```powershell
ollama run qwen2.5-coder:7b "Say OK"
ollama ps
```

The first command should answer "OK". Run `ollama ps` while it's loaded: the **PROCESSOR** column should say `100% GPU` if your graphics card is doing the work. If it says `CPU`, it still works, just more slowly.

On the app page, each scan shows **"Answered by: …"**, so you can see whether Gemini or the local model replied.

### If something goes wrong

| Message in the app | Fix |
|---|---|
| "The local model isn't reachable" | Ollama isn't running. Start the Ollama app from the Start menu |
| "The local model 'X' isn't downloaded" | Run `ollama pull X`, or fix the spelling of `OLLAMA_MODEL` in `.env` |
| "The local model didn't answer within 180 seconds" | The model is too big for your computer. Pick a smaller one from the table |

Local models are free and private, but even the 7B model finds fewer issues than Gemini.

## Installing cppcheck (for C++ scans)

flawfinder comes with `pip install -r requirements.txt`. cppcheck is a separate program:

```powershell
winget install --id Cppcheck.Cppcheck --exact
```

You can also download the installer from [cppcheck.sourceforge.io](https://cppcheck.sourceforge.io/). The installer puts it in `C:\Program Files\Cppcheck`, and the app looks there automatically, so you don't need to change your PATH. Restart the app afterwards. Without cppcheck, C++ scans still run, and a warning says cppcheck was skipped.

## Check the setup

```powershell
python -c "import config; print(config.load_settings()['provider'])"
```

This prints which AI will be used (`gemini` or `ollama`), or tells you which setting is missing.

## Run the app

```powershell
streamlit run app.py
```

Your browser opens at http://localhost:8501.

- **Paste code** tab: paste a file (for example `samples/vulnerable_login.py`), give it a name ending in `.py` or `.cpp`, and optionally paste a `requirements.txt`.
- **Upload** tab: pick several files, or one `.zip` of a project. To try it, zip the contents of `samples/sample_project/`.

Click **Scan**. The report shows the score and grade, how they were worked out, any warnings, the files scanned, and the findings. pip-audit only checks pinned lines like `requests==2.19.0` and lists any others in a warning.

Then click **Generate test plan** for security test cases, and **Download test file** for `test_security.py`.
- The AI only fills in names, inputs and expected behaviour, which go into a fixed template as plain strings, so it can never add code to the file.
- Each test starts with `pytest.skip(...)` and a TODO. Import your function, call it with `test_input`, assert the safe behaviour, then delete the skip line.

If Gemini is busy (error 503) or you've hit the free-tier limit (error 429), the app retries once, then switches to the local model in `auto` mode, or shows a clear message. The page always says which model answered.

## Run the tests

```powershell
pytest tests
ruff check .
```

The tests use a fake AI client, so they need no key or internet. `ruff` is the linter used by the CI pipeline. Install it with `pip install ruff`.

## CI pipeline (Jenkins)

Every change can be tested automatically, so a later phase can't quietly break an earlier one. You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) running.

1. Start Jenkins (the first run downloads the Jenkins image):

   ```powershell
   docker compose up --build -d
   ```

2. Open http://localhost:60012. For the first-time password, run:

   ```powershell
   docker compose exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
   ```

3. Choose **Install suggested plugins**, and create your admin user.
4. Click **New Item**, then **Pipeline**. Under **Pipeline**, choose **Pipeline script from SCM**, then **Git**. Enter your GitHub repo URL and branch, and set **Script Path** to `Jenkinsfile`.
5. Click **Build Now**. The three stages, **Install dependencies**, **Lint** and **Unit tests**, should all turn green.

To stop Jenkins, run `docker compose down`. Your jobs are kept in the `jenkins_home` volume.
