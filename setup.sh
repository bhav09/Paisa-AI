#!/bin/bash
# FinanceAI - Unified Setup Script (Unix/Mac/Linux)

echo "🚀 Setting up FinanceAI..."

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d. -f1)
PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d. -f2)

echo "📍 Detected Python $PYTHON_VERSION"

if [ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -ge 14 ]; then
    echo "⚠️  WARNING: Python 3.14+ detected. Some packages may not be compatible."
    echo "   Recommended: Use Python 3.12"
    echo ""
    echo "   Install Python 3.12 with: brew install python@3.12"
    echo "   Then run: python3.12 -m venv venv && source venv/bin/activate"
    echo ""
    read -p "Continue with Python $PYTHON_VERSION anyway? (y/n): " -n 1 -r
    echo ""
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Setup cancelled. Please use Python 3.12 or 3.13"
        exit 1
    fi
fi

# Create virtual environment in root
echo "📦 Creating virtual environment in root..."
python3 -m venv venv

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "⬆️  Upgrading pip..."
pip install --upgrade pip

# Install backend requirements
echo "📥 Installing backend dependencies..."
if ! pip install -r backend/requirements.txt; then
    echo ""
    echo "❌ Backend installation failed!"
    echo ""
    echo "🔧 Quick fix options:"
    echo "   1. Use Python 3.12: brew install python@3.12"
    echo "   2. Or manually activate venv and try: pip install pandas --upgrade"
    echo ""
    exit 1
fi

# Install frontend dependencies
echo "📥 Installing frontend dependencies..."
cd frontend
npm install
cd ..

# Create .env if it doesn't exist
if [ ! -f backend/.env ]; then
    echo "📝 Creating backend/.env file..."
    cp backend/env.example backend/.env
    echo "⚠️  IMPORTANT: Edit backend/.env and add your NGC_API_KEY"
    echo "   Get your key from: https://ngc.nvidia.com/"
fi

echo ""
echo "✅ Setup complete!"
echo ""
echo "📋 Next steps:"
echo "   1. Edit backend/.env and add your NGC_API_KEY"
echo "   2. Run: ./run.sh (to start both servers)"
echo ""

