@echo off
setlocal EnableDelayedExpansion
set PORT=5678
set URL=http://localhost:%PORT%
set APP_DIR=%~dp0stock_screener_web

title Stock Screener - Running

cls
echo.
echo   ================================================
echo     Stock Screener
echo     URL: %URL%
echo     Close this window to stop the server
echo   ================================================
echo.

:: ----- Find Python -----
:: Try each candidate and verify it actually works (not just the MS Store stub)
set PYTHON=

:: List of candidates to try
set "CANDIDATES=python python3"

:: Microsoft Store / LOCALAPPDATA paths
if exist "%LOCALAPPDATA%\Microsoft\WindowsApps\python3.exe" (
    set "CANDIDATES=%CANDIDATES% %LOCALAPPDATA%\Microsoft\WindowsApps\python3.exe"
)
if exist "%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" (
    set "CANDIDATES=%CANDIDATES% %LOCALAPPDATA%\Microsoft\WindowsApps\python.exe"
)

:: Official installer default paths
for %%V in (313 312 311 310 39) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        set "CANDIDATES=!CANDIDATES! %LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
    )
)

:: Anaconda / Miniconda
if exist "%USERPROFILE%\anaconda3\python.exe" (
    set "CANDIDATES=!CANDIDATES! %USERPROFILE%\anaconda3\python.exe"
)
if exist "%USERPROFILE%\miniconda3\python.exe" (
    set "CANDIDATES=!CANDIDATES! %USERPROFILE%\miniconda3\python.exe"
)
if exist "C:\ProgramData\anaconda3\python.exe" (
    set "CANDIDATES=!CANDIDATES! C:\ProgramData\anaconda3\python.exe"
)

:: Common install locations
for %%V in (313 312 311 310 39) do (
    if exist "C:\Python%%V\python.exe" (
        set "CANDIDATES=!CANDIDATES! C:\Python%%V\python.exe"
    )
)

:: Try each candidate - verify it actually runs
for %%P in (%CANDIDATES%) do (
    if not defined PYTHON (
        %%P --version >nul 2>&1
        if !errorlevel! equ 0 (
            set "PYTHON=%%P"
        )
    )
)

if not defined PYTHON (
    echo   [ERROR] Python not found or not working.
    echo.
    echo   Please install Python from:
    echo     https://www.python.org/downloads/
    echo.
    echo   If already installed via Microsoft Store,
    echo   open Settings ^> Apps ^> App execution aliases
    echo   and make sure python.exe is turned ON.
    echo.
    pause
    exit /b 1
)

:: Show which Python we found and its version
for /f "tokens=*" %%V in ('%PYTHON% --version 2^>^&1') do set PYVER=%%V
echo   [OK] %PYVER%
echo        Path: %PYTHON%

:: ----- Check and install dependencies -----
echo   [..] Checking dependencies...
%PYTHON% -c "import pandas, flask, openpyxl, numpy" >nul 2>&1
if %errorlevel% neq 0 (
    echo   [..] Installing missing packages...
    %PYTHON% -m pip install pandas flask openpyxl numpy -q
    if !errorlevel! neq 0 (
        echo   [WARN] pip failed, trying with --user flag...
        %PYTHON% -m pip install pandas flask openpyxl numpy --user -q
    )
    %PYTHON% -c "import pandas, flask, openpyxl, numpy" >nul 2>&1
    if !errorlevel! neq 0 (
        echo   [ERROR] Failed to install dependencies.
        echo   Please run manually:
        echo     %PYTHON% -m pip install pandas flask openpyxl numpy
        echo.
        pause
        exit /b 1
    )
    echo   [OK] Dependencies installed
) else (
    echo   [OK] All dependencies ready
)
echo.

:: ----- Free port if occupied -----
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    echo   [!!] Port %PORT% is occupied, releasing...
    taskkill /PID %%a /F >nul 2>&1
    timeout /t 1 /nobreak >nul
)

:: ----- Start server -----
echo   [..] Starting server...
cd /d "%APP_DIR%"
start /b "" %PYTHON% -c "from app import app; app.run(host='127.0.0.1', port=%PORT%, debug=False, use_reloader=False)"

:: Wait for server to start
echo   [..] Waiting for server...
set READY=0
for /L %%i in (1,1,10) do (
    if !READY! equ 0 (
        timeout /t 1 /nobreak >nul
        %PYTHON% -c "import urllib.request; urllib.request.urlopen('http://localhost:%PORT%/')" >nul 2>&1
        if !errorlevel! equ 0 set READY=1
    )
)

:: ----- Open browser -----
echo   [..] Opening browser...
start "" %URL%

echo   [OK] Server is running!
echo.
echo   ------------------------------------------------
echo   Press any key to stop the server and exit.
echo   Or just close this window.
echo   ------------------------------------------------
echo.
pause >nul

:: ----- Cleanup on exit -----
echo.
echo   [..] Stopping server...
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    taskkill /PID %%a /F >nul 2>&1
)
echo   [OK] Server stopped. Goodbye!
timeout /t 2 /nobreak >nul
