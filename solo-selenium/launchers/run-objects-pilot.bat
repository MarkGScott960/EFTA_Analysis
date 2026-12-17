@echo off
rem run-objects-pilot.bat -- phase 1 scoping: count and time images, drawings, annotations, the text layer,
rem and in-memory rendering on the S-1 sample (17,844 files). Reads the raw release read-only.
rem Writes no table; only counts and times. Safe to stop and re-run.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run objects-pilot
if errorlevel 1 goto :finish
uv run --locked python -m solo_selenium objects-pilot-report
:finish
set RESULT=%errorlevel%
echo.
echo Report: reports\objects-pilot.md (counts and times only)   Run record: data\runs\
pause
exit /b %RESULT%

:nocfg
echo config.local.yaml is missing. Run launchers\setup-python.bat first.
pause
exit /b 1

:nouv
echo uv was not found on PATH. Install it once, then run this again:
echo     winget install --id=astral-sh.uv -e
pause
exit /b 1
