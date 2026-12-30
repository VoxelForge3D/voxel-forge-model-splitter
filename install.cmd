@echo off
setlocal
if /i "%~1"=="codex" goto :ready
if /i "%~1"=="antigravity" goto :ready
if /i "%~1"=="both" goto :ready
echo Usage: install.cmd codex ^| antigravity ^| both
exit /b 2
:ready
where uv.exe >nul 2>&1
if not errorlevel 1 (
  uv run --no-project --python 3.13 python -B "%~dp0install.py" --target "%~1"
  exit /b
)
where py.exe >nul 2>&1
if not errorlevel 1 (
  py -3 -B "%~dp0install.py" --target "%~1"
  exit /b
)
python -B "%~dp0install.py" --target "%~1"
exit /b %errorlevel%
