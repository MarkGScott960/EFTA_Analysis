@echo off
rem check-r-layer0.bat -- prove R reads what Python wrote: same row count and same sum of pageCount.
rem Needs launchers\run-layer0.bat and launchers\setup-r.bat to have run. Takes a few seconds.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
set "RSCRIPT="
for /f "delims=" %%p in ('where Rscript 2^>nul') do if not defined RSCRIPT set "RSCRIPT=%%p"
if not defined RSCRIPT for /f "delims=" %%d in ('dir /b /ad /o-n "%ProgramFiles%\R\R-*" 2^>nul') do if not defined RSCRIPT if exist "%ProgramFiles%\R\%%d\bin\Rscript.exe" set "RSCRIPT=%ProgramFiles%\R\%%d\bin\Rscript.exe"
if not defined RSCRIPT goto :nor
echo Using R at: %RSCRIPT%
set ROWS=
set PAGES=
for /f "tokens=1,2" %%a in ('uv run --locked python -m solo_selenium layer0-counts') do (
  set ROWS=%%a
  set PAGES=%%b
)
"%RSCRIPT%" tests\r\check-layer0.R %ROWS% %PAGES%
set RESULT=%errorlevel%
echo.
pause
exit /b %RESULT%

:nor
echo R was not found on PATH or under %ProgramFiles%\R.
echo Install R from https://cran.r-project.org/bin/windows/base/ and run this again.
pause
exit /b 1

:nouv
echo uv was not found on PATH. Install it once, then run this again:
echo     winget install --id=astral-sh.uv -e
pause
exit /b 1
