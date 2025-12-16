@echo off
REM FinanceAI - Unified Setup Script (Windows)

echo 🚀 Setting up FinanceAI...

REM Create virtual environment in root
echo 📦 Creating virtual environment in root...
python -m venv venv

REM Activate virtual environment
echo 🔧 Activating virtual environment...
call venv\Scripts\activate

REM Upgrade pip
echo ⬆️  Upgrading pip...
python -m pip install --upgrade pip

REM Install backend requirements
echo 📥 Installing backend dependencies...
pip install -r backend\requirements.txt

REM Install frontend dependencies
echo 📥 Installing frontend dependencies...
cd frontend
call npm install
cd ..

REM Create .env if it doesn't exist
if not exist backend\.env (
    echo 📝 Creating backend\.env file...
    copy backend\env.example backend\.env
    echo ⚠️  IMPORTANT: Edit backend\.env and add your NGC_API_KEY
    echo    Get your key from: https://ngc.nvidia.com/
)

echo.
echo ✅ Setup complete!
echo.
echo 📋 Next steps:
echo    1. Edit backend\.env and add your NGC_API_KEY
echo    2. Run: run.bat (to start both servers)
echo.
pause

