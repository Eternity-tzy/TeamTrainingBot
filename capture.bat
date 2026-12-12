@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -X utf8 capture.py
) else (
    python -X utf8 capture.py
)
set "result=%errorlevel%"
pause
exit /b %result%
