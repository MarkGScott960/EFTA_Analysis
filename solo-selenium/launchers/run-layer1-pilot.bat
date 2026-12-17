@echo off
rem run-layer1-pilot.bat -- rehearsal: the real layer 1 stages on the S-1 sample (17,844 files), then the report.
rem Needs layer 0 (launchers\run-layer0.bat). Reads the raw release read-only. Several minutes. Safe to stop and re-run.
rem Pilot tables are throwaway and are never layer tables, so this does not need committed code.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run layer1-read-pilot
if errorlevel 1 goto :done
uv run --locked python -m solo_selenium run layer1-derive-pilot
if errorlevel 1 goto :done
uv run --locked python -m solo_selenium run protected-pages-pilot
if errorlevel 1 goto :done
uv run --locked python -m solo_selenium layer1-summary --pilot
:done
set RESULT=%errorlevel%
echo.
echo Pilot tables: data\scoping\layer1-pilot\ (git-ignored; working tier; delete after the full run)
echo Report: reports\layer1-pilot.md (counts only). The result is the last line printed above.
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
