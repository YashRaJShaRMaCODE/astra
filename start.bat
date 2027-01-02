@echo off
cd /d "%~dp0"
rem Turns Astra on. Ctrl+Alt+A turns her off or on; off = no mic, no RAM
start "" .venv\Scripts\pythonw.exe switch.py
