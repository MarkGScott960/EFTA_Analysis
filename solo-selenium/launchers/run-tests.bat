@echo off
rem run-tests.bat -- run the test suite on synthetic PDFs. Takes a few minutes. Touches no real data.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked pytest
set RESULT=%errorlevel%
echo.
echo Tests write only to a temporary folder.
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
