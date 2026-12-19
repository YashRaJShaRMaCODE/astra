@echo off
cd /d "%~dp0"
rem Ctrl+Esc turns Aria on/off; off = no mic, no RAM
start "" .venv\Scripts\pythonw.exe switch.py
