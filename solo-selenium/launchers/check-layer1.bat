@echo off
rem check-layer1.bat -- recompute the three layer 1 stages and compare content hashes with the run records and with disk.
rem Writes no table. The read stage is recomputed in full, so this takes as long as launchers\run-layer1.bat.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run layer1-read --check
if errorlevel 1 goto :done
uv run --locked python -m solo_selenium run layer1-derive --check
if errorlevel 1 goto :done
uv run --locked python -m solo_selenium run protected-pages --check
:done
set RESULT=%errorlevel%
echo.
echo Each stage prints CHECK PASSED or CHECK FAILED above. Check records are in data\runs\ and provenance\runs\.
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
