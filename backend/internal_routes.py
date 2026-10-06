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
from .models import Attempt, LearningAsset, Policy, User, UserProgress
from .services import policy_source_file, resolve_target_user_ids, video_file_missing

router = APIRouter(prefix="/api/internal")


class ModuleAssetsCreate(BaseModel):
    policy_id: int
    title: str
    package: dict
    trainer_script: str
    notes: dict = {}


class PackageUpdate(BaseModel):
    fields: dict[str, Any]


class LearnerQuery(BaseModel):
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_ids: list[int] = []


def _json(text: Optional[str]) -> Any:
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
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    return {"id": policy.id, "title": policy.title, "channel": policy.channel, "summary": policy.summary,
            "target_customer": _json(policy.target_customer), "source_document_id": policy.source_document_id}


@router.get("/policies/{policy_id}/file")
def policy_file(policy_id: int, db: Session = Depends(get_db)):
    path, doc = policy_source_file(db, policy_id)
    return FileResponse(str(path), filename=doc.filename)


@router.get("/assets/{asset_id}")
def asset_info(asset_id: int, db: Session = Depends(get_db)) -> dict:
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


# ── For assessment-engine (users, teams and assets are still the monolith's) ──
@router.post("/users/resolve")
def resolve_learners(payload: LearnerQuery, db: Session = Depends(get_db)) -> dict:
    """Active learners addressed by any mix of channel, team and explicit ids."""
    return {"user_ids": resolve_target_user_ids(db, channel=payload.channel, team_id=payload.team_id,
                                                user_ids=payload.user_ids)}


@router.post("/users/{user_id}/recompute-scores")
def recompute_scores(user_id: int, db: Session = Depends(get_db)) -> dict:
    """Refresh the user's average skill scores from all their attempts (tests and calls)."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    attempts = db.query(Attempt).filter(Attempt.user_id == user_id).all()
    for field in ("product_knowledge_score", "empathy_score", "persuasion_score"):
        scores = [getattr(a, field) for a in attempts if getattr(a, field) is not None]
        if scores:
            setattr(user, field, sum(scores) / len(scores))
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/violation")
def add_violation(user_id: int, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.cheat_count = (user.cheat_count or 0) + 1
    db.commit()
    return {"cheat_count": user.cheat_count}


@router.get("/policies/{policy_id}/videos")
def policy_videos(policy_id: int, db: Session = Depends(get_db)) -> list[dict]:
    assets = db.query(LearningAsset).filter(LearningAsset.policy_id == policy_id,
                                            LearningAsset.asset_type == "video_package").all()
    return [{"id": a.id, "title": a.title, "chapter": a.chapter} for a in assets]


# ── For analytics-service ────────────────────────────────────────────────────
USER_FIELDS = ("id", "name", "email", "role", "channel", "branch", "enrollment_id", "active", "cheat_count",
               "product_knowledge_score", "persuasion_score", "empathy_score")


@router.get("/users")
def list_users(db: Session = Depends(get_db)) -> list[dict]:
    """Every user with the fields reports need (no password hashes)."""
    return [{f: getattr(u, f) for f in USER_FIELDS} for u in db.query(User).all()]


@router.get("/users/{user_id}/learning")
def learning_state(user_id: int, db: Session = Depends(get_db)) -> dict:
    """The learner's channel, the approved videos they can actually play there, and what they watched."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    channel = user.channel or user.branch or "HSBC"
    policy_ids = [p.id for p in db.query(Policy).all()
                  if channel in [c.strip() for c in (p.channel or "HSBC").split(",")]]
    videos = db.query(LearningAsset).filter(LearningAsset.asset_type == "video_package", LearningAsset.status == "Approved",
                                            LearningAsset.policy_id.in_(policy_ids)).all() if policy_ids else []
    watched = [row.asset_id for row in db.query(UserProgress).filter(
        UserProgress.user_id == user_id, UserProgress.progress_type == "video_watched").all() if row.asset_id]
    return {"user_id": user_id, "channel": channel,
            "playable_video_ids": [v.id for v in videos if not video_file_missing(v)],  # missing files cannot be watched
            "watched_asset_ids": watched}
