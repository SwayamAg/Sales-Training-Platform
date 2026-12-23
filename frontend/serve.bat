@echo off
echo Serving frontend v2 at http://127.0.0.1:8011 (backend expected at http://127.0.0.1:8000)
cd /d "%~dp0"
python serve.py
