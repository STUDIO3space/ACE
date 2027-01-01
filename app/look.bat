@echo off
rem (c) 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
rem ACE viewer, Windows starter. For education only. Not medical advice.
cd /d "%~dp0"
where py >nul 2>&1 && (py -3 look.py %*) || (python look.py %*)
if errorlevel 1 pause
