@echo off
rem run-word-pilot.bat -- P0-10: extract word positions for the S-1 sample (17,844 files) and write the report. Reads the raw release read-only. A few minutes. Safe to stop and re-run.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run word-pilot
if errorlevel 1 goto :pilotfailed
uv run --locked python -m solo_selenium word-pilot-report
:pilotfailed
set RESULT=%errorlevel%
echo.
echo Pilot tables: data\scoping\word-pilot\ (git-ignored; delete when the decision is recorded)
echo Report: reports\word-pilot.md (aggregate figures only)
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
