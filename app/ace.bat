@echo off
rem (c) 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
rem ACE intake, Windows starter. For education only. Not medical advice.
setlocal
cd /d "%~dp0"
set "VENV=%ACE_VENV%"
if "%VENV%"=="" set "VENV=%LOCALAPPDATA%\ACE\venv"
set "VPY=%VENV%\Scripts\python.exe"
"%VPY%" -c "import pydicom" >nul 2>&1 && goto run
echo First start: adding pydicom (needs the internet once)...
where py >nul 2>&1 && (py -3 -m venv "%VENV%") || (python -m venv "%VENV%")
if not exist "%VPY%" (echo Please install Python 3 from https://www.python.org/downloads/ and open this again. & pause & exit /b 1)
"%VPY%" -m pip install --quiet pydicom || (echo Could not add pydicom. Check the internet and try again. & pause & exit /b 1)
:run
rem if the program on disk is broken, go back to the last one that worked
"%VPY%" ace.py --self-check >nul 2>&1 && goto go
if not exist ace.py.prior goto go
"%VPY%" ace.py.prior --self-check >nul 2>&1 || goto go
copy /y ace.py.prior ace.py >nul && echo Went back to the last working version.
:go
"%VPY%" ace.py %*
if errorlevel 1 pause
