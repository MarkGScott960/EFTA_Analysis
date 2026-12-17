@echo off
rem check-layer0.bat -- recompute layer 0 and compare content hashes with the run record and with disk. Writes no table.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run layer0 --check
set RESULT=%errorlevel%
echo.
echo The result is the CHECK PASSED or CHECK FAILED line above. A check record is in data\runs\.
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
