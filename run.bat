@echo off
title Canara HSBC Life - Sales Training Platform
color 1F
cd /d "%~dp0"
echo.
echo  ====================================================
echo   CANARA HSBC LIFE — Sales Training Platform v3.0
echo  ====================================================
echo.
echo  Starting services (each in its own window):
echo    core-auth-service  http://127.0.0.1:8001
echo    pdf-service        http://127.0.0.1:8002
echo    mcq-gen-service    http://127.0.0.1:8003
echo    video-gen-service  http://127.0.0.1:8004
echo    assessment-engine  http://127.0.0.1:8005
echo    roleplay-service   http://127.0.0.1:8006
echo    analytics-service  http://127.0.0.1:8007
echo    monolith backend   http://127.0.0.1:8010
echo    API gateway        http://127.0.0.1:8000   (old UI, fallback)
echo    v2 UI              http://127.0.0.1:8011   ^<-- open this one
echo.
start "core-auth-service :8001" cmd /k python -m uvicorn microservices.core_auth_service.main:app --host 127.0.0.1 --port 8001
start "pdf-service :8002" cmd /k python -m uvicorn microservices.pdf_service.main:app --host 127.0.0.1 --port 8002
start "mcq-gen-service :8003" cmd /k python -m uvicorn microservices.mcq_gen_service.main:app --host 127.0.0.1 --port 8003
start "video-gen-service :8004" cmd /k python -m uvicorn microservices.video_gen_service.main:app --host 127.0.0.1 --port 8004
start "assessment-engine :8005" cmd /k python -m uvicorn microservices.assessment_engine.main:app --host 127.0.0.1 --port 8005
start "roleplay-service :8006" cmd /k python -m uvicorn microservices.roleplay_service.main:app --host 127.0.0.1 --port 8006
start "analytics-service :8007" cmd /k python -m uvicorn microservices.analytics_service.main:app --host 127.0.0.1 --port 8007
start "monolith :8010" cmd /k python -m uvicorn backend.main:app --host 127.0.0.1 --port 8010
start "frontend-v2 :8011" cmd /k python frontend-v2\serve.py
timeout /t 5 /nobreak >nul
echo  Open your browser at: http://127.0.0.1:8011
echo  Fallback (old UI):    http://127.0.0.1:8000
echo  Press Ctrl+C to stop the gateway (close the other windows to stop the services).
echo.
python -m uvicorn microservices.gateway.main:app --host 127.0.0.1 --port 8000
pause
