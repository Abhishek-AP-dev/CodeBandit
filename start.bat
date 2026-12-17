@echo off
REM Code Bandit AI: set everything up (first time) and start the app, in one go.
REM Double-click this file, or run "start.bat" in a terminal. Safe to run again: it skips what's done.
REM "start.bat --no-run" does the setup and checks without starting the app.
setlocal
cd /d "%~dp0"

echo.
echo === Code Bandit AI ===
echo.

REM 1. Python 3.11 is needed (the py launcher comes with the python.org installer).
py -3.11 --version >nul 2>&1
if errorlevel 1 (
    echo [X] Python 3.11 wasn't found. Install it from https://www.python.org/downloads/
    echo     and tick "Add python.exe to PATH". Then run this file again.
    goto :fail
)
echo [OK] Python 3.11 found.

REM 2. The virtual environment, made once.
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating the virtual environment in .venv ...
    py -3.11 -m venv .venv
    if errorlevel 1 goto :fail
)
echo [OK] Virtual environment ready.

REM 3. Packages. pip skips anything already installed, so this is quick after the first time.
echo [..] Installing packages (the first time takes a few minutes) ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo [X] Installing packages failed. Check your internet connection and run this file again.
    goto :fail
)
echo [OK] Packages installed.

REM 4. Settings. .env is made from .env.example once; your key is never overwritten.
if not exist ".env" (
    copy /y ".env.example" ".env" >nul
    echo [!!] Created .env. Notepad will open it now: replace your-key-here with your
    echo      Gemini key from https://aistudio.google.com/apikey , save, and close Notepad.
    start /wait notepad ".env"
)
findstr /c:"your-key-here" ".env" >nul 2>&1
if not errorlevel 1 (
    echo [!!] No Gemini key in .env yet, so only the local Ollama model will be used.
) else (
    echo [OK] Settings found in .env.
)

REM 5. Optional extras: these only give hints, they never stop the app.
where ollama >nul 2>&1
if errorlevel 1 (
    echo [--] Ollama not found: no local backup model. See docs\OLLAMA.md if you want one.
) else (
    echo [OK] Ollama found.
)
where cppcheck >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\Cppcheck\cppcheck.exe" (
        echo [OK] cppcheck found.
    ) else (
        echo [--] cppcheck not found: C++ scans skip it. Install: winget install --id Cppcheck.Cppcheck --exact
    )
) else (
    echo [OK] cppcheck found.
)
docker info >nul 2>&1
if errorlevel 1 (
    echo [--] Docker isn't running: "Run dynamic tests" will be skipped. Start Docker Desktop to use it.
) else (
    docker image inspect codebandit-sandbox >nul 2>&1
    if errorlevel 1 (
        echo [--] Docker is running, but the sandbox image isn't built. Run once:
        echo      docker build -t codebandit-sandbox sandbox
    ) else (
        echo [OK] Docker and the sandbox image are ready.
    )
)

REM 6. Which AI will answer (or what setting is missing).
".venv\Scripts\python.exe" -c "import config; print('[OK] AI provider: ' + config.load_settings()['provider'])"
if errorlevel 1 goto :fail

if /i "%~1"=="--no-run" (
    echo.
    echo Setup is complete. Run start.bat without --no-run to open the app.
    goto :end
)

REM 7. Start the app. The browser opens at http://localhost:8501. Close this window to stop it.
echo.
echo Starting the app at http://localhost:8501 ... (close this window or press Ctrl+C to stop)
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
goto :end

:fail
echo.
echo Setup stopped. Fix the problem above, then run start.bat again.
pause
endlocal
exit /b 1

:end
endlocal
