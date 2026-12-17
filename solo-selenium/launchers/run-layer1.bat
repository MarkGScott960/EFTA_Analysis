@echo off
rem run-layer1.bat -- layer 1, read stage: one pass over every readable PDF (about 1.38 million files).
rem Needs layer 0 and committed code (commit first; the stage refuses otherwise). Reads the raw release read-only.
rem Expect one to two hours on 15 workers and roughly 10 GB under data\layer1\. Safe to stop and re-run:
rem it continues from the parts already complete.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run layer1-read
:done
set RESULT=%errorlevel%
echo.
echo Tables: data\layer1\ (git-ignored; working tier)   Run record: data\runs\ and provenance\runs\
echo Next: launchers\run-layer1-derive.bat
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
