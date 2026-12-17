@echo off
rem run-protected-pages.bat -- the protected-page list, then the layer 1 summary report.
rem Opens no PDF. Needs launchers\run-layer1-derive.bat to have finished, and committed code. Minutes.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
if not exist "config.local.yaml" goto :nocfg
uv run --locked python -m solo_selenium run protected-pages
if errorlevel 1 goto :done
uv run --locked python -m solo_selenium layer1-summary
:done
set RESULT=%errorlevel%
echo.
echo List: data\layer1\protectedPages (working tier only; never committed)
echo Report: reports\layer1-summary.md (counts only)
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
