import json
import logging
from typing import Optional
from pathlib import Path
from datetime import datetime
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from .ai import ai_service
from .auth import auth_middleware, create_token
from .config import ROOT_DIR, get_settings
from .database import Base, engine, get_db, SessionLocal
from .models import Assessment, Attempt, Document, Lead, LearningAsset, Policy, User, UserProgress, SalesChannel, Team
from .schemas import (
    BulkApproveRequest, BulkDeleteQuestionsRequest, ChatRequest,
    GenerateRequest, ProductCreate,
    UserCreate, UserOut, LoginRequest, StudyNotesRequest, ProgressUpdate,
    QuestionBankReviewRequest, QuestionBankReviewItem, QuestionGenerateRequest, QuestionAddRequest,
)
from .services import (
    backfill_question_ids, generate_assets_for_policy, hash_password, ingest_policy_pdf,
    load_question_bank, next_question_id, questions_by_qid,
    policy_source_file, seed_database, utc_iso, video_file_missing,
)
from .video import package_from_body, render_preview_video
from .ext_routes import router as ext_router
from .content_routes import router as content_router
from .report_routes import router as report_router
from .internal_routes import router as internal_router

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.include_router(ext_router)
app.include_router(content_router)
app.include_router(report_router)
app.include_router(internal_router)


ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT_DIR / "frontend"

# Auth runs inside CORS so that 401/403 responses still carry CORS headers
app.middleware("http")(auth_middleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # auth uses a Bearer header, not cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount generated media directory
app.mount("/generated", StaticFiles(directory=str(settings.generated_dir)), name="generated")

ALL_CHANNELS = ["HSBC", "Canara", "Direct Distribution", "Agency"]


def row_dict(row) -> dict:
    data = {column.name: getattr(row, column.name) for column in row.__table__.columns}
    data.pop("password_hash", None)
    for key, value in data.items():
        if isinstance(value, datetime):
            data[key] = utc_iso(value)
    if row.__class__.__name__ == "User":
        data["team_ids"] = [t.id for t in getattr(row, "teams", [])]
    return data


def asset_dict(asset: LearningAsset) -> dict:
    data = row_dict(asset)
    if asset.asset_type == "video_package":
        data["video_missing"] = video_file_missing(asset)
    return data


def ensure_database() -> None:
    Base.metadata.create_all(bind=engine)
    migrate_sqlite()
    db = SessionLocal()
    try:
        seed_database(db)
        clear_demo_content_if_needed(db)
        backfill_question_ids(db)
    finally:
        db.close()


@app.on_event("startup")
def startup() -> None:
    ensure_database()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "model": settings.ollama_model, "database": "connected"}


@app.get("/api/ai/status")
async def ai_status() -> dict:
    return await ai_service.status()


# ─── Auth ─────────────────────────────────────────────────────────────────────
@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    from sqlalchemy import func
    user = db.query(User).filter(func.lower(User.email) == payload.email.lower().strip(), User.active == 1).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or enrollment ID")
    if payload.enrollment_id and user.enrollment_id and payload.enrollment_id.strip().upper() != user.enrollment_id.strip().upper():
        raise HTTPException(status_code=401, detail="Invalid email or enrollment ID")
    if payload.password and user.password_hash != hash_password(payload.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not payload.enrollment_id and not payload.password:
        raise HTTPException(status_code=401, detail="Provide enrollment ID or password")
    return {"token": create_token(user), "user": row_dict(user)}


@app.get("/api/auth/me")
def whoami(request: Request, db: Session = Depends(get_db)) -> dict:
    """The caller's identity; the API gateway uses it to check tokens before routing to services."""
    user = db.get(User, request.state.user_id)
    return {"id": user.id, "name": user.name, "role": user.role, "channel": user.channel, "active": user.active}


# ─── Bootstrap ────────────────────────────────────────────────────────────────
@app.get("/api/bootstrap")
def bootstrap(db: Session = Depends(get_db)) -> dict:
    assessments = [row_dict(item) for item in db.query(Assessment).all()]
    for a in assessments:
        try:
            questions = json.loads(a.get("questions_json") or "[]")
        except Exception:
            questions = []
        
        a["question_count"] = len(questions)
        
        # Determine mixed policies
        policy_ids = set()
        for q in questions:
            if q.get("policy_id"):
                policy_ids.add(q["policy_id"])
        
        if len(policy_ids) > 1:
            names = []
            for pid in policy_ids:
                p = db.get(Policy, pid)
                if p: names.append(p.title)
            a["policy_names"] = ", ".join(names) if names else "Multiple Policies"
        elif a.get("policy_id"):
            p = db.get(Policy, a["policy_id"])
            a["policy_names"] = p.title if p else "—"
        else:
            a["policy_names"] = "—"
            
        a.pop("questions_json", None)

    db_channels = db.query(SalesChannel).all()
    if not db_channels:
        default_channels = ["HSBC", "Canara", "Direct Distribution", "Agency"]
        for c in default_channels:
            db.add(SalesChannel(name=c))
        db.commit()
        db_channels = db.query(SalesChannel).all()

    return {
        "users": [row_dict(item) for item in db.query(User).all()],
        "documents": [row_dict(item) for item in db.query(Document).order_by(Document.id.desc()).all()],
        "policies": [row_dict(item) for item in db.query(Policy).all()],
        "assets": [asset_dict(item) for item in db.query(LearningAsset).order_by(LearningAsset.id.desc()).all()],
        "assessments": assessments,
        "attempts": [row_dict(item) for item in db.query(Attempt).order_by(Attempt.id.desc()).all()],
        "leads": [row_dict(item) for item in db.query(Lead).order_by(Lead.id.desc()).limit(5000).all()],
        "lead_admin": lead_admin_rows(db),
        "user_progress": [row_dict(item) for item in db.query(UserProgress).all()],
        "channels": [c.name for c in db_channels],
        "teams": [row_dict(item) for item in db.query(Team).all()],
    }


# ─── Users ────────────────────────────────────────────────────────────────────
@app.get("/api/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)) -> list[User]:
    return db.query(User).order_by(User.id.desc()).all()


@app.post("/api/users", response_model=UserOut)
def create_user(payload: UserCreate, db: Session = Depends(get_db)) -> User:
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already exists")
    data = payload.model_dump()
    password = data.pop("password")
    user = User(**data, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.put("/api/users/{user_id}")
def update_user(user_id: int, payload: dict, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    for field in ("name", "branch", "role", "channel", "enrollment_id"):
        if field in payload:
            setattr(user, field, payload[field])
    if "email" in payload and payload["email"] != user.email:
        existing = db.query(User).filter(User.email == payload["email"]).first()
        if existing:
            raise HTTPException(status_code=400, detail="Email already exists")
        user.email = payload["email"]
    if "password" in payload and payload["password"]:
        user.password_hash = hash_password(payload["password"])
    db.commit()
    return row_dict(user)


@app.delete("/api/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.active = 0
    db.commit()
    return {"ok": True}


@app.post("/api/users/{user_id}/activate")
def activate_user(user_id: int, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.active = 1
    db.commit()
    return {"ok": True}


# ─── Documents & Policies ─────────────────────────────────────────────────────
@app.post("/api/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    content_name: str = Form(""),
    category: str = Form("Product Training"),
    channel: str = Form("HSBC"),
    product_type: str = Form("Term Insurance"),
    voice: str = Form("default"),
    auto_generate: bool = Form(True),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db)
) -> dict:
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
    target_path, doc = policy_source_file(db, policy_id)
    return FileResponse(str(target_path), media_type="application/pdf", filename=doc.filename)

@app.post("/api/policies/{policy_id}/approve")
def approve_policy(policy_id: int, db: Session = Depends(get_db)) -> dict:
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.approval_status = "Approved"
    
    db.commit()
    return {"ok": True}


@app.put("/api/policies/{policy_id}")
def update_policy(policy_id: int, payload: dict, db: Session = Depends(get_db)) -> dict:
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
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    # The policy's tests (assessment-engine) and the leads' cached guidance (roleplay-service) are cleaned
    # up by those services; the API gateway asks them after this succeeds.
    db.query(LearningAsset).filter(LearningAsset.policy_id == policy.id).delete(synchronize_session=False)
    document = db.get(Document, policy.source_document_id) if policy.source_document_id else None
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
    asset = db.get(LearningAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    asset.status = "Approved"
    db.commit()
    return {"ok": True}


@app.delete("/api/assets/{asset_id}")
def delete_asset(asset_id: int, db: Session = Depends(get_db)) -> dict:
    asset = db.get(LearningAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    db.delete(asset)
    db.commit()
    return {"ok": True}


@app.post("/api/assets/approve-bulk")
def approve_assets_bulk(payload: BulkApproveRequest, db: Session = Depends(get_db)) -> dict:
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
    policy = db.get(Policy, pid)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.is_archived = 1 if not getattr(policy, "is_archived", 0) else 0
    db.commit()
    return {"ok": True, "is_archived": policy.is_archived}


@app.get("/api/question-bank")
def get_question_bank(policy_id: Optional[int] = None, channel: Optional[str] = None, db: Session = Depends(get_db)) -> dict:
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


@app.post("/api/ai/chat")
async def chat(payload: ChatRequest) -> dict:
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
@app.get("/api/users/{user_id}/progress")
def get_user_progress(user_id: int, db: Session = Depends(get_db)) -> dict:
    watched = db.query(UserProgress).filter(UserProgress.user_id == user_id, UserProgress.progress_type == "video_watched").all()
    attempts = db.query(Attempt).filter(Attempt.user_id == user_id).order_by(Attempt.id.desc()).all()
    return {
        "watched_asset_ids": [item.asset_id for item in watched if item.asset_id],
        "attempts": [row_dict(item) for item in attempts],
    }


@app.post("/api/progress")
def update_progress(payload: ProgressUpdate, db: Session = Depends(get_db)) -> dict:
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


@app.get("/api/users/{user_id}/phases")
def get_phase_status(user_id: int, channel: str = "HSBC", db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    assigned_channel = user.channel or user.branch or channel
    channel_policy_ids = [
        policy.id for policy in db.query(Policy).all()
        if assigned_channel in [c.strip() for c in (policy.channel or "HSBC").split(",")]
    ]
    if channel_policy_ids:
        approved_assets = db.query(LearningAsset).filter(
            LearningAsset.status == "Approved",
            LearningAsset.asset_type == "video_package",
            LearningAsset.policy_id.in_(channel_policy_ids)
        ).all()
    else:
        approved_assets = []
    watched_ids = {
        item.asset_id for item in db.query(UserProgress).filter(
            UserProgress.user_id == user_id,
            UserProgress.progress_type == "video_watched",
        ).all()
    }
    # Videos without a playable file cannot be watched, so they do not count
    approved_assets = [a for a in approved_assets if not video_file_missing(a)]
    total_videos = len(approved_assets)
    watched_count = len([a for a in approved_assets if a.id in watched_ids])
    phase1_complete = total_videos == 0 or watched_count >= total_videos
    best_score = 0.0
    passed = False
    pass_marks = {a.id: (a.pass_percent or 70) for a in db.query(Assessment).all()}
    for attempt in db.query(Attempt).filter(Attempt.user_id == user_id, Attempt.attempt_type == "assessment").all():
        if attempt.score_percent >= pass_marks.get(attempt.assessment_id, 70):
            passed = True
        best_score = max(best_score, attempt.score_percent or 0)
    progress_pct = round((watched_count / max(1, total_videos)) * 70 + (30 if passed else min(30, best_score * 0.3)), 1)
    return {
        "phase1": {"unlocked": True, "complete": phase1_complete, "watched": watched_count, "total": total_videos},
        "phase2": {"unlocked": phase1_complete, "complete": passed, "best_score": best_score},
        "phase3": {"unlocked": passed, "complete": False},
        "overall_progress": progress_pct,
        "channel": assigned_channel,
    }


@app.post("/api/learning/study-notes")
async def generate_study_notes(payload: StudyNotesRequest, db: Session = Depends(get_db)) -> dict:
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
@app.get("/api/reports/leaderboard")
def get_leaderboard(db: Session = Depends(get_db)) -> dict:
    users = db.query(User).filter(User.role == "sales", User.active == 1).all()
    attempts = db.query(Attempt).filter(Attempt.attempt_type == "assessment").all()
    rows = []
    for user in users:
        user_attempts = [a for a in attempts if a.user_id == user.id]
        if not user_attempts:
            best_score, avg_score = 0.0, 0.0
        else:
            best_score = max(a.score_percent or 0 for a in user_attempts)
            avg_score = round(sum(a.score_percent or 0 for a in user_attempts) / len(user_attempts), 1)
        rows.append({
            "user_id": user.id,
            "name": user.name,
            "channel": user.channel,
            "branch": user.branch,
            "attempts": len(user_attempts),
            "best_score": best_score,
            "avg_score": avg_score,
            "passed": any((a.score_percent or 0) >= 70 for a in user_attempts),
        })
    rows.sort(key=lambda r: r["best_score"], reverse=True)
    return {"leaderboard": rows}


@app.get("/api/policies/channels")
def get_channels(db: Session = Depends(get_db)):
    db_channels = db.query(SalesChannel).all()
    return {"channels": [c.name for c in db_channels]}

@app.post("/api/channels")
def add_channel(payload: dict, db: Session = Depends(get_db)):
    name = payload.get("name", "").strip()
    if name:
        exists = db.query(SalesChannel).filter(SalesChannel.name == name).first()
        if not exists:
            db.add(SalesChannel(name=name))
            db.commit()
    return {"success": True}

@app.delete("/api/channels/{name}")
def delete_channel(name: str, db: Session = Depends(get_db)):
    ch = db.query(SalesChannel).filter(SalesChannel.name == name).first()
    if ch:
        db.delete(ch)
        db.commit()
    return {"success": True}


# ─── Internal helpers ─────────────────────────────────────────────────────────
def lead_admin_rows(db: Session) -> list[dict]:
    leads = db.query(Lead).all()
    attempts = db.query(Attempt).filter(Attempt.attempt_type == "lead_practice").all()
    users = {user.id: user for user in db.query(User).all()}
    by_lead: dict[str, list[Attempt]] = {}
    for attempt in attempts:
        try:
            answers = json.loads(attempt.answers_json)
        except json.JSONDecodeError:
            answers = {}
        for lead_id in answers:
            by_lead.setdefault(str(lead_id), []).append(attempt)
    rows = []
    for lead in leads:
        lead_attempts = by_lead.get(str(lead.id), [])
        top = max(lead_attempts, key=lambda item: item.score_percent, default=None)
        rows.append({
            **row_dict(lead),
            "attempt_count": len(lead_attempts),
            "top_scorer": users.get(top.user_id).name if top and users.get(top.user_id) else None,
            "top_score": top.score_percent if top else None,
        })
    return rows


def clear_demo_content_if_needed(db: Session) -> None:
    if db.query(Document).count() > 0:
        return
    demo_titles = {"iSelect Smart360 Term Plan", "Guaranteed Savings Plan"}
    demo_policies = db.query(Policy).filter(Policy.title.in_(demo_titles)).all()
    if not demo_policies:
        return
    demo_policy_ids = [policy.id for policy in demo_policies]
    db.query(LearningAsset).filter(LearningAsset.policy_id.in_(demo_policy_ids)).delete(synchronize_session=False)
    db.query(Assessment).filter(Assessment.title.in_(["Assessment 1", "Assessment 2", "Final Assessment"])).delete(synchronize_session=False)
    for policy in demo_policies:
        db.delete(policy)
    db.commit()


def migrate_sqlite() -> None:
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

            # assessments
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(assessments)").fetchall()}
            assessment_additions = {
                "policy_id": "INTEGER",
                "test_type": "VARCHAR(40) DEFAULT 'test'",
                "test_number": "INTEGER DEFAULT 1",
                "duration_minutes": "INTEGER DEFAULT 60",
                "is_locked": "INTEGER DEFAULT 1",
                "order": "INTEGER DEFAULT 1",
                "channel": "VARCHAR(80) DEFAULT 'HSBC'",
                "active_window_start": "DATETIME",
                "active_window_end": "DATETIME",
                "assigned_to_users": "TEXT",
                "pass_percent": "FLOAT DEFAULT 70",
            }
            for name, definition in assessment_additions.items():
                if name not in cols:
                    conn.exec_driver_sql(f"ALTER TABLE assessments ADD COLUMN {name} {definition}")

            # attempts
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(attempts)").fetchall()}
            if "duration_seconds" not in cols:
                conn.exec_driver_sql("ALTER TABLE attempts ADD COLUMN duration_seconds INTEGER")

            # policies
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(policies)").fetchall()}
            if "channel" not in cols:
                conn.exec_driver_sql("ALTER TABLE policies ADD COLUMN channel VARCHAR(80) DEFAULT 'HSBC'")
            if "product_type" not in cols:
                conn.exec_driver_sql("ALTER TABLE policies ADD COLUMN product_type VARCHAR(80) DEFAULT 'Term Insurance'")

            # leads
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(leads)").fetchall()}
            lead_additions = {
                "vehicle_profile": "VARCHAR(160) DEFAULT 'Unknown'",
                "asset_signal": "VARCHAR(160) DEFAULT 'Unknown'",
                "lead_source": "VARCHAR(160) DEFAULT 'Unknown'",
                "digital_signal": "VARCHAR(160) DEFAULT 'Unknown'",
                "confidence_level": "VARCHAR(60) DEFAULT 'Medium'",
                "inferred_need": "VARCHAR(180) DEFAULT 'Protection discussion'",
                "epfo_status": "VARCHAR(80) DEFAULT 'Unknown'",
                "gst_registration": "VARCHAR(80) DEFAULT 'No'",
                "vahan_no": "VARCHAR(40) DEFAULT ''",
                "tier": "VARCHAR(20) DEFAULT 'Medium'",
            }
            for name, definition in lead_additions.items():
                if name not in cols:
                    conn.exec_driver_sql(f"ALTER TABLE leads ADD COLUMN {name} {definition}")

            # users
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(users)").fetchall()}
            user_additions = {
                "enrollment_id": "VARCHAR(40) DEFAULT ''",
                "channel": "VARCHAR(80) DEFAULT 'HSBC'",
            }
            for name, definition in user_additions.items():
                if name not in cols:
                    conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {name} {definition}")

    except Exception as e:
        print(f"Migration note: {e}")


@app.post("/api/questions/generate")
async def generate_question(payload: QuestionGenerateRequest, db: Session = Depends(get_db)) -> dict:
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


# ─── Frontend (static SPA) ────────────────────────────────────────────────────
# Mounted last so every /api route above takes precedence.
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
