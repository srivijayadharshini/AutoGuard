@echo off
cd /d "%~dp0backend"
if not exist venv\Scripts\python.exe python -m venv venv
call venv\Scripts\activate
python -m pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
pause
