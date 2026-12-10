@echo off
echo Starting the Sales Training stack with auto-reload.
echo   Open the v2 UI at http://127.0.0.1:8011 (old UI fallback: http://127.0.0.1:8000)
cd /d "%~dp0"
start "core-auth-service :8001" cmd /k python -m uvicorn microservices.core_auth_service.main:app --reload --host 127.0.0.1 --port 8001
start "pdf-service :8002" cmd /k python -m uvicorn microservices.pdf_service.main:app --reload --host 127.0.0.1 --port 8002
start "mcq-gen-service :8003" cmd /k python -m uvicorn microservices.mcq_gen_service.main:app --reload --host 127.0.0.1 --port 8003
start "video-gen-service :8004" cmd /k python -m uvicorn microservices.video_gen_service.main:app --reload --host 127.0.0.1 --port 8004
start "assessment-engine :8005" cmd /k python -m uvicorn microservices.assessment_engine.main:app --reload --host 127.0.0.1 --port 8005
start "roleplay-service :8006" cmd /k python -m uvicorn microservices.roleplay_service.main:app --reload --host 127.0.0.1 --port 8006
start "analytics-service :8007" cmd /k python -m uvicorn microservices.analytics_service.main:app --reload --host 127.0.0.1 --port 8007
start "monolith :8010" cmd /k python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8010
start "frontend-v2 :8011" cmd /k python frontend-v2\serve.py
timeout /t 5 /nobreak >nul
python -m uvicorn microservices.gateway.main:app --reload --host 127.0.0.1 --port 8000
