# Code Bandit AI

A Streamlit app that uses the Gemini API (through the `google-genai` SDK), or a local model through Ollama, to find security problems in code you own.

**Status: Phase 3 done.** Paste Python code (and optionally a `requirements.txt`), click **Scan**, and get one table of findings sorted by severity. Each finding says which check found it:

| Check | What it looks for | Uses AI? |
|---|---|---|
| Pre-scan (`prescan.py`) | `eval`/`exec`, `shell=True`, `os.system`/`os.popen`, `pickle.load(s)`, unsafe `yaml.load`, `app.run(debug=True)`, MD5/SHA-1 on passwords, and hard-coded secrets | No |
| [Bandit](https://bandit.readthedocs.io) | Known Python security problems, such as SQL built from strings | No |
| [pip-audit](https://pypi.org/project/pip-audit/) | Packages in `requirements.txt` with known vulnerabilities (needs internet) | No |
| AI review | Anything else in the catalog that the scanners missed | Yes |

Duplicate findings, validating the AI's answers and the security score come in Phase 4.

## What's here so far

| File / folder | Purpose |
|---|---|
| `app.py` | The Streamlit page: file name, code box, optional requirements box, Scan button, and a findings table with a "Found by" column. If the AI step fails, the scanner results still show |
| `scan.py` | Runs the secret rules, the pre-scan, Bandit and pip-audit on the pasted code and collects their findings and warnings |
| `prescan.py` | Fast checks without AI: `ast` rules for risky Python calls, and regex rules for hard-coded secrets in any language |
| `scanners.py` | `run_bandit(folder)` and `run_pip_audit(requirements_path)`: run each tool safely, read its JSON, and convert results to catalog findings |
| `analyzer.py` | Numbers each code line, tells the AI what the scanners already found, asks for JSON, parses it, and adds severity from the catalog |
| `catalog.py` | The 14 issue types the AI may report (ID, name, CWE, severity, description) |
| `prompts.py` | `ANALYSIS_SYSTEM_PROMPT`, written in the ICCO format (Instruction, Context, Constraints, Output) |
| `ai_client.py` | `call_model(system_prompt, user_text, temperature, json_mode)`, the only file that talks to an AI. It calls Gemini with a 60-second timeout and one retry with backoff, falls back to the local Ollama model when Gemini is busy, and turns every failure into a friendly `AIError` message |
| `requirements.txt` | Python packages: streamlit, google-genai, python-dotenv, pytest, requests, bandit, pip-audit |
| `.env.example` | Template for your settings: `AI_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `OLLAMA_MODEL`, `OLLAMA_URL` |
| `config.py` | Loads `.env`, picks the AI provider, and stops with a clear message if a needed setting is missing |
| `.gitignore` | Keeps `.env`, `.venv/`, `__pycache__/` and `sandbox_runs/` out of git |
| `samples/vulnerable_login.py` | A deliberately insecure demo file to scan |
| `tests/test_analyzer.py` | Unit tests for line numbering, JSON parsing and severity sorting (no API calls) |
| `tests/test_ai_client.py` | Unit tests for the retry, error messages and local fallback, using fake AI clients (no API calls) |
| `tests/test_config.py` | Unit tests for choosing the AI provider |
| `tests/test_prescan.py` | Unit tests for every pre-scan rule, including safe code that must not be reported |
| `tests/test_scanners.py` | Runs Bandit for real (offline), and fakes pip-audit and missing tools |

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

## Check the setup

```powershell
python -c "import config; print(config.load_settings()['provider'])"
```

This prints which AI will be used (`gemini` or `ollama`), or tells you which setting is missing.

## Run the app

```powershell
streamlit run app.py
```

Your browser opens at http://localhost:8501. Paste some code (for example `samples/vulnerable_login.py`) and click **Scan**. To check packages too, paste a requirements file into the optional box. pip-audit only checks pinned lines like `requests==2.19.0` and lists any others in a warning. A reply usually takes a few seconds. If Gemini is busy (error 503) or you've hit the free-tier limit (error 429), the app retries once, then switches to the local model in `auto` mode, or shows a clear message instead of crashing. The page always says which model answered.

## Run the tests

```powershell
pytest tests
```

These tests don't call Gemini, so they need no key or internet.
