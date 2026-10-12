#!/usr/bin/env bash
# Frontend standalone server for macOS / Linux
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "Serving frontend at http://127.0.0.1:5500 (backend expected at http://127.0.0.1:8000)"

if command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
elif command -v python &> /dev/null; then
    PYTHON_CMD="python"
else
    echo "Error: Python is not installed or not in PATH."
    exit 1
fi

$PYTHON_CMD -m http.server 5500 --bind 127.0.0.1
