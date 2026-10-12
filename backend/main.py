import json
import base64
import re
import subprocess
import tempfile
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
from .roleplay import fallback_customer_reply, heuristic_call_scores
from .config import get_settings
from .database import Base, engine, get_db, SessionLocal
from .models import Assessment, Attempt, Document, Lead, LearningAsset, Policy, User, UserProgress, SalesChannel, Team
from .schemas import (
    AssessmentSubmit, AssessmentWindowUpdate, BulkApproveRequest, BulkDeleteQuestionsRequest, ChatRequest,
    GenerateRequest, LeadPracticeSubmit, ProductCreate, QuestionReviewItem,
    QuestionReviewRequest, UserCreate, UserOut, LoginRequest, StudyNotesRequest, ProgressUpdate,
    TestComposeRequest, QuestionBankReviewRequest, QuestionBankReviewItem, QuestionGenerateRequest, QuestionAddRequest, LeadAssignRequest,
    RoleplayChatRequest, RoleplayEvaluateRequest, TTSRequest, AssessmentAssignRequest
)
from .services import (
    assessment_questions_for_user, backfill_question_ids, generate_assets_for_policy, is_answer_wrong, hash_password, ingest_policy_pdf, json_id_list,
    load_question_bank, next_question_id, questions_by_qid, random_leads, resolve_target_user_ids,
    score_answers, seed_database, to_utc_naive, utc_iso, video_file_missing,
)
from .video import package_from_body, render_preview_video
from .ext_routes import router as ext_router
from .content_routes import router as content_router
from .report_routes import router as report_router
from .roleplay_routes import router as roleplay_router
from .roleplay_engine import seed_scenarios

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.include_router(ext_router)
app.include_router(content_router)
app.include_router(report_router)
app.include_router(roleplay_router)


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
        seed_scenarios(db)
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
@app.get("/api/documents")
def list_documents(db: Session = Depends(get_db)) -> list[dict]:
    docs = db.query(Document).order_by(Document.id.desc()).all()
    results = []
    for d in docs:
        row = row_dict(d)
        policy = db.query(Policy).filter(Policy.source_document_id == d.id).first()
        row["policy_id"] = policy.id if policy else None
        row["policy_title"] = policy.title if policy else None
        row["channel"] = policy.channel if policy else "HSBC"
        results.append(row)
    return results


@app.get("/api/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)) -> dict:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    row = row_dict(doc)
    policy = db.query(Policy).filter(Policy.source_document_id == doc.id).first()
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
    policy = db.get(Policy, policy_id)
    if not policy or not policy.source_document_id:
        raise HTTPException(status_code=404, detail="PDF not found")
    doc = db.get(Document, policy.source_document_id)
    if not doc or not Path(doc.path).exists():
        raise HTTPException(status_code=404, detail="PDF not found on disk")
    return FileResponse(doc.path, media_type="application/pdf", filename=doc.filename)

@app.post("/api/policies/{policy_id}/approve")
def approve_policy(policy_id: int, db: Session = Depends(get_db)) -> dict:
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.approval_status = "Approved"
    
    # Clear AI guidance for all leads so they get freshly generated with the new policy
    db.query(Lead).update({Lead.ai_guidance: None})
    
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
        
    # Clear AI guidance for all leads so they get freshly generated with the updated policy
    db.query(Lead).update({Lead.ai_guidance: None})
    
    db.commit()
    return row_dict(policy)



@app.delete("/api/policies/{policy_id}")
def delete_policy(policy_id: int, db: Session = Depends(get_db)) -> dict:
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    assessment_ids = [a.id for a in db.query(Assessment).filter(Assessment.policy_id == policy.id).all()]
    if assessment_ids:
        db.query(Attempt).filter(Attempt.assessment_id.in_(assessment_ids)).delete(synchronize_session=False)
    db.query(Assessment).filter(Assessment.policy_id == policy.id).delete(synchronize_session=False)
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
@app.post("/api/assessments/{assessment_id}/approve")
def approve_assessment(assessment_id: int, db: Session = Depends(get_db)) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    assessment.status = "Approved"
    db.commit()
    return {"ok": True}
@app.delete("/api/assessments/{assessment_id}")
def delete_assessment(assessment_id: int, db: Session = Depends(get_db)) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    db.delete(assessment)
    db.commit()
    return {"ok": True}


@app.post("/api/assessments/approve-bulk")
def approve_assessments_bulk(payload: BulkApproveRequest, db: Session = Depends(get_db)) -> dict:
    query = db.query(Assessment)
    if payload.ids:
        query = query.filter(Assessment.id.in_(payload.ids))
    count = 0
    for assessment in query.all():
        assessment.status = "Approved"
        count += 1
    db.commit()
    return {"ok": True, "approved": count}


@app.put("/api/assessments/{assessment_id}/window")
def update_assessment_window(assessment_id: int, payload: AssessmentWindowUpdate, db: Session = Depends(get_db)) -> dict:
    """Update assessment active window (availability dates and duration)."""
    assessment = db.get(Assessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    # Explicit nulls clear the window; omitted fields leave it unchanged
    if "active_window_start" in payload.model_fields_set:
        assessment.active_window_start = to_utc_naive(payload.active_window_start)
    if "active_window_end" in payload.model_fields_set:
        assessment.active_window_end = to_utc_naive(payload.active_window_end)
    if payload.duration_minutes is not None:
        assessment.duration_minutes = payload.duration_minutes
    if payload.channel is not None:
        assessment.channel = payload.channel
    if payload.status is not None:
        assessment.status = payload.status
    if payload.title:
        assessment.title = payload.title
    if payload.pass_percent is not None:
        assessment.pass_percent = max(1.0, min(100.0, payload.pass_percent))
    if payload.is_locked is not None:
        assessment.is_locked = 1 if payload.is_locked else 0
    db.commit()
    return row_dict(assessment)


@app.get("/api/assessments/{assessment_id}/questions")
def get_assessment_questions(assessment_id: int, request: Request, user_id: int = 0, db: Session = Depends(get_db)) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    if assessment.is_locked and getattr(request.state, "role", "admin") != "admin":
        raise HTTPException(status_code=403, detail="This assessment is locked by your administrator")
    questions = assessment_questions_for_user(assessment, user_id)

    questions = [normalize_question(q, idx, assessment) for idx, q in enumerate(questions)]
    return {"assessment_id": assessment_id, "title": assessment.title, "question_count": len(questions), "questions": questions}


@app.put("/api/admin/policies/{pid}/archive")
def archive_policy(pid: int, db: Session = Depends(get_db)):
    policy = db.get(Policy, pid)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.is_archived = 1 if not getattr(policy, "is_archived", 0) else 0
    db.commit()
    return {"ok": True, "is_archived": policy.is_archived}


@app.get("/api/questions")
def get_all_questions(db: Session = Depends(get_db)) -> dict:
    assessments = db.query(Assessment).all()
    all_questions = []
    for a in assessments:
        try:
            questions = json.loads(a.questions_json)
        except Exception:
            questions = []
        for idx, q in enumerate(questions):
            all_questions.append(normalize_question(q, idx, a))
    return {"total": len(all_questions), "questions": all_questions}


@app.post("/api/questions/review")
def review_questions(payload: QuestionReviewRequest, db: Session = Depends(get_db)) -> dict:
    grouped: dict[int, list[QuestionReviewItem]] = {}
    for item in payload.items:
        grouped.setdefault(item.assessment_id, []).append(item)
    updated = 0
    for assessment_id, items in grouped.items():
        assessment = db.get(Assessment, assessment_id)
        if not assessment:
            continue
        questions = json.loads(assessment.questions_json)
        for item in items:
            if 0 <= item.question_index < len(questions):
                questions[item.question_index]["review_status"] = item.review_status
                updated += 1
        assessment.questions_json = json.dumps(questions, indent=2)
        db.add(assessment)
    db.commit()
    return {"ok": True, "updated": updated}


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


def _assign_assessment(db: Session, assessment: Assessment, channel: str | None, team_id: int | None,
                       user_ids: list[int], replace: bool = True) -> None:
    """Point a test at a whole channel, or at specific learners (channel 'Global')."""
    targeted = team_id or user_ids
    if channel and not targeted:
        assessment.channel = channel
        assessment.assigned_to_users = None
        return
    ids = resolve_target_user_ids(db, team_id=team_id, user_ids=user_ids)
    if not ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    if not replace:
        ids = list(dict.fromkeys(json_id_list(assessment.assigned_to_users) + ids))
    assessment.channel = "Global"
    assessment.assigned_to_users = json.dumps(ids)


@app.post("/api/tests/compose")
def compose_test(payload: TestComposeRequest, db: Session = Depends(get_db)) -> dict:
    if not payload.qids:
        raise HTTPException(status_code=400, detail="Select at least one question")
    found = questions_by_qid(db, payload.qids)
    missing = [qid for qid in payload.qids if qid not in found]
    if missing:
        raise HTTPException(status_code=404, detail=f"Questions not found: {', '.join(missing[:5])}")
    selected_questions = [dict(found[qid][2]) for qid in payload.qids]

    if payload.is_dynamic:
        total_marks = (payload.mcq_count * 1) + (payload.scenario_count * 2)
        q_json = json.dumps({
            "is_dynamic": True,
            "mcq_count": payload.mcq_count,
            "scenario_count": payload.scenario_count,
            "pool": selected_questions
        }, indent=2)
    else:
        total_marks = sum(q.get("marks", 1) for q in selected_questions)
        q_json = json.dumps(selected_questions, indent=2)

    policy_id = payload.policy_id or found[payload.qids[0]][0].policy_id
    assessment = Assessment(
        policy_id=policy_id,
        title=payload.title,
        test_type="test",
        test_number=1,
        phase=2,
        channel=payload.channel or "HSBC",
        max_marks=payload.max_marks or total_marks,
        pass_percent=payload.pass_percent,
        duration_minutes=payload.duration_minutes,
        questions_json=q_json,
        order=1,
        is_locked=payload.is_locked,
        active_window_start=to_utc_naive(payload.active_window_start),
        active_window_end=to_utc_naive(payload.active_window_end),
        status="Approved"
    )

    explicit_users = list(payload.assigned_users or []) + list(payload.target_users or [])
    if payload.team_id or explicit_users:
        _assign_assessment(db, assessment, None, payload.team_id, explicit_users)
    elif payload.channel and payload.channel not in ("Global", "All"):
        _assign_assessment(db, assessment, payload.channel, None, [])
    else:
        assessment.channel = "All"

    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return row_dict(assessment)


@app.put("/api/assessments/{assessment_id}/assign")
def assign_assessment(assessment_id: int, payload: AssessmentAssignRequest, db: Session = Depends(get_db)) -> dict:
    assessment = db.get(Assessment, assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    if not (payload.channel or payload.team_id or payload.user_ids):
        raise HTTPException(status_code=400, detail="Choose a channel, team or learners")
    _assign_assessment(db, assessment, payload.channel, payload.team_id, payload.user_ids, payload.replace)
    db.commit()
    return row_dict(assessment)



# ─── Assessments (learner) ────────────────────────────────────────────────────
@app.post("/api/assessments/submit")
async def submit_assessment(payload: AssessmentSubmit, db: Session = Depends(get_db)) -> dict:
    assessment = db.get(Assessment, payload.assessment_id)
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")

    if assessment.is_locked:
        raise HTTPException(status_code=403, detail="This assessment is locked by your administrator")
    pass_mark = assessment.pass_percent or 70

    # Check active window
    now = datetime.utcnow()
    if assessment.active_window_start and now < assessment.active_window_start:
        raise HTTPException(status_code=403, detail="Assessment not yet available")
    if assessment.active_window_end and now > assessment.active_window_end:
        raise HTTPException(status_code=403, detail="Assessment window has closed")

    questions = assessment_questions_for_user(assessment, payload.user_id)
    percent, weak_topics_all = score_answers(questions, payload.answers)
    earned = round((percent / 100) * assessment.max_marks, 2)
    strong_topics_all = [q.get("topic") for q in questions if q.get("topic") and q.get("topic") not in weak_topics_all]
    
    # Remove duplicates while preserving order
    weak_topics = list(dict.fromkeys(weak_topics_all))[:5]
    strong_topics = list(dict.fromkeys(strong_topics_all))[:3]

    summary_data = {
        "score_percent": percent,
        "earned_marks": earned,
        "status": "Pass" if percent >= pass_mark else "Fail",
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "recommendations": [],
        "summary": "",
        "coaching_points": "",
        "empathy_score": None,
        "persuasion_score": None,
        "language_score": None,
    }

    text_answers = []
    for idx, q in enumerate(questions):
        if q.get("question_type") != "MCQ" and q.get("type") != "MCQ":
            ans = payload.answers.get(str(idx), "")
            text_answers.append(f"Q: {q.get('prompt', 'Question')}\nA: {ans}")
    text_answers_str = "\n\n".join(text_answers) if text_answers else ""

    feedback_json: dict = {}
    if len(text_answers_str.strip()) > 15:
        feedback_json = await ai_service.complete_json(
            "You are an empathetic, practical sales assessment coach for Indian life insurance training.",
            (
                f"The learner scored {percent}% on an assessment for policy {assessment.policy_id}. "
                f"Weak topics: {weak_topics}. Strong topics: {strong_topics}.\n\n"
                f"Text-based answers provided by the learner:\n{text_answers_str}\n\n"
                "Based STRICTLY on these text-based answers, evaluate the soft skills. If the answers are very short, say 'idk', or lack effort, score them very low (0-20).\n"
                "Provide a JSON object with empathy_score (0-100), persuasion_score (0-100), language_score (0-100), "
                "weak_topics (list), strong_topics (list), coaching_points (string), next_steps (list of strings), "
                "summary (2 sentence string), and recommended_revision_videos (list of objects with keys 'title' and 'chapter')."
            ),
            summary_data,
        )
        attempt_feedback = json.dumps(feedback_json, indent=2) if isinstance(feedback_json, dict) else str(feedback_json)
        emp_score = feedback_json.get("empathy_score")
        pers_score = feedback_json.get("persuasion_score")
        if "summary" in feedback_json: summary_data["summary"] = feedback_json["summary"]
        if "coaching_points" in feedback_json: summary_data["coaching_points"] = feedback_json["coaching_points"]
        if "recommendations" in feedback_json: summary_data["recommendations"] = feedback_json["recommendations"]
        if "weak_topics" in feedback_json: summary_data["weak_topics"] = feedback_json["weak_topics"]
        if "strong_topics" in feedback_json: summary_data["strong_topics"] = feedback_json["strong_topics"]
    else:
        if text_answers:
            attempt_feedback = "Your responses were empty or too short. AI grading requires detailed answers to assess soft skills."
            emp_score = 0
            pers_score = 0
            summary_data["empathy_score"] = 0
            summary_data["persuasion_score"] = 0
            summary_data["language_score"] = 0
            summary_data["summary"] = "Your responses were empty or too short. AI grading requires detailed answers."
            summary_data["coaching_points"] = "You must provide comprehensive answers to the scenario questions to receive soft-skill feedback."
            summary_data["recommendations"] = ["Complete all scenario questions thoroughly.", "Write full sentences explaining your thought process."]
            summary_data["strong_topics"] = []
        else:
            attempt_feedback = "Automatic Evaluation: MCQ Only. Assessed product knowledge."
            emp_score = None
            pers_score = None
            summary_data["strong_topics"] = []

    attempt = Attempt(
        user_id=payload.user_id,
        assessment_id=assessment.id,
        attempt_type="assessment",
        score_percent=percent,
        product_knowledge_score=percent,
        empathy_score=emp_score,
        persuasion_score=pers_score,
        max_marks=assessment.max_marks,
        earned_marks=earned,
        answers_json=json.dumps(payload.answers),
        ai_feedback=attempt_feedback,
        proctor_warnings=payload.proctor_warnings,
        duration_seconds=payload.duration_seconds,
    )
    db.add(attempt)
    db.flush()
    
    # Update User averages
    user = db.get(User, payload.user_id)
    if user:
        # Calculate new average for product knowledge
        all_pk = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.product_knowledge_score != None).all()
        pk_scores = [a.product_knowledge_score for a in all_pk]
        user.product_knowledge_score = sum(pk_scores) / max(1, len(pk_scores))
        
        if emp_score is not None:
            all_emp = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.empathy_score != None).all()
            emp_scores = [a.empathy_score for a in all_emp]
            user.empathy_score = sum(emp_scores) / max(1, len(emp_scores))
            
        if pers_score is not None:
            all_pers = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.persuasion_score != None).all()
            pers_scores = [a.persuasion_score for a in all_pers]
            user.persuasion_score = sum(pers_scores) / max(1, len(pers_scores))

    # Unlock next assessment on pass
    if percent >= pass_mark:
        next_assessment = db.query(Assessment).filter(
            Assessment.policy_id == assessment.policy_id,
            Assessment.order == (assessment.order or 0) + 1
        ).first()
        if next_assessment and next_assessment.is_locked == 1:
            next_assessment.is_locked = 0
            db.add(next_assessment)

    db.commit()

    wrong_questions = [
        {
            "index": idx,
            "prompt": q.get("prompt"),
            "expected": q.get("answer"),
            "answer": str(payload.answers.get(str(idx), "") or "").strip(),
            "type": q.get("question_type") or q.get("type") or "Text",
        }
        for idx, q in enumerate(questions)
        if is_answer_wrong(q, payload.answers.get(str(idx), ""))
    ]

    question_results = []
    for idx, q in enumerate(questions):
        user_ans = str(payload.answers.get(str(idx), "") or "").strip()
        is_wrong = is_answer_wrong(q, user_ans)
        q_type = q.get("question_type") or q.get("type") or "MCQ"
        correct_ans = str(q.get("answer") or "").strip()
        
        question_results.append({
            "index": idx + 1,
            "prompt": q.get("prompt") or q.get("question") or "",
            "type": q_type,
            "options": q.get("options") or [],
            "selected_answer": user_ans,
            "correct_answer": correct_ans,
            "is_correct": not is_wrong,
            "topic": q.get("topic") or "",
            "marks": q.get("marks") or (1 if q_type == "MCQ" else 3),
            "explanation": q.get("explanation") or "",
            "rubric": q.get("rubric") or [],
        })

    return {
        "score_percent": percent,
        "earned_marks": earned,
        "max_marks": assessment.max_marks,
        "pass_percent": pass_mark,
        "status": "Pass" if percent >= pass_mark else "Fail",
        "questions_attempted": len([a for a in payload.answers.values() if a]),
        "questions_correct": len(questions) - len(wrong_questions),
        "wrong_questions": wrong_questions,
        "question_results": question_results,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "video_recommendations": recommend_videos_for_topics(assessment.policy_id, weak_topics, db),
        "ai_feedback": feedback_json if isinstance(feedback_json, dict) else {},
    }


def normalize_question(question: dict, index: int, assessment: Assessment) -> dict:
    normalized = {
        "id": f"{assessment.id}-{index}",
        "question_index": index,
        "question_type": question.get("question_type") or question.get("type") or "Unknown",
        "marks": question.get("marks") or (1 if question.get("type") == "MCQ" else 2),
        "review_status": question.get("review_status") or "Needs Review",
        **question,
    }
    normalized["assessment_id"] = assessment.id
    normalized["assessment_title"] = assessment.title
    normalized["assessment_channel"] = getattr(assessment, "channel", "HSBC")
    return normalized


def recommend_videos_for_topics(policy_id: int, topics: list[str], db: Session) -> list[dict]:
    assets = db.query(LearningAsset).filter(
        LearningAsset.policy_id == policy_id,
        LearningAsset.asset_type == "video_package"
    ).all()
    recommendations = []
    for topic in topics:
        token = topic.lower()
        for asset in assets:
            title = (asset.title or "").lower()
            chapter = (asset.chapter or "").lower()
            if token in title or token in chapter:
                if not any(item["id"] == asset.id for item in recommendations):
                    recommendations.append({"id": asset.id, "title": asset.title, "chapter": asset.chapter})
    if not recommendations:
        for asset in assets[:3]:
            recommendations.append({"id": asset.id, "title": asset.title, "chapter": asset.chapter})
    return recommendations[:3]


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


# ─── Leads ────────────────────────────────────────────────────────────────────
@app.get("/api/leads/practice")
def get_practice_leads(count: int = 5, user_id: Optional[int] = None, db: Session = Depends(get_db)) -> list[dict]:
    if user_id:
        leads = db.query(Lead).filter(Lead.assigned_to_id == user_id).all()
        if not leads:
            import random
            unassigned = db.query(Lead).filter(Lead.assigned_to_id == None).all()
            if unassigned:
                selected = random.sample(unassigned, min(4, len(unassigned)))
                for lead in selected:
                    lead.assigned_to_id = user_id
                db.commit()
                leads = selected
        return [row_dict(item) for item in leads]
    return [row_dict(item) for item in random_leads(db, count)]

@app.post("/api/leads/assign")
def assign_lead(payload: LeadAssignRequest, db: Session = Depends(get_db)) -> dict:
    """Hand specific leads to one learner (moves the lead into their practice queue)."""
    lead_ids = payload.lead_ids or ([payload.lead_id] if payload.lead_id else [])
    user_ids = resolve_target_user_ids(db, user_id=payload.user_id, user_ids=payload.user_ids)
    if not lead_ids:
        raise HTTPException(status_code=400, detail="No lead selected")
    if len(user_ids) != 1:
        raise HTTPException(status_code=400, detail="Choose exactly one active learner")
    leads = db.query(Lead).filter(Lead.id.in_(lead_ids)).all()
    if not leads:
        raise HTTPException(status_code=404, detail="Lead not found")
    for lead in leads:
        lead.assigned_to_id = user_ids[0]
    db.commit()
    return {"ok": True, "assigned": len(leads)}


@app.post("/api/leads/practice/submit")
async def submit_lead_practice(payload: LeadPracticeSubmit, db: Session = Depends(get_db)) -> dict:
    keywords = ["vehicle", "asset", "source", "digital", "family", "risk", "goal", "term", "protection", "location", "disclosure", "confidence", "need"]
    scores = []
    lead_summaries = []
    for lead_id, answer in payload.answers.items():
        lead = db.get(Lead, int(lead_id))
        score = min(100, 10 + sum(18 for word in keywords if word in answer.lower()))
        scores.append({"lead_id": lead_id, "segment": lead.segment if lead else "Unknown", "score": score})
        lead_summaries.append(
            f"Lead: {lead.name if lead else 'Unknown'}; Segment: {lead.segment if lead else 'Unknown'}; "
            f"Location: {lead.location if lead else 'Unknown'}; Vehicle: {lead.vehicle_profile if lead else 'Unknown'}; "
            f"CIBIL: {lead.cibil_score if lead else 'Unknown'}; Answer: {answer}"
        )
    percent = round(sum(item["score"] for item in scores) / max(1, len(scores)), 2)
    
    system_prompt = "You are an expert sales coach evaluating insurance agents on mock lead practice."
    prompt = (
        f"Learner responses for different leads:\n{chr(10).join(lead_summaries)}\n\n"
        "Evaluate the overall performance and provide a JSON response with exactly:\n"
        "1. empathy_score (0-100 integer: measures tone, listening, understanding customer needs)\n"
        "2. persuasion_score (0-100 integer: measures objection handling, value proposition, closure skills)\n"
        "3. product_knowledge_score (0-100 integer: measures accuracy of product mentions and suitability)\n"
        "4. feedback (string: detailed overall feedback, strengths, and areas to improve)\n"
        "5. lead_feedback (list of objects: each must have 'lead_id' (string matching the ID), 'score' (0-100 integer), and 'feedback' (string))"
    )
    fallback = {
        "empathy_score": percent,
        "persuasion_score": percent,
        "product_knowledge_score": percent,
        "feedback": "Good attempt overall. Focus more on listening to customer needs.",
        "lead_feedback": scores
    }
    eval_data = await ai_service.complete_json(system_prompt, prompt, fallback)
    
    emp = eval_data.get("empathy_score", percent)
    pers = eval_data.get("persuasion_score", percent)
    pk = eval_data.get("product_knowledge_score", percent)
    overall = round((emp + pers + pk) / 3, 2)
    
    attempt = Attempt(
        user_id=payload.user_id,
        attempt_type="lead_practice",
        score_percent=overall,
        product_knowledge_score=pk,
        empathy_score=emp,
        persuasion_score=pers,
        earned_marks=overall,
        max_marks=100,
        answers_json=json.dumps(payload.answers),
        ai_feedback=json.dumps(eval_data),
    )
    db.add(attempt)
    db.flush()
    
    # Update User averages
    user = db.get(User, payload.user_id)
    if user:
        all_pk = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.product_knowledge_score != None).all()
        user.product_knowledge_score = sum(a.product_knowledge_score for a in all_pk) / max(1, len(all_pk))
        
        all_emp = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.empathy_score != None).all()
        user.empathy_score = sum(a.empathy_score for a in all_emp) / max(1, len(all_emp))
            
        all_pers = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.persuasion_score != None).all()
        user.persuasion_score = sum(a.persuasion_score for a in all_pers) / max(1, len(all_pers))
        
    db.commit()
    return {"score_percent": overall, "lead_scores": eval_data.get("lead_feedback", scores), "feedback": eval_data.get("feedback", "Good job.")}


@app.post("/api/leads/practice")
async def submit_lead_practice_alias(payload: LeadPracticeSubmit, db: Session = Depends(get_db)) -> dict:
    return await submit_lead_practice(payload, db)


@app.get("/api/leads/{lead_id}/guidance")
async def get_lead_guidance(lead_id: int, db: Session = Depends(get_db)) -> dict:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    if lead.ai_guidance:
        try:
            return {"lead": row_dict(lead), "guidance": json.loads(lead.ai_guidance)}
        except Exception:
            pass
            
    # Query database policies
    policies = db.query(Policy).all()
    policy_titles = [p.title for p in policies]
    if not policy_titles:
        # Fallback to key official live Canara HSBC Life policies from live website
        policy_titles = [
            "Canara HSBC Life Insurance iSelect Smart Term Plan",
            "Canara HSBC Life Insurance Invest 4G Plan",
            "Canara HSBC Life Insurance Guaranteed Income Plan",
            "Canara HSBC Life Insurance Secure Shield",
            "Canara HSBC Life Insurance Smart Lifetime Savings Plan",
            "Canara HSBC Life Insurance Smart Guaranteed Pension Plan"
        ]

    profile = (
        f"Name: {lead.name}, Age: {lead.age}, Location: {lead.location}, CIBIL: {lead.cibil_score}, "
        f"EPFO: {lead.epfo_status}, GST: {lead.gst_registration}, VAHAN: {lead.vahan_no or lead.vehicle_profile}, "
        f"Tier: {lead.tier}, Intent: {lead.intent}"
    )

    fallback = {
        "lead_analysis": (
            f"The customer is {lead.name}, a {lead.age}-year-old residing in {lead.location}. "
            f"Approach them consulting on suitability, focusing on their {lead.intent} goal."
        ),
        "how_to_communicate": {
            "tone": "Consultative, professional, and suitability-first",
            "opening": f"Start by acknowledging {lead.name}'s profile and ask about protection goals.",
            "objection_tips": ["Address affordability with need-based framing", "Never link insurance to banking facility"],
            "conversation_starters": [f"Given your {lead.vehicle_profile or 'profile'}, have you reviewed asset-linked protection?"],
        },
        "recommended_policies": [
            {"product": policy_titles[0], "reason": "Strong fit based on suitability analysis for term protection"},
        ],
        "success_milestones": [
            {"step": "Initial contact", "target": "Establish trust within 24 hours"},
            {"step": "Discovery", "target": "Capture income, dependents, loans, existing cover"},
            {"step": "Proposal", "target": "Share suitability-aligned recommendation"},
            {"step": "Closure", "target": "Complete documentation, set follow-up within 72 hours"},
        ],
    }

    policies_context = ", ".join(f"'{title}'" for title in policy_titles)
    system_prompt = (
        "You are an expert AI sales coach for Canara HSBC Life Insurance lead practice. "
        "Provide a detailed, suitability-first sales guidance tailored "
        "to a lead's profile, including their age, segment, financial data, and intent. "
        "Crucially, you must recommend policies ONLY from the following list of live policies: "
        f"[{policies_context}]. "
        "Do not invent or recommend any other insurance plans."
    )

    prompt = (
        f"Lead profile: {profile}\n\n"
        "Return JSON with exactly four keys:\n"
        "1. lead_analysis (string: detailed description explaining who the customer is, their age context, and why we should approach them this way based on their data)\n"
        "2. how_to_communicate (object with tone, opening, objection_tips array, conversation_starters array)\n"
        "3. recommended_policies (array of product/reason objects. 'product' must be exactly one of the live policy titles listed in system instructions, and 'reason' must explain why it fits their profile)\n"
        "4. success_milestones (array of step/target objects)"
    )

    guidance = await ai_service.complete_json(system_prompt, prompt, fallback)
    lead.ai_guidance = json.dumps(guidance)
    db.commit()
    return {"lead": row_dict(lead), "guidance": guidance}


logger = logging.getLogger(__name__)

@app.post("/api/tts")
async def generate_tts(payload: TTSRequest) -> dict:
    voice = payload.voice if payload.voice else "en-IN-NeerjaNeural"
    clean_text = payload.text.replace('"', '').replace('\n', ' ')
    
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        output_path = tmp.name
        
    try:
        # Speed up male voice slightly more as it tends to drag
        speed = "+15%" if "Prabhat" in voice else "+5%"
        result = subprocess.run(
            ["edge-tts", "--voice", voice, "--rate", speed, "--text", clean_text, "--write-media", output_path],
            capture_output=True, text=True, check=True
        )
        with open(output_path, "rb") as f:
            audio_data = f.read()
            
        import os
        os.remove(output_path)
        
        base64_audio = base64.b64encode(audio_data).decode("utf-8")
        data_uri = f"data:audio/mp3;base64,{base64_audio}"
        return {"audio_url": data_uri}
    except Exception as e:
        logger.error(f"edge-tts error: {e}")
        return {"audio_url": None}


@app.post("/api/leads/{lead_id}/chat")
async def roleplay_chat(lead_id: int, payload: RoleplayChatRequest, db: Session = Depends(get_db)) -> dict:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
        
    # Determine personality archetype based on lead attributes
    personality_traits = []
    if lead.age and lead.age > 50:
        personality_traits.append("You are experienced, cautious, and don't trust easily. You've seen many sales pitches before.")
    elif lead.age and lead.age < 30:
        personality_traits.append("You are tech-savvy, impatient with jargon, and prefer quick, clear answers.")
    else:
        personality_traits.append("You are practical, busy, and value your time. You need convincing reasons to buy.")
    
    if lead.cibil_score and lead.cibil_score >= 750:
        personality_traits.append("You are financially aware and will ask pointed questions about returns and charges.")
    elif lead.cibil_score and lead.cibil_score < 650:
        personality_traits.append("You are worried about affordability and might bring up EMI or payment concerns.")
    
    if lead.annual_income and lead.annual_income > 1500000:
        personality_traits.append("You already have some investments and need to be convinced why insurance is different or better.")
    elif lead.annual_income and lead.annual_income < 500000:
        personality_traits.append("You are price-sensitive and skeptical about spending on insurance when you have other priorities.")
    
    personality_str = " ".join(personality_traits)
    
    system_prompt = (
        f"You are {lead.name}, a {lead.age} year old person living in {lead.location}. "
        f"\n\nPERSONALITY: {personality_str}\n\n"
        "YOUR LIFE (this is who you are — you know all of this about yourself):\n"
        f"- You earn approximately ₹{lead.annual_income} per year.\n"
        f"- Your family: {lead.family_profile or 'You prefer not to discuss'}.\n"
        f"- Your vehicle: {lead.vehicle_profile or 'No vehicle'}.\n"
        f"- Your credit score is around {lead.cibil_score}.\n\n"
        "You have received a phone call from an insurance sales agent. You did NOT initiate this call. "
        "You do NOT know that the agent has any data about you — as far as you know, this is a cold call.\n\n"
        "CRITICAL RULES — FOLLOW EXACTLY:\n"
        "1. REALISM: You are a REAL human on a phone call. You have a unique personality, mood, and speaking style. You are NOT an AI.\n"
        "2. VARY YOUR RESPONSES: Do not use generic or repetitive phrases. When answering the phone, vary your greeting based on your personality (e.g., sometimes sound busy, sometimes polite, sometimes confused, or just a simple 'Hello?'). Never use a hardcoded script.\n"
        "3. ORGANIC CONVERSATION: React to the agent exactly as a normal person would. If they are polite and make sense, be cooperative. If they are confusing, ask for clarification. If they sound too 'salesy', be hesitant.\n"
        "4. INFORMATION SHARING: You know your own details (income, family, vehicle, etc.). If the agent asks a relevant discovery question, answer it naturally. Don't be overly guarded or paranoid unless the agent states your private data without you telling them first.\n"
        "5. EXPRESS NEEDS NATURALLY: When asked about your requirements or financial goals, share what is actually on your mind based on your life situation. Speak like a normal consumer, not a textbook.\n"
        "6. DYNAMIC OBJECTIONS: Voice objections that actually fit the flow of the conversation (e.g., 'I don't have time right now', 'I already have a policy', 'Will this be expensive?'). If the agent explains it well, accept the logic and move forward.\n"
        "7. LENGTH & TONE: Keep responses conversational and brief (1-3 sentences max). Use natural filler words ('umm', 'achha', 'see', 'okay').\n"
        "8. LANGUAGE: ALWAYS respond in English or Romanized Hindi (Hinglish) using ONLY English/Roman characters. "
        "NEVER use Devanagari script (like क्यों, हाँ). Write Hindi words in Roman letters "
        "(e.g., 'kyu', 'haan', 'achha', 'theek hai', 'bhai'). This is mandatory for text-to-speech.\n"
        "9. NO MONOLOGUES: Never give long speeches. Speak briefly and wait.\n\n"
        "Output ONLY your next spoken line. No quotes, no narration, no stage directions."
    )
    
    # Format message history
    formatted_history = "\n".join([f"{'Agent' if msg.role == 'agent' else lead.name}: {msg.content}" for msg in payload.message_history])
    
    prompt = f"Conversation so far:\n{formatted_history}\n\n{lead.name}:"

    history = [{"role": m.role, "content": m.content} for m in payload.message_history]
    response_text = await ai_service.try_complete(system_prompt, prompt)
    if not response_text:
        return {"response": fallback_customer_reply(lead, history), "source": "offline"}
    # Models sometimes prefix the speaker name; strip it so TTS reads only the line
    response_text = re.sub(rf"^\s*{re.escape(lead.name)}\s*:\s*", "", response_text).strip().strip('"')
    return {"response": response_text, "source": "ai"}


@app.post("/api/leads/{lead_id}/evaluate")
async def roleplay_evaluate(lead_id: int, payload: RoleplayEvaluateRequest, db: Session = Depends(get_db)) -> dict:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
        
    formatted_history = "\n".join([f"{msg.role.capitalize()}: {msg.content}" for msg in payload.message_history])
    
    # Calculate word count to penalize short conversations
    agent_words = sum(len(msg.content.split()) for msg in payload.message_history if msg.role == 'agent')
    length_penalty = 0
    if agent_words < 20:
        length_penalty = 30
    elif agent_words < 50:
        length_penalty = 15
        
    system_prompt = (
        "You are a senior sales training manager at a top insurance company. "
        "You are evaluating a recorded phone call between a trainee agent and a simulated customer. "
        "Be STRICT but fair. Real-world sales requires excellence."
    )
    
    agent_exchange_count = sum(1 for msg in payload.message_history if msg.role == 'agent')
    
    prompt = (
        f"Customer Profile: {lead.name}, Age {lead.age}, {lead.location}, Segment: {lead.segment}\n"
        f"Agent spoke {agent_words} words across {agent_exchange_count} messages.\n\n"
        f"Transcript:\n{formatted_history}\n\n"
        "SCORING CRITERIA:\n"
        "- empathy_score (0-100): Did the agent listen? Did they acknowledge concerns? Did they build rapport? "
        "Score 0-20 if agent was rude or dismissive. Score 80+ only if agent showed genuine care.\n"
        "- persuasion_score (0-100): Did the agent handle objections well? Did they create urgency? "
        "Did they use storytelling or examples? Score 0-20 if agent gave up easily or was pushy.\n"
        "- product_knowledge_score (0-100): Did the agent explain products clearly? Did they match products to customer needs? "
        "Score 0-20 if agent showed no knowledge. Score 80+ only if agent demonstrated deep expertise.\n"
        "- feedback (string): Write 3-4 sentences of specific, actionable coaching feedback. "
        "Mention what was done well AND what needs improvement. Be direct.\n"
        "- customer_verdict (string): Based on the conversation quality, would this customer realistically buy? "
        "Use ONLY: 'Will Buy', 'Maybe', or 'Will Not Buy'. If conversation was very short or agent was unhelpful, always 'Will Not Buy'.\n"
        "- likelihood_percentage (0-100): Probability of purchase. Short/bad conversations = under 15%.\n"
        "- suggested_responses (array of objects): For EACH message the agent sent, provide an object with:\n"
        "  - 'original_agent_text': The exact text the agent said\n"
        "  - 'suggested_better_text': A highly persuasive, improved version of what they SHOULD have said\n"
        "  - 'reason': A brief reason why the suggestion is better\n\n"
        f"{'IMPORTANT: The agent barely spoke (' + str(agent_words) + ' words). This indicates a very poor call. Score accordingly.' if agent_words < 50 else ''}\n"
        "Return ONLY valid JSON with keys: empathy_score, persuasion_score, product_knowledge_score, feedback, customer_verdict, likelihood_percentage, suggested_responses"
    )
    
    fallback_data = {
        "empathy_score": max(0, 50 - length_penalty),
        "persuasion_score": max(0, 50 - length_penalty),
        "product_knowledge_score": max(0, 50 - length_penalty),
        "feedback": "The conversation was too short to properly evaluate your skills. Please engage more deeply with the customer." if agent_words < 50 else "Average performance.",
        "customer_verdict": "Will Not Buy",
        "likelihood_percentage": 10,
        "suggested_responses": []
    }
    
    history = [{"role": m.role, "content": m.content} for m in payload.message_history]
    eval_data = await ai_service.try_complete_json(system_prompt, prompt)
    if isinstance(eval_data, dict) and "empathy_score" in eval_data:
        eval_data["scored_by"] = "ai"
        # Apply length penalty if AI didn't catch it
        emp = max(0, _as_score(eval_data.get("empathy_score"), fallback_data["empathy_score"]) - length_penalty)
        pers = max(0, _as_score(eval_data.get("persuasion_score"), fallback_data["persuasion_score"]) - length_penalty)
        pk = max(0, _as_score(eval_data.get("product_knowledge_score"), fallback_data["product_knowledge_score"]) - length_penalty)
    else:
        # heuristic_call_scores already applies the length penalty
        eval_data = heuristic_call_scores(history, length_penalty)
        emp, pers, pk = eval_data["empathy_score"], eval_data["persuasion_score"], eval_data["product_knowledge_score"]
    overall = round((emp + pers + pk) / 3, 2)
    
    eval_data["empathy_score"] = emp
    eval_data["persuasion_score"] = pers
    eval_data["product_knowledge_score"] = pk
    
    attempt = Attempt(
        user_id=payload.user_id,
        assessment_id=lead_id,
        attempt_type="lead_roleplay",
        score_percent=overall,
        product_knowledge_score=pk,
        empathy_score=emp,
        persuasion_score=pers,
        earned_marks=overall,
        max_marks=100,
        answers_json=json.dumps([{"role": msg.role, "content": msg.content} for msg in payload.message_history]),
        ai_feedback=json.dumps(eval_data),
    )
    db.add(attempt)
    db.flush()
    
    # Update User averages
    user = db.get(User, payload.user_id)
    if user:
        all_pk = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.product_knowledge_score != None).all()
        user.product_knowledge_score = sum(a.product_knowledge_score for a in all_pk) / max(1, len(all_pk))
        
        all_emp = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.empathy_score != None).all()
        user.empathy_score = sum(a.empathy_score for a in all_emp) / max(1, len(all_emp))
            
        all_pers = db.query(Attempt).filter(Attempt.user_id == user.id, Attempt.persuasion_score != None).all()
        user.persuasion_score = sum(a.persuasion_score for a in all_pers) / max(1, len(all_pers))
        
    db.commit()
    return {
        "score_percent": overall, 
        "empathy": emp, 
        "persuasion": pers, 
        "product_knowledge": pk, 
        "feedback": eval_data.get("feedback", fallback_data["feedback"]),
        "customer_verdict": eval_data.get("customer_verdict", "Will Not Buy"),
        "likelihood_percentage": eval_data.get("likelihood_percentage", 0),
        "suggested_responses": eval_data.get("suggested_responses", []),
        "highlights": eval_data.get("highlights", {}),
        "scored_by": eval_data.get("scored_by", "ai"),
    }


def _as_score(value, default: float) -> float:
    try:
        return max(0.0, min(100.0, float(value)))
    except (TypeError, ValueError):
        return default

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


@app.post("/api/users/{user_id}/violation")
def record_violation(user_id: int, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user:
        user.cheat_count = (user.cheat_count or 0) + 1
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
