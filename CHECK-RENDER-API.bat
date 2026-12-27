@echo off
cd /d "%~dp0"
set PYTHONHOME=
set PYTHONPATH=
python scripts\check_render_api.py
pause
