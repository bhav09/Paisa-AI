#!/bin/bash

# Start script for Financial Q&A Backend

echo "🚀 Starting Financial Q&A Backend..."
echo ""

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies..."
pip install -q -r requirements.txt

# Check for .env file
if [ ! -f ".env" ]; then
    echo "⚠️  No .env file found!"
    echo "📝 Creating .env from env.example..."
    cp env.example .env
    echo ""
    echo "⚠️  IMPORTANT: Please edit .env and add your NGC_API_KEY before continuing!"
    echo "   Get your API key from: https://ngc.nvidia.com/"
    echo ""
    echo "After adding your API key, run this script again."
    exit 1
fi

# Check if NGC_API_KEY is set
if grep -q "your_ngc_api_key_here" .env; then
    echo "⚠️  NGC_API_KEY is not configured in .env file!"
    echo "   Please edit .env and add your NGC API key"
    echo "   Get your API key from: https://ngc.nvidia.com/"
    exit 1
fi

echo ""
echo "✅ Setup complete! Starting server..."
echo "📍 Server will be available at: http://localhost:8000"
echo "📚 API Documentation: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Start the server
python main.py

