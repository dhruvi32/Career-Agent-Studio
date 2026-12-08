@echo off
title Career Agent Studio Launcher
cd /d "%~dp0"

echo ===========================================================
echo   Career Agent Studio - Windows Local App Launcher
echo ===========================================================

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 launch_app.py open
    goto :done
)

where python3 >nul 2>&1
if %errorlevel%==0 (
    python3 launch_app.py open
    goto :done
)

where python >nul 2>&1
if %errorlevel%==0 (
    python launch_app.py open
    goto :done
)

echo [ERROR] Python 3 was not found in PATH.
echo Please install Python 3 from https://www.python.org/downloads/ (check "Add Python to PATH").
pause
exit /b 1

:done
timeout /t 2 >nul
exit /b 0
