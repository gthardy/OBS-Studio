@echo off
rem One-command OBS studio setup for Windows. Double-click this file, or run "setup" in this folder.
rem Windows blocks .ps1 scripts by default, so this runs setup_studio.ps1 with that check turned off for this one run.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_studio.ps1" %*
set SETUP_EXIT=%ERRORLEVEL%
rem Keep the window open when started by double-click, so the result can be read.
echo %cmdcmdline% | find /i "/c" >nul && pause
exit /b %SETUP_EXIT%
