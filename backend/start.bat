@echo off
REM Start script for Financial Q&A Backend (Windows)

echo 🚀 Starting Financial Q&A Backend...
echo.

REM Check if virtual environment exists
if not exist "venv" (
    echo 📦 Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
echo 🔧 Activating virtual environment...
call venv\Scripts\activate

REM Install dependencies
echo 📥 Installing dependencies...
pip install -q -r requirements.txt

REM Check for .env file
if not exist ".env" (
    echo ⚠️  No .env file found!
    echo 📝 Creating .env from env.example...
    copy env.example .env
    echo.
    echo ⚠️  IMPORTANT: Please edit .env and add your NGC_API_KEY before continuing!
    echo    Get your API key from: https://ngc.nvidia.com/
    echo.
    echo After adding your API key, run this script again.
    exit /b 1
)

REM Check if NGC_API_KEY is set
findstr /C:"your_ngc_api_key_here" .env >nul
if %errorlevel% equ 0 (
    echo ⚠️  NGC_API_KEY is not configured in .env file!
    echo    Please edit .env and add your NGC API key
    echo    Get your API key from: https://ngc.nvidia.com/
    exit /b 1
)

echo.
echo ✅ Setup complete! Starting server...
echo 📍 Server will be available at: http://localhost:8000
echo 📚 API Documentation: http://localhost:8000/docs
echo.
echo Press Ctrl+C to stop the server
echo.

REM Start the server
python main.py

