@echo off
rem review.bat -- open the review tool on a sample. This machine only; pages are rendered in memory and never stored.
rem It opens a private browser window with a throwaway profile. Labels go to data\labels\ (never committed).
rem Press Ctrl+C in this window to stop. Safe to stop and start again: it continues at the first unlabeled item.
rem Usage: launchers\review.bat wb-001
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
set "SAMPLEID=%~1"
if not defined SAMPLEID set /p SAMPLEID=Sample ID (lower-case letters, digits, hyphens; for example wb-001): 
uv run --locked python -m solo_selenium review %SAMPLEID%
set RESULT=%errorlevel%
echo.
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
