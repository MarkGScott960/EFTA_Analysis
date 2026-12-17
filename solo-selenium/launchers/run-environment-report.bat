@echo off
rem run-environment-report.bat -- write docs\environment-report.md for this machine. Takes a few seconds.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium environment-report
set RESULT=%errorlevel%
echo.
echo Output: docs\environment-report.md
pause
exit /b %RESULT%

:nocfg
echo config.local.yaml is missing. Run launchers\setup-python.bat first.
pause
exit /b 1

:nouv
echo uv was not found on PATH. Install it once, then run this again:
echo     winget install --id=astral-sh.uv -e
echo See README.md, section Setup.
pause
exit /b 1
