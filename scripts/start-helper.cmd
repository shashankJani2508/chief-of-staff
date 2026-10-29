@echo off
rem Starts the Chief of Staff laptop helper (watches Documents\Meetings). Close this window to stop it.
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m agent run
