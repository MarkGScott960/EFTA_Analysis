@echo off
rem run-layer1-derive.bat -- layer 1, derive stage: stamps and page measures from the tables of the read stage.
rem Opens no PDF. Needs launchers\run-layer1.bat to have finished, and committed code. Minutes. Safe to stop and re-run.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run layer1-derive
:done
set RESULT=%errorlevel%
echo.
echo Tables: data\layer1\stamps, pageTextMeasures, pageObjectMeasures
echo Next: launchers\run-protected-pages.bat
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
