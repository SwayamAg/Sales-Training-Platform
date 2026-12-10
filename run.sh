#!/usr/bin/env bash
# Canara HSBC Life — Sales Training Platform Runner for macOS / Linux
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "===================================================="
echo " CANARA HSBC LIFE — Sales Training Platform v3.0"
echo "===================================================="
echo ""
echo "Starting FastAPI backend server..."
echo "Open your browser at: http://127.0.0.1:8011 (v2 UI)"
echo "Fallback (old UI):    http://127.0.0.1:8000"
echo ""
echo "Press Ctrl+C to stop the server."
echo ""

# Prefer python3 or python
if command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
elif command -v python &> /dev/null; then
    PYTHON_CMD="python"
else
    echo "Error: Python is not installed or not in PATH."
    exit 1
fi

# v2 UI on :8011; it passes API calls to the server on :8000 and stops with this script
$PYTHON_CMD frontend-v2/serve.py &
UI_PID=$!
trap 'kill $UI_PID 2>/dev/null' EXIT

$PYTHON_CMD -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
