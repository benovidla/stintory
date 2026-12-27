@echo off
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
python "%~dp0scripts\preserve_user_data.py" --platform windows
if errorlevel 1 (
  echo Setup cancelled to protect your history.
  pause
  exit /b 1
)
python "%~dp0setup_linked.py"
set "RESULT=%ERRORLEVEL%"
echo.
pause
exit /b %RESULT%
