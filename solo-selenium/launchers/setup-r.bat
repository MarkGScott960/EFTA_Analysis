@echo off
rem setup-r.bat -- build or restore the pinned R environment (renv with arrow and duckdb).
rem First run creates renv.lock; later runs restore from it. Downloads packages from CRAN. Several minutes.
rem Finds R on PATH, or else the newest version under Program Files\R.
setlocal
cd /d "%~dp0.."
set "RSCRIPT="
for /f "delims=" %%p in ('where Rscript 2^>nul') do if not defined RSCRIPT set "RSCRIPT=%%p"
if not defined RSCRIPT for /f "delims=" %%d in ('dir /b /ad /o-n "%ProgramFiles%\R\R-*" 2^>nul') do if not defined RSCRIPT if exist "%ProgramFiles%\R\%%d\bin\Rscript.exe" set "RSCRIPT=%ProgramFiles%\R\%%d\bin\Rscript.exe"
if not defined RSCRIPT goto :nor
echo Using R at: %RSCRIPT%
if exist "renv.lock" goto :restore
"%RSCRIPT%" --vanilla tests\r\setup-renv.R
goto :finish
:restore
"%RSCRIPT%" tests\r\setup-renv.R
:finish
set RESULT=%errorlevel%
echo.
echo If renv.lock was just created, commit renv.lock, .Rprofile, renv\activate.R, and renv\settings.json.
pause
exit /b %RESULT%

:nor
echo R was not found on PATH or under %ProgramFiles%\R.
echo Install R from https://cran.r-project.org/bin/windows/base/ and run this again.
pause
exit /b 1
