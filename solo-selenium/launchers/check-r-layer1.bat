@echo off
rem check-r-layer1.bat -- prove R reads what Python wrote for layer 1: pages and words, by row count and a column sum.
rem Needs launchers\run-layer1.bat and launchers\setup-r.bat to have run. Reading words takes a few minutes.
setlocal
cd /d "%~dp0.."
where uv >nul 2>nul
if errorlevel 1 goto :nouv
set "RSCRIPT="
for /f "delims=" %%p in ('where Rscript 2^>nul') do if not defined RSCRIPT set "RSCRIPT=%%p"
if not defined RSCRIPT for /f "delims=" %%d in ('dir /b /ad /o-n "%ProgramFiles%\R\R-*" 2^>nul') do if not defined RSCRIPT if exist "%ProgramFiles%\R\%%d\bin\Rscript.exe" set "RSCRIPT=%ProgramFiles%\R\%%d\bin\Rscript.exe"
if not defined RSCRIPT goto :nor
echo Using R at: %RSCRIPT%
set PAGEROWS=
set PAGESUM=
set WORDROWS=
set WORDSUM=
for /f "tokens=1,2,3,4" %%a in ('uv run --locked python -m solo_selenium layer1-counts') do (
  set PAGEROWS=%%a
  set PAGESUM=%%b
  set WORDROWS=%%c
  set WORDSUM=%%d
)
"%RSCRIPT%" tests\r\check-layer1.R %PAGEROWS% %PAGESUM% %WORDROWS% %WORDSUM%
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
