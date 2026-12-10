@echo off
setlocal
powershell -NoLogo -ExecutionPolicy Bypass -File "%~dp0run.ps1" -OpenBrowser %*
