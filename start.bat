@echo off
REM Launch Ramo Speech-to-Text windowless (tray only).
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "main.py"
