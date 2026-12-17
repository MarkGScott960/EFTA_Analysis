@echo off
rem run-listing-probe.bat -- ask the live DOJ site for 2 listing pages of data set 12. Mark runs this, nobody else.
rem Reads robots.txt first. No cookie is sent and no PDF is requested. About one minute.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
echo This contacts www.justice.gov: 1 request for robots.txt, then 2 listing pages of data set 12,
echo at least 15 seconds apart. The two pages are downloaded as HTML; no PDF is requested.
echo.
set "ANSWER="
set /p ANSWER=Type YES to continue: 
if /i not "%ANSWER%"=="YES" goto :cancelled
uv run --locked python -m solo_selenium listing-probe
set RESULT=%errorlevel%
echo.
echo Pages: data\scoping\listing-probe\   Report: reports\listing-probe.md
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
