# Canara HSBC Life Sales Training Platform

A full-stack sales training application for insurance product onboarding, policy learning, AI-generated assessments, and lead practice. The project combines a FastAPI backend with a browser-based frontend to deliver an admin portal and a sales learner experience for Canara HSBC Life training workflows.

## Overview

This application is designed to help training teams:

- upload and process insurance policy PDFs
- generate training modules and question banks from policy documents
- review and approve AI-generated content
- create assessments and test windows by channel
- track learner progress and score attempts
- manage leads and lead-practice scenarios
- provide roleplay-based AI coaching for sales conversations

The app is organized around a SQLite-backed backend and a static HTML/CSS/JS frontend served from the project root.

## Key Features

### Admin portal
- upload policy documents
- review extracted policy metadata
- approve or manage generated content
- create training videos and scripts
- approve question banks and assessments
- manage users, teams, and channels
- view reports and learner analytics

### Sales training experience
- product and policy learning modules
- question-bank-based learning
- assessments and test attempts
- video-based training assets
- lead practice and sales coaching workflow
- AI-assisted conversational roleplay support

### AI and content generation
- PDF ingestion with OCR fallback via `pdf2image` and `pytesseract`
- AI-powered extraction and fallback product summaries
- question generation and assessment composition
- roleplay chat response generation through the backend AI service

## Tech Stack

- Python 3.11+
- FastAPI
- SQLAlchemy
- SQLite (default database)
- Pydantic / Pydantic Settings
- Uvicorn
- HTML + CSS + vanilla JavaScript frontend
- PDF processing: `pypdf`, `pdf2image`, `pytesseract`
- Media generation: `moviepy`, `Pillow`
- HTTP client: `httpx`

## Project Structure

```text
.
├── app.js                  # frontend application logic
├── index.html              # main page shell
├── styles.css              # frontend styling
├── requirements.txt        # Python dependencies
├── run.bat                 # Windows startup command
├── dev.bat                 # dev startup shortcut
├── test_roleplay.py        # smoke test for roleplay AI flow
├── backend/
│   ├── __init__.py
│   ├── ai.py               # AI service abstraction and Ollama integration
│   ├── config.py           # app settings and environment config
│   ├── database.py         # DB engine/session setup
│   ├── ext_routes.py       # extra routes
│   ├── fix.py              # helper/fix utilities
│   ├── main.py             # FastAPI application entry point
│   ├── models.py           # SQLAlchemy ORM models
│   ├── schemas.py          # request/response schemas
│   ├── services.py         # business logic, seeding, lead generation, policy ingestion
│   ├── video.py            # video/package preview code
│   └── ...
├── uploads/                # uploaded policy documents
├── generated/              # generated media and preview outputs
├── training.db             # SQLite database created at runtime
└── README.md
```

## Local Setup

1. Open a terminal in the project folder.
2. Create and activate a virtual environment if desired.
3. Install dependencies:

```bash
python -m pip install -r requirements.txt
```

4. Start the backend:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

5. Open the app in a browser:

```text
http://127.0.0.1:8000
```

### Windows shortcut

You can also use:

```batch
run.bat
```

or:

```batch
dev.bat
```

## Default Seeded Accounts

The database seeds a few demo users automatically on startup if no users exist.

### Admin
- Email: `admin@gmail.com`
- Password: `Hsbc@123`

### Sales users
- Email: `aarav.sales@example.com`
- Password: `sales123`
- Email: `meera.rm@example.com`
- Password: `sales123`

## Configuration

The app reads settings from environment variables prefixed with `TRAINING_` and supports defaults for:

- `TRAINING_OLLAMA_MODEL`
- `TRAINING_OLLAMA_MODE`
- `TRAINING_LOCAL_OLLAMA_ENDPOINT`
- `TRAINING_OLLAMA_API_KEY`
- `TRAINING_OLLAMA_ENDPOINT`
- `TRAINING_ELEVENLABS_API_KEY`

The default database is a SQLite file created at the project root as `training.db`.

## Database and Data Model

The application stores:

- users and roles
- teams and channel assignments
- policy documents and extracted policy metadata
- learning assets and video packages
- assessments and attempts
- leads and user progress

Core ORM entities are defined in `backend/models.py` and include:

- `User`
- `Team`
- `SalesChannel`
- `Policy`
- `Document`
- `LearningAsset`
- `Assessment`
- `Attempt`
- `Lead`
- `UserProgress`
- `TestProgress`

## AI Behavior

The backend AI service supports:

- local Ollama chat requests
- cloud/Ollama-compatible API requests when configured
- fallback responses if AI requests fail

This is used for:

- policy extraction
- roleplay coaching
- assessment generation support
- sales-training conversational prompts

## Validation

The project includes a smoke test to validate the roleplay flow:

```bash
python -m pytest -q
```

Current verified status from the project environment:

- test suite passes
- backend imports successfully
- app serves successfully at `http://127.0.0.1:8000`

## Notes

- This project is a training and learning platform, not a production-grade bank system.
- It is built for internal sales enablement and product training workflows.
- The frontend is a single-page browser app using vanilla JavaScript and backend APIs.

## License

No explicit license file is included in the repository. Usage should follow the ownership and internal distribution constraints of the organization using this project.

