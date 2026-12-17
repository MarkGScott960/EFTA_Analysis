@echo off
rem run-profile.bat -- double-click to run scoping step S-1 (read-only on the data).
rem Takes a few minutes. Re-running starts over and overwrites the three output files.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found on PATH. Install Python 3.9+ and try again.
  pause
  exit /b 1
)
python -c "import pymupdf" 2>nul
if errorlevel 1 (
  echo PyMuPDF is not installed. Run this once, then double-click again:
  echo     python -m pip install pymupdf
  pause
  exit /b 1
)
python profile_corpus.py %*
echo.
echo Results are in ..\data\scoping\profile-summary.md
pause
