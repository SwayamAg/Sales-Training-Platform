"""The monolith backend (FastAPI app on port 8010).

It owns policies, uploaded documents, learning assets (videos, question banks, notes) and
learner progress. Requests reach it through the API gateway on port 8000.
"""
from contextlib import asynccontextmanager
import json
import logging
from typing import Optional
from pathlib import Path
from datetime import datetime
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from .ai import ai_service
from .auth import auth_middleware
from .config import ROOT_DIR, get_settings
from .database import Base, engine, get_db, SessionLocal
from .models import LearningAsset, Policy, UploadedFile, UserProgress
from .schemas import (
    BulkApproveRequest, BulkDeleteQuestionsRequest, ChatRequest,
    GenerateRequest, ProductCreate,
    StudyNotesRequest, ProgressUpdate,
    QuestionBankReviewRequest, QuestionBankReviewItem, QuestionGenerateRequest, QuestionAddRequest,
)
from .services import (
    backfill_question_ids, generate_assets_for_policy, ingest_policy_pdf,
    load_question_bank, next_question_id, questions_by_qid,
    policy_source_file, seed_database, utc_iso, video_file_missing,
)
from .video import package_from_body, render_preview_video
from .ext_routes import router as ext_router
from .content_routes import router as content_router
from .internal_routes import router as internal_router
from .roleplay_routes import router as roleplay_router
from .roleplay_engine import seed_scenarios

settings = get_settings()
@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Prepare the database when the app starts."""
    startup()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(ext_router)
app.include_router(content_router)
app.include_router(internal_router)
app.include_router(roleplay_router)


ROOT_DIR = Path(__file__).resolve().parents[1]

# Only the API gateway calls this service (browsers talk to the gateway), so no CORS here (SEC-08)
app.middleware("http")(auth_middleware)

# Mount generated media directory
app.mount("/generated", StaticFiles(directory=str(settings.generated_dir)), name="generated")

ALL_CHANNELS = ["HSBC", "Canara", "Direct Distribution", "Agency"]


# Old column names still sent next to the new ones, so older clients keep working.
# The API keeps calling an uploaded file a "document": policies still return document_id.
LEGACY_ALIASES = {"policies": {"file_id": ["document_id", "source_document_id"], "user_ids": ["assigned_to_users"]},
                  "learning_assets": {"user_ids": ["assigned_to_users"]}}


def row_dict(row) -> dict:
    """Turn a database row into a dict for JSON.

    The password hash is dropped, old column names are added as aliases for older clients,
    and datetimes become UTC ISO strings.
    """
    data = {column.name: getattr(row, column.name) for column in row.__table__.columns}
    data.pop("password_hash", None)
    for new, olds in LEGACY_ALIASES.get(row.__tablename__, {}).items():
        for old in olds:
            data[old] = data[new]
    for key, value in data.items():
        if isinstance(value, datetime):
            data[key] = utc_iso(value)
    return data


def asset_dict(asset: LearningAsset) -> dict:
    """Turn a learning asset into a dict; video packages also say whether their MP4 is missing."""
    data = row_dict(asset)
    if asset.asset_type == "video_package":
        data["video_missing"] = video_file_missing(asset)
    return data


def ensure_database() -> None:
    """Create or upgrade the tables, then add the seed data and any missing question ids."""
    rename_old_tables()
    Base.metadata.create_all(bind=engine)
    migrate_sqlite()
    db = SessionLocal()
    try:
        seed_database(db)
        seed_scenarios(db)
        backfill_question_ids(db)
    finally:
        db.close()


def startup() -> None:
    """Run once when the app starts."""
    ensure_database()


@app.get("/api/health")
def health() -> dict:
    """Health check: the app is up and which model it is set to use."""
    return {"ok": True, "model": settings.ollama_model, "database": "connected"}


@app.get("/api/ai/status")
async def ai_status() -> dict:
    """Whether the AI model can be reached."""
    return await ai_service.status()


# ─── Bootstrap ────────────────────────────────────────────────────────────────
@app.get("/api/bootstrap")
def bootstrap(db: Session = Depends(get_db)) -> dict:
    """This service's part of the frontend's start-up data. The API gateway adds users, teams and
    channels (core-auth-service), assessments and attempts (assessment-engine), and leads, call
    attempts and lead_admin (roleplay-service)."""
    return {
        "documents": [row_dict(item) for item in db.query(UploadedFile).order_by(UploadedFile.id.desc()).all()],
        "policies": [row_dict(item) for item in db.query(Policy).all()],
        "assets": [asset_dict(item) for item in db.query(LearningAsset).order_by(LearningAsset.id.desc()).all()],
        "user_progress": [row_dict(item) for item in db.query(UserProgress).all()],
    }


# Users, teams, channels and logins moved to microservices/core_auth_service.
# ─── Documents & Policies ─────────────────────────────────────────────────────
@app.get("/api/documents")
def list_documents(db: Session = Depends(get_db)) -> list[dict]:
    """List uploaded documents, newest first, with the policy each one belongs to."""
    docs = db.query(UploadedFile).order_by(UploadedFile.id.desc()).all()
    results = []
    for d in docs:
        row = row_dict(d)
        policy = db.query(Policy).filter(Policy.file_id == d.id).first()
        row["policy_id"] = policy.id if policy else None
        row["policy_title"] = policy.title if policy else None
        row["channel"] = policy.channel if policy else "HSBC"
        results.append(row)
    return results


@app.get("/api/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)) -> dict:
    """Return one uploaded document with its policy (404 if not found)."""
    doc = db.get(UploadedFile, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    row = row_dict(doc)
    policy = db.query(Policy).filter(Policy.file_id == doc.id).first()
    row["policy_id"] = policy.id if policy else None
    row["policy_title"] = policy.title if policy else None
    row["channel"] = policy.channel if policy else "HSBC"
    return row


@app.post("/api/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    content_name: str = Form(""),
    category: str = Form("Product Training"),
    channel: str = Form("HSBC"),
    product_type: str = Form("Term Insurance"),
    voice: str = Form("default"),
    auto_generate: bool = Form(False),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db)
) -> dict:
    """Upload a policy document and create a policy for it.

    With auto_generate, learning assets are generated from it in the background.
    """
    allowed_ext = (".pdf", ".docx", ".txt")
    if not any(file.filename.lower().endswith(e) for e in allowed_ext):
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, or TXT files are supported")
    stem = Path(file.filename).stem
    count = len(list(settings.upload_dir.glob("*"))) + 1
    target = settings.upload_dir / f"{stem}-{count}{Path(file.filename).suffix}"
    target.write_bytes(await file.read())
    return await ingest_policy_pdf(db, file.filename, target, content_name, voice, category, channel, product_type, auto_generate=auto_generate, background_tasks=background_tasks)


@app.get("/api/policies/{policy_id}/pdf")
def get_policy_pdf(policy_id: int, db: Session = Depends(get_db)):
    """Send a policy's source document as a PDF."""
    target_path, doc = policy_source_file(db, policy_id)
    return FileResponse(str(target_path), media_type="application/pdf", filename=doc.filename)

@app.post("/api/policies/{policy_id}/approve")
def approve_policy(policy_id: int, db: Session = Depends(get_db)) -> dict:
    """Mark a policy as Approved."""
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.approval_status = "Approved"
    
    db.commit()
    return {"ok": True}


@app.put("/api/policies/{policy_id}")
def update_policy(policy_id: int, payload: dict, db: Session = Depends(get_db)) -> dict:
    """Change a policy's editable fields (title, product type, category, ...)."""
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    if "title" in payload:
        policy.title = payload["title"]
    if "product_type" in payload:
        policy.product_type = payload["product_type"]
    if "category" in payload:
        policy.category = payload["category"]
    if "channel" in payload:
        policy.channel = payload["channel"]
    if "summary" in payload:
        policy.summary = payload["summary"]
    if "target_customer" in payload:
        policy.target_customer = payload["target_customer"]
    if "approval_status" in payload:
        policy.approval_status = payload["approval_status"]
    db.commit()
    return row_dict(policy)


@app.delete("/api/policies/{policy_id}")
def delete_policy(policy_id: int, db: Session = Depends(get_db)) -> dict:
    """Delete a policy with its learning assets and uploaded document.

    Its tests and cached lead guidance are cleaned up by the other services, which the gateway calls.
    """
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    # The policy's tests (assessment-engine) and the leads' cached guidance (roleplay-service) are cleaned
    # up by those services; the API gateway asks them after this succeeds.
    db.query(LearningAsset).filter(LearningAsset.policy_id == policy.id).delete(synchronize_session=False)
    document = db.get(UploadedFile, policy.file_id) if policy.file_id else None
    db.delete(policy)
    if document:
        try:
            Path(document.path).unlink(missing_ok=True)
        except Exception:
            pass
        db.delete(document)
    db.commit()
    return {"ok": True}


# ─── Assets (Videos) ──────────────────────────────────────────────────────────
@app.post("/api/assets/{asset_id}/approve")
def approve_asset(asset_id: int, db: Session = Depends(get_db)) -> dict:
    """Mark a learning asset as Approved."""
    asset = db.get(LearningAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    asset.status = "Approved"
    db.commit()
    return {"ok": True}


@app.delete("/api/assets/{asset_id}")
def delete_asset(asset_id: int, db: Session = Depends(get_db)) -> dict:
    """Delete a learning asset."""
    asset = db.get(LearningAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    db.delete(asset)
    db.commit()
    return {"ok": True}


@app.post("/api/assets/approve-bulk")
def approve_assets_bulk(payload: BulkApproveRequest, db: Session = Depends(get_db)) -> dict:
    """Approve the listed learning assets, or all of them when no ids are given."""
    query = db.query(LearningAsset)
    if payload.ids:
        query = query.filter(LearningAsset.id.in_(payload.ids))
    count = 0
    for asset in query.all():
        asset.status = "Approved"
        count += 1
    db.commit()
    return {"ok": True, "approved": count}


@app.post("/api/assets/{asset_id}/render-video")
def render_video(asset_id: int, db: Session = Depends(get_db)) -> dict:
    """Render a video asset's preview MP4 here in the monolith and save the result on the asset."""
    asset = db.get(LearningAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    package = package_from_body(asset.body)
    output, has_audio, total_duration = render_preview_video(asset.id, package)
    package["preview_video_url"] = f"/generated/{Path(output).name}"
    package["duration_seconds"] = total_duration
    package["render_status"] = "Preview Ready"
    package["audio_status"] = "Narration Ready" if has_audio else "No TTS voice available"
    asset.body = json.dumps(package, indent=2)
    db.commit()
    return {"preview_video_url": package["preview_video_url"], "audio_status": package["audio_status"]}


# ─── Assessments ──────────────────────────────────────────────────────────────
# Tests, attempts and proctoring moved to microservices/assessment_engine (behind the gateway).
# This service still reads those tables for bootstrap, phases, progress, leaderboard and reports.


@app.put("/api/admin/policies/{pid}/archive")
def archive_policy(pid: int, db: Session = Depends(get_db)):
    """Archive a policy, or unarchive it if it is already archived."""
    policy = db.get(Policy, pid)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.is_archived = 1 if not getattr(policy, "is_archived", 0) else 0
    db.commit()
    return {"ok": True, "is_archived": policy.is_archived}


@app.get("/api/question-bank")
def get_question_bank(policy_id: Optional[int] = None, channel: Optional[str] = None, db: Session = Depends(get_db)) -> dict:
    """Return the questions in the question-bank assets, optionally filtered by policy and channel."""
    query = db.query(LearningAsset).filter(LearningAsset.asset_type == "question_bank")
    if policy_id is not None:
        query = query.filter(LearningAsset.policy_id == policy_id)
    
    all_questions = []
    for asset in query.all():
        policy = db.query(Policy).filter(Policy.id == asset.policy_id).first()
        
        # Determine if the policy belongs to the requested channel
        if policy and channel:
            policy_channels = [c.strip() for c in (policy.channel or "").split(",")]
            if channel not in policy_channels:
                continue
                
        try:
            questions = json.loads(asset.body)
        except Exception:
            questions = []
            
        for q in questions:
            # If the policy does not explicitly permit this channel via policy.channel, 
            # fall back to checking the individual question's channel (for unassigned scenarios)
            if not policy and channel and q.get("channel") != channel:
                continue
            all_questions.append(q)
            
    return {"total": len(all_questions), "questions": all_questions}


@app.post("/api/question-bank/review")
def review_question_bank(payload: QuestionBankReviewRequest, db: Session = Depends(get_db)) -> dict:
    """Set the review status of questions in the question bank, by question id."""
    status_by_qid = {item.qid: item.review_status for item in payload.items}
    found = questions_by_qid(db, list(status_by_qid))
    touched = {}
    for qid, (asset, questions, question) in found.items():
        question["review_status"] = status_by_qid[qid]
        touched[asset.id] = (asset, questions)
    for asset, questions in touched.values():
        asset.body = json.dumps(questions, indent=2)
    db.commit()
    return {"ok": True, "updated": len(found)}


# ─── AI ───────────────────────────────────────────────────────────────────────
@app.post("/api/ai/generate-assets")
async def generate_assets(payload: GenerateRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    """Generate learning assets (questions and more) for a policy with the AI model."""
    policy = db.get(Policy, payload.policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    await generate_assets_for_policy(
        db, policy,
        mcq_count=payload.mcq_count,
        short_count=payload.short_count,
        scenario_count=payload.scenario_count,
        additional_prompt=payload.additional_prompt,
        background_tasks=background_tasks
    )
    db.commit()
    return {"ok": True}


@app.post("/api/ai/chat") #SAM
async def chat(payload: ChatRequest) -> dict:
    """Answer a learner's question as a sales training coach."""
    answer = await ai_service.complete(
        (
            "You are an expert Canara HSBC Life sales training coach. Answer the user's insurance questions concisely and clearly. "
            "Provide brief, actionable sales tips where relevant. Avoid overly long responses or rigid structures. "
            "Format your response cleanly using markdown (bullet points, bold text). Keep responses easy to read in a chat window."
        ),
        (
            f"Context: {payload.context or 'General sales training'}\n"
            f"Learner question: {payload.message}\n"
        ),
    )
    return {"response": answer, "ai_status": await ai_service.status()}


# Leads, the practice call, its scorecard and call voice moved to microservices/roleplay_service.
logger = logging.getLogger(__name__)

# ─── Progress ─────────────────────────────────────────────────────────────────
# Phases, progress summaries, reports and the leaderboard moved to microservices/analytics_service.
@app.post("/api/progress")
def update_progress(payload: ProgressUpdate, request: Request, db: Session = Depends(get_db)) -> dict:
    """Record that a learner viewed or finished an asset. Learners can only record their own."""
    if request.state.role != "admin":
        payload.user_id = request.state.user_id  # learners record only their own viewing
    existing = db.query(UserProgress).filter(
        UserProgress.user_id == payload.user_id,
        UserProgress.asset_id == payload.asset_id,
        UserProgress.progress_type == payload.progress_type,
    ).first()
    if not existing:
        db.add(UserProgress(user_id=payload.user_id, asset_id=payload.asset_id, progress_type=payload.progress_type))
        db.commit()
    return {"ok": True}


@app.post("/api/question-bank/delete-bulk")
def delete_questions_bulk(payload: BulkDeleteQuestionsRequest, db: Session = Depends(get_db)) -> dict:
    """Delete questions from every question bank, by question id."""
    target_qids = set(payload.qids)
    assets = db.query(LearningAsset).filter(LearningAsset.asset_type == "question_bank").all()
    count = 0
    for asset in assets:
        try:
            qs = json.loads(asset.body or "[]")
            original_len = len(qs)
            qs = [q for q in qs if q.get("qid") not in target_qids]
            if len(qs) != original_len:
                asset.body = json.dumps(qs, indent=2)
                count += (original_len - len(qs))
        except Exception:
            pass
    db.commit()
    return {"ok": True, "deleted": count}


@app.post("/api/learning/study-notes") #SAM
async def generate_study_notes(payload: StudyNotesRequest, db: Session = Depends(get_db)) -> dict:
    """Return study notes for a learning asset, generating them with the AI model the first time.

    Notes are cached on the asset, so later requests return at once.
    """
    asset = db.get(LearningAsset, payload.asset_id)
    policy = db.get(Policy, asset.policy_id) if asset and asset.policy_id else None
    title = payload.topic_title or (asset.title if asset else "Training topic")
    policy_title = payload.policy_title or (policy.title if policy else "Life insurance")
    target = policy.target_customer if policy else "General customer"
    script_text = ""
    if asset and asset.body:
        try:
            body_data = json.loads(asset.body)
            script_text = body_data.get("full_script", body_data.get("script", ""))
        except Exception:
            pass

    # If notes are already cached in DB, return them immediately
    if asset and asset.ai_notes:
        try:
            return {"notes": json.loads(asset.ai_notes), "topic": title}
        except Exception:
            pass # fallback to regenerating if corrupt

    fallback = {
        "key_features": [f"Core benefits of {title}", "Premium and coverage structure", "Nominee and claim support"],
        "objections": [
            {"objection": "Premium feels high", "rebuttal": "Compare cost to family protection need and affordability options."},
            {"objection": "I already have cover", "rebuttal": "Review whether existing cover matches current loans and dependents."},
            {"objection": "I will decide later", "rebuttal": "Protection need often grows with age; starting early improves affordability."},
        ],
        "quick_pitch": f"{policy_title} helps {target} secure protection with clear benefits.",
        "target_customer": target,
    }
    
    system_prompt = (
        "You are an elite Canara HSBC Life Insurance sales trainer in India. "
        "Create highly specific, uniform, and actionable study notes from the provided trainer script."
    )
    
    user_prompt = (
        f"Topic: '{title}'\nPolicy: '{policy_title}'\n"
        f"--- TRAINER SCRIPT ---\n{script_text[:6000]}\n----------------------\n\n"
        "Create concise, punchy study notes based ONLY on the trainer script above.\n"
        "CRITICAL REQUIREMENTS:\n"
        "- Maintain a strictly consistent tone and structure across all modules.\n"
        "- ALL currency units MUST be in Indian Rupees (₹).\n"
        "- Extract actual, specific details (premiums, ages, terms, exact feature names).\n"
        "Focus on key features, how to pitch it quickly, target audience, and 2-3 likely customer objections with compliant rebuttals.\n\n"
        "Return JSON strictly in this format:\n"
        "{\n"
        '  "key_features": ["bullet 1", "bullet 2", "bullet 3"],\n'
        '  "objections": [\n'
        '    {"objection": "Customer objection here", "rebuttal": "Your compliant rebuttal"}\n'
        '  ],\n'
        '  "quick_pitch": "1-2 sentence pitch",\n'
        '  "target_customer": "Detailed description of the ideal customer"\n'
        "}"
    )
    
    notes = await ai_service.complete_json(system_prompt, user_prompt, fallback)
    
    # Absolute robust structure enforcement
    if not isinstance(notes, dict):
        notes = fallback.copy()
    else:
        # Auto-correct any wrapped JSON hallucination
        if "key_features" not in notes:
            for k, v in list(notes.items()):
                if isinstance(v, dict) and "key_features" in v:
                    notes = v
                    break

        if "key_features" not in notes or not isinstance(notes.get("key_features"), list):
            notes["key_features"] = fallback["key_features"]
        if "objections" not in notes or not isinstance(notes.get("objections"), list):
            notes["objections"] = fallback["objections"]
        if "quick_pitch" not in notes or not isinstance(notes.get("quick_pitch"), str):
            notes["quick_pitch"] = fallback["quick_pitch"]
        if "target_customer" not in notes or not isinstance(notes.get("target_customer"), str):
            notes["target_customer"] = fallback["target_customer"]
            
    # Persist the generated notes back to the database
    if asset:
        asset.ai_notes = json.dumps(notes)
        db.commit()
            
    return {"notes": notes, "topic": title}


# ─── Reports ──────────────────────────────────────────────────────────────────
# ─── Internal helpers ─────────────────────────────────────────────────────────
def rename_old_tables() -> None:
    """Tables renamed for clarity, renamed in place before create_all (which would make empty new ones)."""
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        tables = {r[0] for r in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "documents" in tables and "uploaded_files" not in tables:  # clashed with pdf-service's documents
            conn.exec_driver_sql("ALTER TABLE documents RENAME TO uploaded_files")


def migrate_sqlite() -> None:
    """Add columns that older SQLite databases are missing. Does nothing on other databases."""
    if not settings.database_url.startswith("sqlite"):
        return
    try:
        with engine.begin() as conn:
            # learning_assets
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(learning_assets)").fetchall()}
            if "chapter" not in cols:
                conn.exec_driver_sql("ALTER TABLE learning_assets ADD COLUMN chapter VARCHAR(120) DEFAULT 'General'")
            if "ai_notes" not in cols:
                conn.exec_driver_sql("ALTER TABLE learning_assets ADD COLUMN ai_notes TEXT")

            # policies
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(policies)").fetchall()}
            if "channel" not in cols:
                conn.exec_driver_sql("ALTER TABLE policies ADD COLUMN channel VARCHAR(80) DEFAULT 'HSBC'")
            if "product_type" not in cols:
                conn.exec_driver_sql("ALTER TABLE policies ADD COLUMN product_type VARCHAR(80) DEFAULT 'Term Insurance'")

            # roleplay_scenarios: personas carry GST turnover, vehicle value and liabilities (not family/budget)
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(roleplay_scenarios)").fetchall()}
            for name in ("gst_value", "vehicle_value", "liabilities"):
                if cols and name not in cols:
                    conn.exec_driver_sql(f"ALTER TABLE roleplay_scenarios ADD COLUMN {name} INTEGER DEFAULT 0")
            for name in ("family_profile", "monthly_budget"):  # no longer used by the personas
                if name in cols:
                    conn.exec_driver_sql(f"ALTER TABLE roleplay_scenarios DROP COLUMN {name}")

            # naming standard: a list of learner ids is user_ids; the uploaded file is file_id
            for table, renames in (("policies", {"source_document_id": "file_id", "document_id": "file_id",
                                                 "assigned_to_users": "user_ids"}),
                                   ("learning_assets", {"assigned_to_users": "user_ids"})):
                cols = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
                for old, new in renames.items():
                    if old in cols and new not in cols:
                        conn.exec_driver_sql(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}")

            # roleplay_assignments: naming standard <entity>_id (assigned_by -> trainer_id)
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(roleplay_assignments)").fetchall()}
            if "assigned_by" in cols and "trainer_id" not in cols:
                conn.exec_driver_sql("ALTER TABLE roleplay_assignments RENAME COLUMN assigned_by TO trainer_id")

            # roleplay_evaluations: the grounded scorecard from roleplay-service
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(roleplay_evaluations)").fetchall()}
            if cols and "scorecard_json" not in cols:
                conn.exec_driver_sql("ALTER TABLE roleplay_evaluations ADD COLUMN scorecard_json TEXT")

    except Exception as e:
        print(f"Migration note: {e}")


@app.post("/api/questions/generate") #SAM
async def generate_question(payload: QuestionGenerateRequest, db: Session = Depends(get_db)) -> dict:
    """Have the AI model write one MCQ or scenario question for a policy (or general topics)."""
    policy = None
    if payload.policy_id > 0:
        policy = db.get(Policy, payload.policy_id)
        if not policy:
            raise HTTPException(status_code=404, detail="Policy not found")
        
    ai_prompt = (
        f"Generate a single {'Multiple Choice Question' if payload.question_type == 'MCQ' else 'Scenario-based open-ended question'} "
        f"{f'for the policy {policy.title}' if policy else 'about general sales and product concepts'}.\n\n"
        f"Requirement: {payload.prompt}\n\n"
        f"Return ONLY a JSON object representing the question.\n"
    )
    if payload.question_type == "MCQ":
        ai_prompt += "Keys: type ('MCQ'), prompt (string), options (list of 4 strings), answer (string matching one option), topic (string), marks (int, default 1)."
    else:
        ai_prompt += "Keys: type ('Scenario'), prompt (string), ideal_answer (string), rubric (list of 3-5 keywords/phrases), topic (string), marks (int, default 2)."
        
    q_data = await ai_service.try_complete_json("You are an expert instructional designer.", ai_prompt)
    if not isinstance(q_data, dict) or not q_data.get("prompt"):
        raise HTTPException(status_code=503, detail="The AI service is unavailable right now. You can still type the question manually.")
    return {"ok": True, "question": q_data}

@app.post("/api/questions/add")
def add_question(payload: QuestionAddRequest, db: Session = Depends(get_db)) -> dict:
    """Add a question to a policy's question bank, creating the bank if needed."""
    pid = payload.policy_id if payload.policy_id > 0 else None
    
    asset = db.query(LearningAsset).filter(
        LearningAsset.asset_type == "question_bank",
        LearningAsset.policy_id == pid
    ).first()
    
    if not asset:
        asset = LearningAsset(
            policy_id=pid,
            chapter="Question Bank",
            title=f"General Question Bank",
            asset_type="question_bank",
            body="[]",
            status="Active"
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        
    questions, _ = load_question_bank(asset)
    new_q = payload.question
    new_q["channel"] = payload.channel
    new_q["policy_id"] = pid
    
    policy = db.get(Policy, pid) if pid else None
    new_q["policy_title"] = policy.title if policy else "General"
    
    new_q["review_status"] = new_q.get("review_status") or "Approved"
    new_q["qid"] = next_question_id(asset, questions)
    
    questions.append(new_q)
    asset.body = json.dumps(questions, indent=2)
    db.commit()
    
    return {"ok": True, "qid": new_q["qid"]}

