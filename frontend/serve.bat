@echo off
echo Serving frontend at http://127.0.0.1:5500 (backend expected at http://127.0.0.1:8000)
cd /d "%~dp0"
python -m http.server 5500 --bind 127.0.0.1
