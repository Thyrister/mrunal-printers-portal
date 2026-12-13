@echo off
REM Double-click to set up (first time) and start Mrunal Printers Portal.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-windows.ps1" %*
if errorlevel 1 pause
