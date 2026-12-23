"""Service-to-service routes for the API gateway (auth: X-Internal-Token, see auth.py).

The monolith still owns policies and learning assets; these let the gateway read
policy documents and store what video-gen-service produces, without a user token."""
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .database import get_db
from .models import LearningAsset, Policy, RoleplayEvaluation, RoleplaySession, UserProgress
from .services import policy_source_file, video_file_missing

router = APIRouter(prefix="/api/internal")


class ModuleAssetsCreate(BaseModel):
    """Request body for saving a generated video module as learning assets."""
    policy_id: int
    title: str
    package: dict
    trainer_script: str
    notes: dict = {}


class PackageUpdate(BaseModel):
    """Fields to change in a video asset's package."""
    fields: dict[str, Any]


def _json(text: Optional[str]) -> Any:
    """Parse text as JSON, returning the text itself if it is not JSON."""
    try:
        return json.loads(text or "")
    except ValueError:
        return text


@router.get("/policies")
def list_policies(db: Session = Depends(get_db)) -> list[dict]:
    """Live policies; roleplay-service recommends only these to learners."""
    return [{"id": p.id, "title": p.title, "channel": p.channel} for p in db.query(Policy).all()]


@router.get("/policies/{policy_id}")
def policy_info(policy_id: int, db: Session = Depends(get_db)) -> dict:
    """Return a policy's details and its video assets, for other services."""
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    videos = db.query(LearningAsset).filter(LearningAsset.policy_id == policy_id,
                                            LearningAsset.asset_type == "video_package").order_by(LearningAsset.id).all()
    return {"id": policy.id, "title": policy.title, "channel": policy.channel, "summary": policy.summary,
            "target_customer": _json(policy.target_customer), "file_id": policy.file_id, "document_id": policy.file_id,
            "source_document_id": policy.file_id,  # old name, kept for older callers
            "assets": [{"id": a.id, "title": a.title, "asset_type": a.asset_type, "status": a.status} for a in videos]}


@router.get("/policies/{policy_id}/file")
def policy_file(policy_id: int, db: Session = Depends(get_db)):
    """Send a policy's source document file, for other services."""
    path, doc = policy_source_file(db, policy_id)
    return FileResponse(str(path), filename=doc.filename)


@router.get("/assets/{asset_id}")
def asset_info(asset_id: int, db: Session = Depends(get_db)) -> dict:
    """Return a learning asset with its parsed body, for other services."""
    asset = db.get(LearningAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return {"id": asset.id, "policy_id": asset.policy_id, "asset_type": asset.asset_type, "title": asset.title,
            "status": asset.status, "body": _json(asset.body)}


@router.post("/assets/modules")
def create_module_assets(payload: ModuleAssetsCreate, db: Session = Depends(get_db)) -> dict:
    """Store a generated module as a video package plus trainer script (as /api/content/module does)."""
    policy = db.get(Policy, payload.policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    chapter_no = db.query(LearningAsset).filter(LearningAsset.policy_id == policy.id,
                                                LearningAsset.asset_type == "video_package").count() + 1
    chapter = f"Chapter {chapter_no}: {payload.title}"
    video = LearningAsset(policy_id=policy.id, chapter=chapter, title=f"Module {chapter_no}: {payload.title}",
                          asset_type="video_package", body=json.dumps(payload.package, indent=2),
                          ai_notes=json.dumps(payload.notes), status="Needs Review")
    script = LearningAsset(policy_id=policy.id, chapter=chapter, title=f"Trainer Script {chapter_no}: {payload.title}",
                           asset_type="trainer_script", body=payload.trainer_script, status="Needs Review")
    db.add_all([video, script])
    db.commit()
    return {"video_asset_id": video.id, "script_asset_id": script.id, "chapter": chapter}


@router.patch("/assets/{asset_id}/package")
def update_package(asset_id: int, payload: PackageUpdate, db: Session = Depends(get_db)) -> dict:
    """Merge render results (status, URL, duration) into a video package body."""
    asset = db.get(LearningAsset, asset_id)
    if not asset or asset.asset_type != "video_package":
        raise HTTPException(status_code=404, detail="Video asset not found")
    body = _json(asset.body)
    if not isinstance(body, dict):
        body = {}
    body.update(payload.fields)
    asset.body = json.dumps(body, indent=2)
    db.commit()
    return {"ok": True}


# ── For assessment-engine (learning assets are still the monolith's) ──


@router.get("/policies/{policy_id}/videos")
def policy_videos(policy_id: int, db: Session = Depends(get_db)) -> list[dict]:
    """List a policy's video assets with their package fields, for other services."""
    assets = db.query(LearningAsset).filter(LearningAsset.policy_id == policy_id,
                                            LearningAsset.asset_type == "video_package").all()
    out = []
    for a in assets:
        body = {}
        try:
            body = json.loads(a.body or "{}") if a.body else {}
        except Exception:
            pass
        out.append({
            "id": a.id,
            "title": a.title,
            "chapter": a.chapter,
            "video_type": body.get("video_type") or ("remedial" if "remedial" in (a.title or "").lower() else "regular"),
            "remedial_topic": body.get("remedial_topic") or (a.title if "remedial" in (a.title or "").lower() else None)
        })
    return out


# ── For analytics-service ────────────────────────────────────────────────────


def _is_remedial(asset: LearningAsset) -> bool:
    """True when the asset is a remedial video (made for learners who failed a test)."""
    body = asset.body
    if isinstance(body, str):
        try:
            body = json.loads(body or "{}")
        except ValueError:
            body = {}
    return isinstance(body, dict) and body.get("video_type") == "remedial"


@router.get("/users/{user_id}/learning")
def learning_state(user_id: int, channel: str = "HSBC", db: Session = Depends(get_db)) -> dict:
    """The approved videos a learner can actually play in their channel (given by the caller,
    from core-auth-service), and the videos they watched."""
    policy_ids = [p.id for p in db.query(Policy).all()
                  if channel in [c.strip() for c in (p.channel or "HSBC").split(",")]]
    videos = db.query(LearningAsset).filter(LearningAsset.asset_type == "video_package", LearningAsset.status == "Approved",
                                            LearningAsset.policy_id.in_(policy_ids)).all() if policy_ids else []
    watched = [row.asset_id for row in db.query(UserProgress).filter(
        UserProgress.user_id == user_id, UserProgress.progress_type == "video_watched").all() if row.asset_id]
    return {"user_id": user_id, "channel": channel,
            # missing files cannot be watched; remedial videos are offered after a failed test, not part of the course
            "playable_video_ids": [v.id for v in videos if not video_file_missing(v) and not _is_remedial(v)],
            "watched_asset_ids": watched}


@router.get("/roleplay/calls")
def scored_roleplay_calls(user_id: Optional[int] = None, db: Session = Depends(get_db)) -> list[dict]:
    """Scored Roleplay-section calls, newest first, for performance-based lead assignment (roleplay-service).
    Scores are 0-10; flags are the severities of the call's compliance flags (none for the fallback evaluator)."""
    query = (db.query(RoleplayEvaluation, RoleplaySession)
             .join(RoleplaySession, RoleplaySession.id == RoleplayEvaluation.session_id)
             .filter(RoleplaySession.status == "completed"))
    if user_id is not None:
        query = query.filter(RoleplayEvaluation.user_id == user_id)
    calls = []
    for ev, session in query.all():
        card = _json(ev.scorecard_json) if ev.scorecard_json else None
        when = session.ended_at or session.created_at
        if isinstance(card, dict):
            calls.append({"user_id": ev.user_id, "source": "roleplay", "session_id": session.id,
                          "at": when.isoformat() if when else "",
                          "persuasion": card["persuasion"]["score"], "empathy": card["empathy"]["score"],
                          "domain_knowledge": card["domain_knowledge"]["score"],
                          "flags": [f.get("severity", "") for f in card.get("compliance_flags") or []]})
        else:
            calls.append({"user_id": ev.user_id, "source": "roleplay", "session_id": session.id,
                          "at": when.isoformat() if when else "",
                          "persuasion": round((ev.persuasion_score or 0) / 10, 2), "empathy": round((ev.empathy_score or 0) / 10, 2),
                          "domain_knowledge": round((ev.product_knowledge_score or 0) / 10, 2),
                          "flags": ["high"] if ev.critical_misinformation_flag else []})
    return sorted(calls, key=lambda c: c["at"], reverse=True)
