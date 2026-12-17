# Setting up Code Bandit AI

## Quick start: one click

You need Windows, [Python 3.11](https://www.python.org/downloads/) (tick "Add python.exe to PATH" when installing) and the project folder (`git clone https://github.com/Abhishek-AP-dev/CodeBandit.git`).

Double-click **`start.bat`** in the project folder, or run it in a terminal:

```powershell
.\start.bat
```

It sets everything up the first time and starts the app at http://localhost:8501. Run it again any time to start the app: steps that are already done are skipped, so it starts in a few seconds. Close the window, or press Ctrl+C, to stop the app.

To only set up and check, without starting the app:

```powershell
.\start.bat --no-run
```

## What `start.bat` does

| Step | What happens | If it fails |
|---|---|---|
| 1. Python | Checks Python 3.11 is installed | Stops and says where to get it |
| 2. Virtual environment | Creates `.venv` the first time | Stops |
| 3. Packages | `python -m pip install -r requirements.txt`. A few minutes the first time, seconds after that | Stops: check your internet |
| 4. Settings | Creates `.env` from `.env.example` the first time and opens it in Notepad. Replace `your-key-here` with your key from [Google AI Studio](https://aistudio.google.com/apikey), save, and close Notepad. An existing `.env` is never changed | Without a key, only the local model is used |
| 5. Extras | Checks for Ollama, cppcheck, Docker and the sandbox image | Only a hint: the app still starts |
| 6. AI check | Prints which AI will answer: `auto`, `gemini` or `ollama` | Stops with the setting that's wrong |
| 7. Start | `python -m streamlit run app.py` | |

The lines it prints start with `[OK]` (done), `[!!]` (do something), `[--]` (optional and missing) or `[X]` (stopped).

## Optional extras

These make the app more complete. `start.bat` tells you which ones are missing.

| Extra | What it adds | How to get it |
|---|---|---|
| Ollama and `qwen2.5-coder:7b` | A local AI for when Gemini is busy, or with no key or internet | Install from [ollama.com/download](https://ollama.com/download), then `ollama pull qwen2.5-coder:7b`. Details: [docs/OLLAMA.md](docs/OLLAMA.md) |
| cppcheck | Finds more C++ bugs, such as use-after-free | `winget install --id Cppcheck.Cppcheck --exact` |
| Docker Desktop and the sandbox image | **Run dynamic tests**: ASan, UBSan and pytest in a locked-down container | Install [Docker Desktop](https://www.docker.com/products/docker-desktop/), start it, then once: `docker build -t codebandit-sandbox sandbox`. Details: [docs/SANDBOX.md](docs/SANDBOX.md) |

## Other ways to run it

- **By hand**, without `start.bat`: the numbered steps in the README's Setup Instructions do the same thing.
- **In Docker:** `docker compose up --build -d app`, then open http://localhost:60011 (no sandbox tests in this mode).
- **The tests and CI pipeline:** `.\.venv\Scripts\python.exe -m pytest tests`, and Jenkins as in [docs/CI.md](docs/CI.md).

## If something goes wrong

| Problem | Fix |
|---|---|
| "Python 3.11 wasn't found" | Install Python 3.11 from python.org. Other versions can be installed alongside it |
| Windows says "Windows protected your PC" | Click **More info**, then **Run anyway**. It appears for files downloaded from the internet |
| "Installing packages failed" | Check your internet connection and run `start.bat` again |
| "Port 8501 is already in use" | The app is already running in another window. Use that one, or close it first |
| The page says Gemini is busy | Set `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env` and run `start.bat` again, or install Ollama as the backup |
| "Dynamic tests skipped: Docker isn't available." | Start Docker Desktop and wait until it says "Engine running" |
| You want a fresh start | Delete the `.venv` folder and run `start.bat` again. Your `.env` is kept |
