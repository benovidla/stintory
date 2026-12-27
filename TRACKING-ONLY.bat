@echo off
setlocal
set "DATA=%APPDATA%\ResolveEditTracker"
if defined RET_DATA_DIR set "DATA=%RET_DATA_DIR%"
if not exist "%DATA%" mkdir "%DATA%"
if not exist "%DATA%" goto fail
> "%DATA%\tracking-only.flag" echo diagnostic
if errorlevel 1 goto fail
echo Tracking-only diagnostic mode enabled for the NEXT launch.
echo Quit Stintory completely (including tray), then restart it.
echo Existing history and render records are unchanged.
pause
exit /b 0
:fail
echo Could not enable diagnostic mode.
pause
exit /b 1
