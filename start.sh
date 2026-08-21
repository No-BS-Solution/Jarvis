#!/bin/bash
# JARVIS Worker OS — one-command start / restart (macOS / Linux)
set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "🛑 Stopping existing processes..."
lsof -ti:8000 | xargs kill -9 2>/dev/null || true
lsof -ti:5173 | xargs kill -9 2>/dev/null || true
sleep 1

echo "🚀 Starting backend (DB + scheduler + API + WS)..."
cd "$ROOT/backend"
# Activate a venv if one exists; otherwise use the system python.
if [ -f venv/bin/activate ]; then source venv/bin/activate; fi
python main.py &
BACKEND_PID=$!
sleep 2

echo "🎨 Starting frontend..."
cd "$ROOT/frontend"
npm run dev &
FRONTEND_PID=$!
sleep 2

echo ""
echo "✅ JARVIS Worker OS is running!"
echo "   Dashboard → http://localhost:5173  (pid $FRONTEND_PID)"
echo "   API       → http://localhost:8000  (pid $BACKEND_PID)"
echo ""
echo "Press Ctrl+C to stop both."

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo '🛑 Stopped.'; exit" INT TERM
wait
