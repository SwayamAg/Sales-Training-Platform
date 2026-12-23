"""Admin routes for assigning learning assets and policies to learners."""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from .database import get_db
from .models import LearningAsset, Policy
from .schemas import AssetAssignRequest
from .services import json_id_list, resolve_target_user_ids

router = APIRouter()

@router.post("/api/admin/assets/assign")
def assign_assets(req: AssetAssignRequest, db: Session = Depends(get_db)):
    """Assign a learning asset to the learners matched by channel, team or user ids (adds to existing ones)."""
    asset = db.get(LearningAsset, req.asset_id) if req.asset_id else None
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    user_ids = resolve_target_user_ids(req.channel, req.team_id, req.user_id, req.user_ids)
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    current = json_id_list(asset.user_ids)
    asset.user_ids = json.dumps(list(dict.fromkeys(current + user_ids)))
    db.commit()
    return {"status": "success", "assigned_count": len(json_id_list(asset.user_ids))}


@router.put("/api/admin/policies/{policy_id}/assign")
def assign_policy(policy_id: int, payload: AssetAssignRequest, db: Session = Depends(get_db)):
    """Assign a policy to the learners matched by channel, team or user ids (adds to existing ones)."""
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    user_ids = resolve_target_user_ids(payload.channel, payload.team_id, payload.user_id, payload.user_ids)
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    current = json_id_list(policy.user_ids)
    policy.user_ids = json.dumps(list(dict.fromkeys(current + user_ids)))
    db.commit()
    return {"status": "success", "assigned_count": len(json_id_list(policy.user_ids))}
