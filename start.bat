@echo off
echo ============================================================
echo  ReconcileAI — Quick Start (Windows)
echo ============================================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.11+
    pause
    exit /b 1
)

REM Check Node
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js not found. Please install Node.js 18+
    pause
    exit /b 1
)

echo [1/4] Setting up Python virtual environment...
cd backend
if not exist venv (
    python -m venv venv
)
call venv\Scripts\activate.bat

echo [2/4] Installing Python dependencies...
pip install -r requirements.txt -q

echo [3/4] Seeding demo database...
python -m app.db.seed

echo [4/4] Starting FastAPI backend on http://localhost:8000 ...
echo.
echo  API Docs: http://localhost:8000/docs
echo  Health:   http://localhost:8000/health
echo.
echo  To start the frontend, open a NEW terminal and run:
echo    cd frontend
echo    npm install
echo    npm run dev
echo.
echo  Then open: http://localhost:3000
echo.
echo  Demo Login:
echo    Email:    admin@pinnacleaccounting.com
echo    Password: Demo@123!
echo.
start uvicorn app.main:app --reload --port 8000

echo [DONE] Backend starting in background window.
pause
