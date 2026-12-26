@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if %errorlevel%==0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>&1
    if %errorlevel%==0 (
        set "PY_CMD=py -3"
    ) else (
        echo Error: Python 3 not found on PATH. Install Python 3.10+ and try again.
        pause
        exit /b 1
    )
)

echo Starting Guideline RAG Web UI...
%PY_CMD% ui.py %*
if not %errorlevel%==0 (
    echo.
    echo Guideline RAG UI exited with error code %errorlevel%.
    pause
    exit /b %errorlevel%
)
