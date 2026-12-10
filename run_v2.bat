@echo off
title Sales Training - v2 UI :8011
cd /d "%~dp0"
echo.
echo  ====================================================
echo   CANARA HSBC LIFE - Sales Training Platform, v2 UI
echo  ====================================================
echo.
echo  Starts only the v2 UI on http://127.0.0.1:8011.
echo  It sends API calls to the gateway on http://127.0.0.1:8000, so start the backend
echo  first (start.py, start.bat or run.bat already start the v2 UI with it).
echo.
python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/gateway/health', timeout=2)" >nul 2>&1
if errorlevel 1 (
  echo  [WARNING] The gateway on :8000 is not answering. Pages will load, but sign-in and data
  echo            will fail until you start the backend with start.bat or run.bat.
  echo.
)
echo  Open your browser at: http://127.0.0.1:8011
echo  Fallback (old UI):    http://127.0.0.1:8000
echo  Press Ctrl+C to stop the v2 UI.
echo.
start "" http://127.0.0.1:8011
python frontend-v2\serve.py
pause
