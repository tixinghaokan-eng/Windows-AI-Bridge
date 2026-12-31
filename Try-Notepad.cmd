@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3 -X utf8 bridge.py example.json --run
goto done
:fallback
python -X utf8 bridge.py example.json --run
:done
if errorlevel 1 (
  echo Check the message above. Use Python 3.12+ with Tcl/Tk from python.org.
  pause
  exit /b 1
)
pause
