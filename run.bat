@echo off
setlocal
cd /d "%~dp0"

where.exe pythonw >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    start "" pythonw -m src.app %*
    exit /b 0
) else (
    python -m src.app %*
)
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Application failed with code %ERRORLEVEL%.
    pause
)
