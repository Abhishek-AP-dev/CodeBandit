# Code Bandit AI

A Streamlit app that will use the Gemini API (through the `google-genai` SDK) to work with code.

**Status: Phase 0 done (environment setup only).** There is no app to run yet.

## What's here so far

| File / folder | Purpose |
|---|---|
| `requirements.txt` | Python packages: streamlit, google-genai, python-dotenv, pytest |
| `.env.example` | Template for your settings: `GEMINI_API_KEY` and `GEMINI_MODEL` |
| `config.py` | Loads `.env` and stops with a clear message if `GEMINI_API_KEY` is missing |
| `.gitignore` | Keeps `.env`, `.venv/`, `__pycache__/` and `sandbox_runs/` out of git |
| `samples/` | Empty for now (will hold sample code files) |
| `tests/` | Empty for now (will hold pytest tests) |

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

## Check the setup

```powershell
python -c "import config; print(config.load_settings()['model'])"
```

This prints the model name if your key is set, or tells you the key is missing.
