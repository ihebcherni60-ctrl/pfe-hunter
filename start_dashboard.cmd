@echo off
start "" pythonw "%~dp0server.py"
timeout /t 2 >nul
start "" http://127.0.0.1:8765
