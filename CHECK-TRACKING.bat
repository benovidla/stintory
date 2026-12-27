@echo off
cd /d "%~dp0"
set PYTHONHOME=
set PYTHONPATH=
echo === Stintory LOCAL tracking consistency check (read only) ===
python scripts\audit_tracking.py
echo.
echo No history or settings files were modified.
pause
