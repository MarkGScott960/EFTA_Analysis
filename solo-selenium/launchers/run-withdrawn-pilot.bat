@echo off
rem run-withdrawn-pilot.bat -- P0-11 pilot: status requests to the live DOJ site. Mark runs this, nobody else.
rem Reads robots.txt, then asks for up to 100 files one at a time with a pause. No file is downloaded.
rem Safe to stop and re-run: finished requests are kept and not repeated.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
echo This contacts www.justice.gov: 1 request for robots.txt, then up to 100 status requests,
echo one at a time, at least 15 seconds apart. About 25 minutes. No file is downloaded.
echo Your userAgent line in config.local.yaml identifies you to the site.
echo.
set "ANSWER="
set /p ANSWER=Type YES to continue: 
if /i not "%ANSWER%"=="YES" goto :cancelled
uv run --locked python -m solo_selenium run withdrawn-pilot
set RESULT=%errorlevel%
echo.
uv run --locked python -m solo_selenium withdrawn-pilot-report
echo.
echo Responses: data\scoping\withdrawn-pilot\   Report: reports\withdrawn-pilot.md
pause
exit /b %RESULT%

:cancelled
echo Cancelled. Nothing was sent.
pause
exit /b 0

:nocfg
echo config.local.yaml is missing. Run launchers\setup-python.bat first.
pause
exit /b 1

:nouv
echo uv was not found on PATH. Install it once, then run this again:
echo     winget install --id=astral-sh.uv -e
pause
exit /b 1
