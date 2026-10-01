import csv
import io
import json
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from .database import get_db
from .models import Team, User, Lead, LearningAsset, Policy
from .schemas import TeamCreate, TeamOut, LeadAssignRequest, AssetAssignRequest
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

def categorize_lead(row: dict) -> str:
    income = int(row.get("annual_income", 0) or 0)
    location = row.get("location", "").lower()
    occupation = row.get("family_profile", "").lower()
    cibil = int(row.get("cibil_score", 0) or 0)
    vehicle = row.get("vehicle_profile", "").lower()
    
    is_rural = "rural" in location or "village" in location or "tier 3" in location
    has_luxury_car = "luxury" in vehicle or "premium" in vehicle or "suv" in vehicle

    if income >= 10000000 or (has_luxury_car and cibil >= 750):
        return "Ultra HNI"
    
    if income >= 5000000 and not is_rural:
        if "salari" in occupation:
            return "Urban HNI Salaries"
        return "Urban HNI"
        
    if income >= 4000000 and is_rural:
        return "Rural HNI"

    if income >= 1500000 or cibil >= 780:
        return "Affluent"
    
    if income >= 500000 or cibil >= 700:
        return "Emerging Affluent"
        
    return "Mass Market"

@router.post("/api/admin/leads/bulk-upload")
async def bulk_upload_leads(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    text = content.decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))
    
    leads_added = 0
    for row in reader:
        category = categorize_lead(row)
        lead = Lead(
            name=row.get("name", "Unknown"),
            masked_phone=row.get("masked_phone", "0000000000"),
            age=int(row.get("age", 30) or 30),
            cibil_score=int(row.get("cibil_score", 700) or 700),
            annual_income=int(row.get("annual_income", 500000) or 500000),
            location=row.get("location", "Unknown"),
            segment=row.get("segment", "Unknown"),
            category=category,
            family_profile=row.get("family_profile", ""),
            intent=row.get("intent", ""),
        )
        db.add(lead)
        leads_added += 1
    db.commit()
    return {"status": "success", "leads_added": leads_added}

# Profile columns copied onto each learner's practice copy of a lead
LEAD_COPY_FIELDS = [c.name for c in Lead.__table__.columns if c.name not in ("id", "assigned_to_id")]


@router.post("/api/admin/leads/bulk-assign")
def bulk_assign_leads(req: LeadAssignRequest, db: Session = Depends(get_db)):
    """Give each target learner their own practice copy of every selected lead."""
    lead_ids = req.lead_ids or ([req.lead_id] if req.lead_id else [])
    original_leads = db.query(Lead).filter(Lead.id.in_(lead_ids)).all()
    if not original_leads:
        raise HTTPException(status_code=404, detail="No leads found")

    user_ids = resolve_target_user_ids(db, req.channel, req.team_id, req.user_id, req.user_ids)
    if not user_ids:
        raise HTTPException(status_code=400, detail="No active learners match this assignment")

    added = 0
    for uid in user_ids:
        for lead in original_leads:
            if lead.assigned_to_id is None:
                # Unassigned pool lead: hand the lead itself to the first learner
                lead.assigned_to_id = uid
            elif lead.assigned_to_id != uid:
                db.add(Lead(**{f: getattr(lead, f) for f in LEAD_COPY_FIELDS}, assigned_to_id=uid))
            else:
                continue
            added += 1

    db.commit()
    return {"status": "success", "assignments_created": added, "learners": len(user_ids)}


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
