@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_CMD="
where python >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_CMD=python"
) else (
    where py >nul 2>nul
    if not errorlevel 1 (
        set "PYTHON_CMD=py"
    )
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] Python is not installed or not in PATH.
    echo Install Python 3.10+ from https://www.python.org/downloads/ and try again.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] First-time setup: creating virtual environment...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

if not exist ".venv\.setup_done" (
    echo [2/3] Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies. Check your internet connection and try again.
        pause
        exit /b 1
    )

    echo [3/3] Applying database migrations...
    ".venv\Scripts\python.exe" manage.py migrate
    if errorlevel 1 (
        echo [ERROR] Failed to apply database migrations.
        pause
        exit /b 1
    )

    echo done > ".venv\.setup_done"
    echo Setup complete!
    echo.
)

echo ==================================================
echo  MediCare HMS is starting...
echo  Login:    http://127.0.0.1:8000/login/
echo  Register: http://127.0.0.1:8000/register/
echo  Admin:    http://127.0.0.1:8000/admin/
echo  Press Ctrl+C to stop the server.
echo ==================================================
start "" http://127.0.0.1:8000/login/
".venv\Scripts\python.exe" manage.py runserver
pause
