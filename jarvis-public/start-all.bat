@echo off
cd /d "%~dp0"
start "Jarvis voice" /min voice\.venv\Scripts\python.exe voice\server.py
start "" /min cmd /c "timeout /t 4 >nul & start chrome http://localhost:4700"
py server.py
