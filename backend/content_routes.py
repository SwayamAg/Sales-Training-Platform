"""Admin content creation: AI video/script modules and question bank authoring."""
import json
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .ai import ai_service
from .config import get_settings
from .database import get_db
from .models import LearningAsset, Policy, UploadedFile
from .services import load_question_bank, next_question_id, questions_by_qid, render_video_background
from .video import build_video_package

router = APIRouter()

QUESTION_TYPES = {"MCQ", "Scenario", "TrueFalse"}
DIFFICULTIES = {"Easy", "Medium", "Hard", "Mixed"}


class ModuleCreateRequest(BaseModel):
    """Request body for creating a video module from a policy or document."""
    policy_id: Optional[int] = None
    document_id: Optional[int] = None
    source_document_id: Optional[int] = None  # old name of document_id, still accepted
    topic: str = Field(min_length=3)
    instructions: str = ""
    channel: Optional[str] = None
    voice: str = "indian"
    render_video: bool = True


class QuestionBatchRequest(BaseModel):
    """Request body for generating a batch of questions."""
    policy_id: Optional[int] = 0
    document_id: Optional[int] = None
    source_document_id: Optional[int] = None  # old name of document_id, still accepted
    channel: str = "HSBC"
    count: int = Field(default=5, ge=1, le=30)
    types: list[str] = ["MCQ"]
    difficulty: str = "Medium"
    instructions: str = ""


class QuestionUpdateRequest(BaseModel):
    """Fields of a question to change; fields left out stay as they are."""
    prompt: Optional[str] = None
    options: Optional[list[str]] = None
    answer: Optional[str] = None
    explanation: Optional[str] = None
    rubric: Optional[list[str]] = None
    marks: Optional[int] = None
    difficulty: Optional[str] = None
    channel: Optional[str] = None
    review_status: Optional[str] = None


class QuestionBulkUpdateRequest(BaseModel):
    """Request body for changing the channel or review status of several questions."""
    qids: list[str]
    channel: Optional[str] = None
    review_status: Optional[str] = None


def _policy_context(db: Session, policy: Policy, limit: int = 6000) -> str:
    """Return a policy's summary, target customer and the start of its document text, for prompts."""
    doc = db.get(UploadedFile, policy.file_id) if policy.file_id else None
    text = (doc.extracted_text if doc else "") or ""
    return f"Summary: {policy.summary}\nTarget customer: {policy.target_customer}\n\n{text[:limit]}"


def _string_list(value) -> list[str]:
    """Turn a list, or text split by newlines or semicolons, into a clean list of strings."""
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str) and value.strip():
        return [part.strip(" -•\t") for part in re.split(r"\n|;", value) if part.strip(" -•\t")]
    return []


# ── Video / script modules ───────────────────────────────────────────────────
@router.post("/api/content/module")
async def create_module(payload: ModuleCreateRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    """Generate one training module (script, talking points, takeaways, notes) and queue its video."""
    policy = None
    if payload.policy_id:
        policy = db.get(Policy, payload.policy_id)
    elif payload.document_id or payload.source_document_id:
        document_id = payload.document_id or payload.source_document_id
        policy = db.query(Policy).filter(Policy.file_id == document_id).first()
        if not policy:
            doc = db.get(UploadedFile, document_id)
            if doc:
                policy = Policy(
                    title=Path(doc.filename).stem,
                    channel=payload.channel or "HSBC",
                    summary=doc.extracted_text[:500] if doc.extracted_text else "",
                    file_id=doc.id,
                    approval_status="Needs Review"
                )
                db.add(policy)
                db.commit()
                db.refresh(policy)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy or Source Document not found")

    prompt = (
        f"Policy: {policy.title}\nModule topic: {payload.topic}\n"
        f"Admin instructions: {payload.instructions or 'None'}\n\n"
        f"--- POLICY SOURCE ---\n{_policy_context(db, policy)}\n---------------------\n\n"
        "Create a sales-training module for Indian life insurance sales staff. Use exact facts from the source, "
        "amounts in Indian Rupees, and a realistic Indian customer example. Do not invent benefits.\n"
        "Return a JSON object with keys: title (string), objective (string), "
        "script (string, 300-500 words, spoken trainer narration), talking_points (list of 5-7 strings), "
        "key_takeaways (list of 3-5 strings), summary_notes (string, 3-4 sentences), "
        "objections (list of objects with 'objection' and 'rebuttal'), compliance (string)."
    )
    data = await ai_service.try_complete_json(
        "You are an elite Canara HSBC Life sales trainer who writes precise, compliant training modules.", prompt)
    if not isinstance(data, dict) or not data.get("script"):
        raise HTTPException(status_code=503, detail="The AI service is unavailable right now, so the module could not be generated. Please try again shortly.")

    title = str(data.get("title") or payload.topic).strip()
    talking_points = _string_list(data.get("talking_points"))
    takeaways = _string_list(data.get("key_takeaways"))
    objections = [o for o in data.get("objections", []) if isinstance(o, dict) and o.get("objection")]
    script = str(data["script"]).strip()
    summary_notes = str(data.get("summary_notes") or "").strip()

    chapter_no = db.query(LearningAsset).filter(LearningAsset.policy_id == policy.id,
                                                LearningAsset.asset_type == "video_package").count() + 1
    chapter = f"Chapter {chapter_no}: {title}"
    module = {
        "title": title,
        "objective": data.get("objective", ""),
        "explanation": summary_notes,
        "key_points": talking_points,
        "sales_talk": " ".join(takeaways),
        "objection_handling": " ".join(f"{o['objection']}: {o.get('rebuttal', '')}" for o in objections[:2]),
        "compliance": data.get("compliance", ""),
        "chapter_summary": summary_notes,
    }
    package = build_video_package(policy.title, policy.summary, policy.target_customer, script, module,
                                  payload.voice, payload.channel or policy.channel)
    package.update({"talking_points": talking_points, "key_takeaways": takeaways, "summary_notes": summary_notes,
                    "render_status": "Processing" if payload.render_video else "Not Rendered",
                    "audio_status": "Processing" if payload.render_video else "Not Rendered"})
    notes = {
        "key_features": talking_points or takeaways,
        "objections": objections,
        "quick_pitch": summary_notes,
        "target_customer": policy.target_customer,
    }

    video = LearningAsset(policy_id=policy.id, chapter=chapter, title=f"Module {chapter_no}: {title}",
                          asset_type="video_package", body=json.dumps(package, indent=2),
                          ai_notes=json.dumps(notes), status="Needs Review")
    trainer_body = (f"# {title}\n\n**Objective:** {module['objective']}\n\n## Script\n{script}\n\n"
                    "## Talking points\n" + "\n".join(f"- {t}" for t in talking_points) +
                    "\n\n## Key takeaways\n" + "\n".join(f"- {t}" for t in takeaways) +
                    f"\n\n## Summary notes\n{summary_notes}\n")
    script_asset = LearningAsset(policy_id=policy.id, chapter=chapter, title=f"Trainer Script {chapter_no}: {title}",
                                 asset_type="trainer_script", body=trainer_body, status="Needs Review")
    db.add_all([video, script_asset])
    db.commit()
    db.refresh(video)

    if payload.render_video:
        background_tasks.add_task(render_video_background, video.id, package, get_settings().database_url)

    return {
        "video_asset_id": video.id,
        "script_asset_id": script_asset.id,
        "title": title,
        "objective": module["objective"],
        "script": script,
        "talking_points": talking_points,
        "key_takeaways": takeaways,
        "summary_notes": summary_notes,
        "render_status": package["render_status"],
    }


# ── Question authoring ───────────────────────────────────────────────────────
def _bank_for(db: Session, policy: Policy | None, channel: str) -> LearningAsset:
    """Return the question bank for a policy and channel, creating it if there is none."""
    query = db.query(LearningAsset).filter(LearningAsset.asset_type == "question_bank",
                                           LearningAsset.policy_id == (policy.id if policy else None))
    bank = query.filter(LearningAsset.title.like(f"%{channel}%")).first() or query.first()
    if not bank:
        title = f"{policy.title} — {channel} Question Bank" if policy else "General Question Bank"
        bank = LearningAsset(policy_id=policy.id if policy else None, chapter="Question Bank", title=title,
                             asset_type="question_bank", body="[]", status="Active")
        db.add(bank)
        db.flush()
    return bank


def _normalize_generated(raw: dict, wanted_type: str, difficulty: str) -> dict | None:
    """Turn a question written by the model into the bank's format. None if it has no prompt."""
    prompt = str(raw.get("prompt") or raw.get("question") or "").strip()
    if not prompt:
        return None
    kind = str(raw.get("type") or raw.get("question_type") or wanted_type)
    explanation = str(raw.get("explanation") or "").strip()
    level = str(raw.get("difficulty") or difficulty)
    level = level if level in DIFFICULTIES - {"Mixed"} else "Medium"
    if "true" in kind.lower() and "false" in kind.lower():
        answer = str(raw.get("answer", "")).strip().capitalize()
        if answer not in ("True", "False"):
            return None
        return {"type": "MCQ", "question_type": "MCQ", "format": "TrueFalse", "prompt": prompt,
                "options": ["True", "False"], "answer": answer, "explanation": explanation,
                "marks": 1, "difficulty": level, "topic": raw.get("topic") or "General"}
    if kind.upper() == "MCQ":
        options = _string_list(raw.get("options"))[:5]
        answer = str(raw.get("answer", "")).strip()
        match = next((o for o in options if o.lower() == answer.lower()), None)
        if len(options) < 3 or not match:
            return None
        return {"type": "MCQ", "question_type": "MCQ", "prompt": prompt, "options": options, "answer": match,
                "explanation": explanation, "marks": 1, "difficulty": level, "topic": raw.get("topic") or "General"}
    rubric = _string_list(raw.get("rubric"))[:6]
    ideal = str(raw.get("ideal_answer") or raw.get("answer") or "").strip()
    return {"type": "Scenario", "question_type": "Scenario", "prompt": prompt, "ideal_answer": ideal, "answer": ideal,
            "rubric": rubric, "explanation": explanation, "marks": int(raw.get("marks") or 2),
            "difficulty": level, "topic": raw.get("topic") or "General"}


@router.post("/api/questions/generate-batch")
async def generate_question_batch(payload: QuestionBatchRequest, db: Session = Depends(get_db)) -> dict:
    """Generate questions with AI and add them to the bank as 'Needs Review'."""
    types = [t for t in payload.types if t in QUESTION_TYPES] or ["MCQ"]
    policy = None
    if payload.policy_id and payload.policy_id > 0:
        policy = db.get(Policy, payload.policy_id)
    elif payload.document_id or payload.source_document_id:
        document_id = payload.document_id or payload.source_document_id
        policy = db.query(Policy).filter(Policy.file_id == document_id).first()
        if not policy:
            doc = db.get(UploadedFile, document_id)
            if doc:
                policy = Policy(
                    title=Path(doc.filename).stem,
                    channel=payload.channel or "HSBC",
                    summary=doc.extracted_text[:500] if doc.extracted_text else "",
                    file_id=doc.id,
                    approval_status="Needs Review"
                )
                db.add(policy)
                db.commit()
                db.refresh(policy)
    if payload.policy_id and payload.policy_id > 0 and not policy:
        raise HTTPException(status_code=404, detail="Policy not found")

    spec = {
        "MCQ": "MCQ: 'options' (4 descriptive strings) and 'answer' (exact text of the correct option)",
        "TrueFalse": "TrueFalse: 'answer' is exactly 'True' or 'False'",
        "Scenario": "Scenario: a realistic customer situation; 'ideal_answer' (string) and 'rubric' (3-5 keywords a good answer must contain)",
    }
    prompt = (
        f"Write {payload.count} assessment questions for Indian life insurance sales staff"
        f"{f' on the policy {policy.title}' if policy else ' on general sales and protection concepts'}.\n"
        f"Mix these types: {', '.join(types)}. Difficulty: {payload.difficulty}.\n"
        f"Admin instructions: {payload.instructions or 'None'}\n\n"
        + (f"--- POLICY SOURCE ---\n{_policy_context(db, policy, 8000)}\n---------------------\n\n" if policy else "")
        + "Return a JSON array. Every object has 'type' (one of " + ", ".join(types) + "), 'prompt', 'topic', "
        "'difficulty' (Easy/Medium/Hard), 'explanation' (why the answer is correct), plus per type:\n"
        + "\n".join(f"- {spec[t]}" for t in types)
    )
    raw = await ai_service.try_complete_json(
        "You are an expert instructional designer for life insurance sales training. Use only facts from the source.", prompt)
    if isinstance(raw, dict):
        raw = raw.get("questions", [])
    if not isinstance(raw, list):
        raise HTTPException(status_code=503, detail="The AI service is unavailable right now. You can still add questions manually.")

    generated = [q for q in (_normalize_generated(r, types[i % len(types)], payload.difficulty)
                             for i, r in enumerate(raw) if isinstance(r, dict)) if q][:payload.count]
    if not generated:
        raise HTTPException(status_code=502, detail="The AI response could not be turned into valid questions. Please try again.")

    bank = _bank_for(db, policy, payload.channel)
    questions, _ = load_question_bank(bank)
    for q in generated:
        q.update({"channel": payload.channel, "policy_id": policy.id if policy else None,
                  "policy_title": policy.title if policy else "General", "review_status": "Needs Review",
                  "source": "ai", "qid": next_question_id(bank, questions)})
        questions.append(q)
    bank.body = json.dumps(questions, indent=2)
    db.commit()
    return {"ok": True, "added": len(generated), "questions": generated}


@router.put("/api/questions/{qid}")
def update_question(qid: str, payload: QuestionUpdateRequest, db: Session = Depends(get_db)) -> dict:
    """Change a question in the bank (404 if not found)."""
    found = questions_by_qid(db, [qid])
    if qid not in found:
        raise HTTPException(status_code=404, detail="Question not found")
    asset, questions, question = found[qid]
    changes = payload.model_dump(exclude_none=True)
    if "options" in changes:
        changes["options"] = [o.strip() for o in changes["options"] if o.strip()]
    question.update(changes)
    if question.get("question_type") == "MCQ" or question.get("type") == "MCQ":
        options = question.get("options") or []
        if options and str(question.get("answer", "")).strip().lower() not in [o.lower() for o in options]:
            raise HTTPException(status_code=400, detail="The correct answer must match one of the options")
    asset.body = json.dumps(questions, indent=2)
    db.commit()
    return {"ok": True, "question": question}


@router.post("/api/question-bank/bulk-update")
def bulk_update_questions(payload: QuestionBulkUpdateRequest, db: Session = Depends(get_db)) -> dict:
    """Change the channel and/or review status of several questions."""
    if not (payload.channel or payload.review_status):
        raise HTTPException(status_code=400, detail="Nothing to update")
    found = questions_by_qid(db, payload.qids)
    touched = {}
    for asset, questions, question in found.values():
        if payload.channel:
            question["channel"] = payload.channel
        if payload.review_status:
            question["review_status"] = payload.review_status
        touched[asset.id] = (asset, questions)
    for asset, questions in touched.values():
        asset.body = json.dumps(questions, indent=2)
    db.commit()
    return {"ok": True, "updated": len(found)}
