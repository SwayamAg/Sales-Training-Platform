import json
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from .database import get_db
from .models import Team, User, LearningAsset, Policy
from .schemas import TeamCreate, TeamOut, AssetAssignRequest
from .services import json_id_list, resolve_target_user_ids
from typing import List, Dict, Any

router = APIRouter()

@router.get("/api/admin/teams", response_model=List[TeamOut])
def get_teams(db: Session = Depends(get_db)):
    return db.query(Team).all()

@router.post("/api/admin/teams", response_model=TeamOut)
def create_team(team: TeamCreate, db: Session = Depends(get_db)):
    new_team = Team(name=team.name, channel=team.channel, description=team.description)
    db.add(new_team)
    db.commit()
    db.refresh(new_team)
    return new_team

@router.delete("/api/admin/teams/{team_id}")
def delete_team(team_id: int, db: Session = Depends(get_db)):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    team.members.clear()
    db.delete(team)
    db.commit()
    return {"status": "success"}

@router.put("/api/admin/teams/{team_id}/members")
def assign_team_members(team_id: int, user_ids: List[int] = Body(...), db: Session = Depends(get_db)):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    users = db.query(User).filter(User.id.in_(user_ids)).all()
    team.members = users
    db.commit()
    return {"status": "success", "members_count": len(team.members)}



@router.post("/api/admin/assets/assign")
def assign_assets(req: AssetAssignRequest, db: Session = Depends(get_db)):
    asset = db.get(LearningAsset, req.asset_id) if req.asset_id else None
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    user_ids = resolve_target_user_ids(db, req.channel, req.team_id, req.user_id, req.user_ids)
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    current = json_id_list(asset.assigned_to_users)
    asset.assigned_to_users = json.dumps(list(dict.fromkeys(current + user_ids)))
    db.commit()
    return {"status": "success", "assigned_count": len(json_id_list(asset.assigned_to_users))}


@router.put("/api/admin/policies/{policy_id}/assign")
def assign_policy(policy_id: int, payload: AssetAssignRequest, db: Session = Depends(get_db)):
    policy = db.get(Policy, policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    user_ids = resolve_target_user_ids(db, payload.channel, payload.team_id, payload.user_id, payload.user_ids)
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")
    current = json_id_list(policy.assigned_to_users)
    policy.assigned_to_users = json.dumps(list(dict.fromkeys(current + user_ids)))
    db.commit()
    return {"status": "success", "assigned_count": len(json_id_list(policy.assigned_to_users))}
