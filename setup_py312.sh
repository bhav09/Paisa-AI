#!/bin/bash
# FinanceAI Setup with Python 3.12 (Recommended)

echo "🚀 Setting up FinanceAI with Python 3.12..."

# Check if Python 3.12 is installed
if ! command -v python3.12 &> /dev/null; then
    echo "❌ Python 3.12 not found!"
    echo ""
    echo "📥 Install Python 3.12 with:"
    echo "   brew install python@3.12"
    echo ""
    exit 1
fi

echo "✅ Python 3.12 found"
python3.12 --version

# Remove old venv if exists
if [ -d "venv" ]; then
    echo "🗑️  Removing old virtual environment..."
    rm -rf venv
fi

# Create virtual environment with Python 3.12
echo "📦 Creating virtual environment with Python 3.12..."
python3.12 -m venv venv

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "⬆️  Upgrading pip..."
pip install --upgrade pip

# Install backend requirements
echo "📥 Installing backend dependencies..."
pip install -r backend/requirements.txt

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
echo "✅ Setup complete with Python 3.12!"
echo ""
echo "📋 Next steps:"
echo "   1. Edit backend/.env and add your NGC_API_KEY"
echo "   2. Run: ./run.sh (to start both servers)"
echo ""

