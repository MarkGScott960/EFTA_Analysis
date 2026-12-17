@echo off
rem setup-python.bat -- build the pinned Python environment in .venv from uv.lock.
rem Safe to re-run. Deleting .venv and running this again rebuilds the same environment.
rem Downloads Python 3.15 and the locked packages from the internet the first time.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
uv sync --locked
if errorlevel 1 goto :failed
if exist "config.local.yaml" goto :done
copy "config.local.example.yaml" "config.local.yaml" >nul
echo.
echo Created config.local.yaml from the example. Open it and check dataRoot and workers.
:done
echo.
echo Python environment ready in .venv. Next: launchers\run-tests.bat
pause
exit /b 0

:failed
echo.
echo uv sync failed. Nothing else was changed.
pause
exit /b 1

:nouv
echo uv was not found on PATH. Install it once, then run this again:
echo     winget install --id=astral-sh.uv -e
echo See README.md, section Setup.
pause
exit /b 1
