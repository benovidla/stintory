@echo off
setlocal
set "DATA=%APPDATA%\ResolveEditTracker"
if defined RET_DATA_DIR set "DATA=%RET_DATA_DIR%"
if exist "%DATA%\tracking-only.flag" del "%DATA%\tracking-only.flag"
if exist "%DATA%\tracking-only.flag" goto fail
echo Render monitoring enabled for the NEXT launch.
echo Quit Stintory completely (including tray), then restart it.
pause
exit /b 0
:fail
echo Could not remove diagnostic flag.
pause
exit /b 1
