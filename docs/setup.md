# Setup, configuration and tests

Full setup for the Sales Training Platform. The short version is in the [README](../README.md#quick-start).

## Install and run

```bash
python -m pip install -r backend/requirements.txt
cd vector-anim-engine/vector-anim-engine && npm install && cd ../..   # the animation engine (needs Node.js)
```

For narrated videos with the presenter, unzip **Rhubarb Lip Sync** (`Rhubarb-Lip-Sync-1.14.0-Windows.zip` or `-Linux.zip` from https://github.com/DanielSWolf/rhubarb-lip-sync/releases) into `tools/`. See [presenter/README.md](../microservices/video_gen_service/presenter/README.md).

Simplest: **`python start.py`** (or double-click `start.bat`). It starts every service and the v2 UI in the background and opens the v2 UI; Ctrl+C stops them all. Alternatively, on Windows **`run.bat`** starts each service in its own window (`dev.bat` adds auto-reload), and on macOS / Linux use `./run.sh`; all of them start the v2 UI too. Open **http://127.0.0.1:8011** (the v2 UI, the default) and sign in with an account from **`pass.txt`** (kept out of git; ask the project owner for it). The old UI is still served by the gateway at http://127.0.0.1:8000: use it as the fallback when the v2 UI is not running.

If the backend is already running and only the v2 UI is down (or you closed its window), start the UI on its own with **`run_v2.bat`** on Windows or **`./run_v2.sh`** on macOS / Linux. Both serve http://127.0.0.1:8011, warn you if the gateway on :8000 is not answering, and stop with Ctrl+C.

To start them by hand, run each in its own terminal:

```bash
python -m uvicorn microservices.core_auth_service.main:app --port 8001
python -m uvicorn microservices.pdf_service.main:app --port 8002
python -m uvicorn microservices.mcq_gen_service.main:app --port 8003
python -m uvicorn microservices.video_gen_service.main:app --port 8004
python -m uvicorn microservices.assessment_engine.main:app --port 8005
python -m uvicorn microservices.roleplay_service.main:app --port 8006
python -m uvicorn microservices.analytics_service.main:app --port 8007
python -m uvicorn backend.main:app --port 8010
python -m uvicorn microservices.gateway.main:app --port 8000
python frontend-v2/serve.py          # v2 UI on :8011 (V2_PORT and GATEWAY_URL change its port and gateway)
```

On first start the services copy their data out of `training.db` once (question banks into mcq-gen-service, tests and attempts into assessment-engine, leads and calls into roleplay-service); `training.db` itself is only read for that. A brand-new install gets its first passwords in the git-ignored `seed_credentials.txt`. Gateway health: http://127.0.0.1:8000/gateway/health.

Optional settings go in a `.env` file at the project root. Shared ones use the `TRAINING_` prefix; video-gen-service also reads `VIDEO_*` (all of them are in `microservices/video_gen_service/config.py`):

| Variable | Purpose |
|---|---|
| `TRAINING_OLLAMA_MODE` | `local` or `cloud` |
| `TRAINING_OLLAMA_MODEL` | model name, e.g. `llama3.2` |
| `TRAINING_LOCAL_OLLAMA_ENDPOINT` / `TRAINING_OLLAMA_ENDPOINT` | LLM endpoints |
| `TRAINING_OLLAMA_API_KEY` | key for the cloud endpoint |
| `TRAINING_ELEVENLABS_API_KEY` | narration voice. When set, ElevenLabs is the only voice (re-read on every render); when not, the free edge-tts voices narrate |
| `VIDEO_ELEVENLABS_VOICE_ID` | ElevenLabs voice (empty: a female voice from the account is picked) |
| `VIDEO_PRESENTER` / `VIDEO_NARRATE_SCRIPTS` | `false` turns the presenter or the narration off |
| `VIDEO_{PLANNER,SCRIPT,REVIEWER}_{PROVIDER,MODEL,API_KEY}` | the model for each video agent role |
| `TRAINING_AUTH_SECRET` | token signing key (auto-generated into `.auth_secret` if unset) |

The v2 UI can run on its own with `run_v2.bat` / `./run_v2.sh` (or `frontend-v2\serve.bat`, or `python frontend-v2/serve.py`): it serves http://127.0.0.1:8011 and passes `/api`, `/generated`, `/uploads` and `/static` to the gateway on :8000, so the backend needs no CORS change. To host the old frontend separately, run `frontend\serve.bat` and open http://127.0.0.1:5500; it calls the API on port 8000 (change `frontend/config.js` if yours differs).

## Tests

```bash
python -m pytest backend/tests                                   # monolith regression suite (on a copy of training.db)
python -m pytest microservices/gateway/test_gateway.py           # whole stack through the gateway, in-process
python -m pytest microservices/core_auth_service/test_service.py
python -m pytest microservices/pdf_service/test_service.py
python -m pytest microservices/mcq_gen_service/test_service.py
python -m pytest microservices/video_gen_service/test_service.py
python -m pytest microservices/video_gen_service/test_presenter.py   # narration, lip-sync, presenter, compose
python -m pytest microservices/assessment_engine/test_service.py
python -m pytest microservices/roleplay_service/test_service.py
python -m pytest microservices/analytics_service/test_service.py
```

All run offline on temporary storage, never modify `training.db` and never call ElevenLabs. `test_gateway.py` also checks that every API call in `frontend/*.js` (the old UI) still reaches a working handler; it does not scan `frontend-v2/` yet. Check the v2 UI in a browser at http://127.0.0.1:8011.

Browser check of the real UI (starts the whole stack on copies of the data, logs in as an admin and a learner, opens every page):

```bash
python scripts/ui_smoke.py
```

Run the files one per command: the backend reads its settings once per process.

Render one script to a narrated MP4 with the presenter, without starting any server:

```bash
python scripts/render_scripts.py Sample_video.json --out OUTPUT/sample-presenter.mp4 --force
```

