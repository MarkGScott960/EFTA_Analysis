@echo off
rem review-sample.bat -- draw and freeze a review sample (50 pages per data set by default). Opens no PDF.
rem Needs the three layer 1 stages to have finished. Writes data\labels\samples\<ID>.json (never committed).
rem Usage: launchers\review-sample.bat wb-001
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
set "SAMPLEID=%~1"
if not defined SAMPLEID set /p SAMPLEID=Sample ID (lower-case letters, digits, hyphens; for example wb-001): 
uv run --locked python -m solo_selenium review-sample %SAMPLEID%
set RESULT=%errorlevel%
echo.
echo Next: launchers\review.bat %SAMPLEID%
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
