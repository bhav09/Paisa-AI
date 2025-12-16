#!/bin/bash
# FinanceAI - Run Script (Unix/Mac/Linux)
# Starts both backend and frontend

set -euo pipefail

echo "🚀 Starting FinanceAI..."
echo ""

# Kill anything listening on a port (best-effort).
kill_port() {
    local port="$1"
    if ! command -v lsof >/dev/null 2>&1; then
        echo "⚠️  lsof not found; can't auto-kill port ${port}. Please free it manually if needed."
        return 0
    fi

    local tries=0
    while [ $tries -lt 5 ]; do
        # macOS/Linux: list PIDs listening on TCP port
        local pids
        pids="$(lsof -ti "tcp:${port}" -sTCP:LISTEN 2>/dev/null || true)"
        if [ -z "${pids}" ]; then
            return 0
        fi

        if [ $tries -eq 0 ]; then
            echo "⚠️  Port ${port} is in use. Stopping existing process(es): ${pids}"
            kill ${pids} 2>/dev/null || true
        else
            echo "⚠️  Port ${port} still in use. Force killing: ${pids}"
            kill -9 ${pids} 2>/dev/null || true
        fi

        sleep 1
        tries=$((tries + 1))
    done

    echo "❌ Could not free port ${port} after multiple attempts."
    return 1
}

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found!"
    echo "   Run: ./setup.sh first"
    exit 1
fi

# Check if .env exists
if [ ! -f "backend/.env" ]; then
    echo "❌ backend/.env not found!"
    echo "   Run: ./setup.sh first"
    exit 1
fi

# Check if NGC_API_KEY is set
if grep -q "your_ngc_api_key_here" backend/.env; then
    echo "⚠️  WARNING: NGC_API_KEY not configured in backend/.env"
    echo "   Please edit backend/.env and add your API key"
    echo "   Get your key from: https://ngc.nvidia.com/"
    echo ""
    echo "   Continuing anyway (non-interactive run)."
fi

# Function to cleanup on exit
cleanup() {
    echo ""
    echo "🛑 Shutting down servers..."
    kill $BACKEND_PID 2>/dev/null
    kill $FRONTEND_PID 2>/dev/null
    exit 0
}

trap cleanup SIGINT SIGTERM

# Ensure backend port is free before starting
kill_port 8000

# Start backend (with auto-reload)
echo "🔧 Starting backend server (reload enabled)..."
source venv/bin/activate
cd backend
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!
cd ..

# Wait for backend to start
sleep 3

# Start frontend
echo "🎨 Starting frontend server..."
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "✅ Both servers started!"
echo ""
echo "📍 Frontend: http://localhost:3000"
echo "📍 Backend:  http://localhost:8000"
echo "📚 API Docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop both servers"
echo ""

# Wait for processes
wait $BACKEND_PID $FRONTEND_PID

