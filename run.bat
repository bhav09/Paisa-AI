@echo off
REM FinanceAI - Run Script (Windows)
REM Starts both backend and frontend

echo 🚀 Starting FinanceAI...
echo.

REM Check if virtual environment exists
if not exist venv (
    echo ❌ Virtual environment not found!
    echo    Run: setup.bat first
    pause
    exit /b 1
)

REM Check if .env exists
if not exist backend\.env (
    echo ❌ backend\.env not found!
    echo    Run: setup.bat first
    pause
    exit /b 1
)

REM Check if NGC_API_KEY is set
findstr /C:"your_ngc_api_key_here" backend\.env >nul
if %errorlevel% equ 0 (
    echo ⚠️  WARNING: NGC_API_KEY not configured in backend\.env
    echo    Please edit backend\.env and add your API key
    echo    Get your key from: https://ngc.nvidia.com/
    echo.
    set /p "continue=Continue anyway? (y/n): "
    if /i not "%continue%"=="y" exit /b 1
)

echo 🔧 Starting backend server...
start "Backend" cmd /k "cd backend && ..\venv\Scripts\activate && python main.py"

REM Wait for backend to start
timeout /t 3 /nobreak >nul

echo 🎨 Starting frontend server...
start "Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo ✅ Both servers started in separate windows!
echo.
echo 📍 Frontend: http://localhost:3000
echo 📍 Backend:  http://localhost:8000
echo 📚 API Docs: http://localhost:8000/docs
echo.
echo Close the terminal windows to stop the servers
echo.
pause

