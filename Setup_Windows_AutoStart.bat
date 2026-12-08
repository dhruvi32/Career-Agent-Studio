@echo off
title Career Agent Studio - Windows Auto-Start Manager
cd /d "%~dp0"

echo ===========================================================
echo   Career Agent Studio - Windows Background Service
echo ===========================================================
echo.
echo [1] Install Auto-Start on Windows Login
echo [2] Check Status
echo [3] Stop Server
echo [4] Uninstall Auto-Start
echo.
set /p choice="Choose option (1-4) [Default: 1]: "
if "%choice%"=="" set choice=1

set PY_CMD=
where py >nul 2>&1 && set PY_CMD=py -3
if "%PY_CMD%"=="" (where python3 >nul 2>&1 && set PY_CMD=python3)
if "%PY_CMD%"=="" (where python >nul 2>&1 && set PY_CMD=python)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3 not found. Please install Python 3 first.
    pause
    exit /b 1
)

if "%choice%"=="1" %PY_CMD% launch_app.py install
if "%choice%"=="2" %PY_CMD% launch_app.py status
if "%choice%"=="3" %PY_CMD% launch_app.py stop
if "%choice%"=="4" %PY_CMD% launch_app.py uninstall

echo.
pause
