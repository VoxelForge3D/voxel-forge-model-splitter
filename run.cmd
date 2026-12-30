@echo off
setlocal
where uv.exe >nul 2>&1
if not errorlevel 1 (
  uv run --no-project --python 3.13 python -B "%~dp0run.py" %*
  exit /b
)
where py.exe >nul 2>&1
if not errorlevel 1 (
  py -3 -B "%~dp0run.py" %*
  exit /b
)
python -B "%~dp0run.py" %*
exit /b %errorlevel%
