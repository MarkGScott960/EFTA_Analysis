@echo off
rem run-layer0.bat -- build layer 0 (files and gaps) from the manifest. Takes under a minute. Safe to stop and re-run.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
if not exist "..\audit-log\outputs\manifest.csv" echo Note: the manifest was not found at ..\audit-log\outputs\manifest.csv
uv run --locked python -m solo_selenium run layer0
set RESULT=%errorlevel%
echo.
echo Tables: data\layer0\   Summary: reports\layer0-summary.md   Run record: data\runs\
echo If this was the first run, paste the manifestSha256 line above into config.yaml and run again.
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
