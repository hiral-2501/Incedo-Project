@echo off
title Incedo Enterprise GenAI Platform
echo ================================================================
echo Starting Incedo Enterprise GenAI Knowledge Platform...
echo ================================================================

cd /d "%~dp0"
start "Incedo Backend (FastAPI)" cmd /k "backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000"

ping 127.0.0.1 -n 3 >nul

cd /d "%~dp0frontend"
start "Incedo Frontend (Vite)" cmd /k "npm run dev -- --host --port 5173"

cd /d "%~dp0"
echo.
echo ================================================================
echo Incedo GenAI Knowledge Platform is starting!
echo.
echo 1. Frontend UI:             http://localhost:5173
echo 2. Backend + Built UI:      http://localhost:8000
echo 3. Swagger API Docs:        http://localhost:8000/docs
echo.
echo Demo Accounts:
echo - Admin:   admin / incedo-admin-2026
echo - Analyst: analyst / incedo-analyst-2026
echo - Viewer:  viewer / incedo-viewer-2026
echo ================================================================
echo Wait 5 seconds, then open http://localhost:5173 in your browser.
echo Keep the two opened terminal windows running in the background.
pause
