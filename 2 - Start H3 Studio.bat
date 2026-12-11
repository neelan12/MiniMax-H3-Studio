@echo off
title MiniMax H3 Studio
cd /d "%~dp0app"
set "PY=%H3_COMFY_DIR%\python_embeded\python.exe"
if not exist "%PY%" set "PY=%~dp0..\ComfyUI_windows_portable\python_embeded\python.exe"
if not exist "%PY%" set "PY=C:\AI\ComfyUI_windows_portable\python_embeded\python.exe"
if not exist "%PY%" set "PY=%USERPROFILE%\AI\ComfyUI_windows_portable\python_embeded\python.exe"
if not exist "%PY%" set "PY=%~dp0..\H3_python\python.exe"
if exist "%PY%" goto run
echo H3 Studio is not installed yet. Run "1 - Setup (first time only).bat" first.
pause
exit /b
:run
"%PY%" -s server.py
pause
