@echo off
echo ============================================
echo   IT Admin Agent - Run Application
echo ============================================
echo.

echo Starting FastAPI server on http://localhost:8000 ...
start "IT Admin Panel - Server" cmd /k "cd /d %~dp0 && uvicorn main:app --reload --port 8000"

echo Waiting for server to start...
timeout /t 3 /nobreak >nul

echo.
echo Starting AI Agent...
echo.
cd /d %~dp0
python agent.py
