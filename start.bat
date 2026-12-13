@echo off
cd /d "%~dp0"
set OLLAMA_MAX_LOADED_MODELS=1
set OLLAMA_NUM_PARALLEL=1
start "" /min "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve >nul 2>&1
start "" .venv\Scripts\pythonw.exe main.py
