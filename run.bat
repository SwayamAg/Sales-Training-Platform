@echo off
title Canara HSBC Life - Sales Training Platform
color 1F
echo.
echo  ====================================================
echo   CANARA HSBC LIFE — Sales Training Platform v3.0
echo  ====================================================
echo.
echo  Starting FastAPI backend server...
echo  Open browser at: http://127.0.0.1:8000
echo.
echo  Press Ctrl+C to stop the server.
echo.
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
pause
