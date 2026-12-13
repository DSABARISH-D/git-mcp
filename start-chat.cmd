@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Creating a Python environment in this folder...
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto failed
)
if not exist ".venv\Scripts\git-mcp-chat.exe" (
    echo Installing Git MCP and its dependencies...
    ".venv\Scripts\python.exe" -m pip install .
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m git_mcp.chat %*
if errorlevel 1 goto failed
exit /b 0

:failed
echo The chat could not start. Check the message above and use Python 3.11 or newer.
pause
exit /b 1
