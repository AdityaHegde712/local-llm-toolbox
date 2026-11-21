@echo off
setlocal
cd /d "%~dp0"

where.exe pythonw >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    pythonw src/app.py %*
) else (
    python src/app.py %*
)
