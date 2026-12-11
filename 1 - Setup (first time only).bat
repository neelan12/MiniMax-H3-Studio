@echo off
title MiniMax H3 Studio - one-click setup
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "installer\install.ps1"
if errorlevel 1 goto failed
echo.
call "%~dp02 - Start H3 Studio.bat"
exit /b
:failed
echo.
echo Setup stopped. Fix the problem shown above and run this file again - it continues where it stopped.
pause
