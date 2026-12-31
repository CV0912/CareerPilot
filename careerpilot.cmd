@echo off
setlocal
cd /d "%~dp0"
rem Prefer the bundled Node runtime without changing the user's global PATH.
if exist ".tools\node-v22.16.0-win-x64\npm.cmd" set "PATH=%CD%\.tools\node-v22.16.0-win-x64;%PATH%"
if /i "%~1"=="build" goto build
if not exist "dist\index.html" goto build
goto serve

:build
if not exist "node_modules\.bin\vite.cmd" (
    call npm.cmd ci
    if errorlevel 1 exit /b 1
)
call npm.cmd run build
if errorlevel 1 exit /b 1

:serve
echo CareerPilot: http://127.0.0.1:8001
curl.exe -fsS --max-time 4 http://127.0.0.1:8001/api/history >nul 2>nul
if not errorlevel 1 (
    echo Server already running. Refresh the browser to see frontend changes.
    exit /b 0
)
".venv\Scripts\python.exe" -m uvicorn server:app --port 8001
