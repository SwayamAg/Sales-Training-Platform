#!/usr/bin/env bash
# Starts only the v2 UI on :8011. It sends API calls to the gateway on :8000, so start the
# backend first (python start.py already starts the v2 UI with it).
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

if command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
elif command -v python &> /dev/null; then
    PYTHON_CMD="python"
else
    echo "Error: Python is not installed or not in PATH."
    exit 1
fi

echo "===================================================="
echo " CANARA HSBC LIFE - Sales Training Platform, v2 UI"
echo "===================================================="
echo ""
if ! $PYTHON_CMD -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/gateway/health', timeout=2)" &> /dev/null; then
    echo "[WARNING] The gateway on :8000 is not answering. Pages will load, but sign-in and data"
    echo "          will fail until you start the backend with: python start.py"
    echo ""
fi
echo "Open your browser at: http://127.0.0.1:8011"
echo "Fallback (old UI):    http://127.0.0.1:8000"
echo "Press Ctrl+C to stop the v2 UI."
echo ""

exec $PYTHON_CMD frontend-v2/serve.py
