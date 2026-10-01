import csv
import io
import json
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from .database import get_db
from .models import Team, User, Lead, LearningAsset, Policy
from .schemas import TeamCreate, TeamOut, LeadAssignRequest, AssetAssignRequest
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

@router.post("/api/admin/leads/bulk-assign")
def bulk_assign_leads(req: LeadAssignRequest, db: Session = Depends(get_db)):
    original_leads = db.query(Lead).filter(Lead.id.in_(req.lead_ids)).all()
    if not original_leads:
        return {"status": "no leads found"}
    
    users = []
    if req.user_id:
        u = db.query(User).filter(User.id == req.user_id).first()
        if u: users.append(u)
    elif req.team_id:
        team = db.query(Team).filter(Team.id == req.team_id).first()
        if team:
            users = team.members
    elif req.channel:
        users = db.query(User).filter(User.channel == req.channel).all()
        
    if not users:
        return {"status": "no users found to assign"}
        
    added = 0
    for user in users:
        for lead in original_leads:
            new_lead = Lead(
                name=lead.name,
                masked_phone=lead.masked_phone,
                age=lead.age,
                cibil_score=lead.cibil_score,
                annual_income=lead.annual_income,
                location=lead.location,
                segment=lead.segment,
                category=lead.category,
                family_profile=lead.family_profile,
                intent=lead.intent,
                assigned_to_id=user.id
            )
            db.add(new_lead)
            added += 1
            
    db.commit()
    return {"status": "success", "assignments_created": added}

@router.post("/api/admin/assets/assign")
def assign_assets(req: AssetAssignRequest, db: Session = Depends(get_db)):
    asset = db.query(LearningAsset).filter(LearningAsset.id == req.asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
        
    users = []
    if req.user_id:
        users.append(req.user_id)
    elif req.team_id:
        team = db.query(Team).filter(Team.id == req.team_id).first()
        if team:
            users.extend([u.id for u in team.members])
    elif req.channel:
        channel_users = db.query(User).filter(User.channel == req.channel).all()
        users.extend([u.id for u in channel_users])
        
    if not users:
        return {"status": "no users found to assign"}
        
    current_assigned = []
    if asset.assigned_to_users:
        try:
            current_assigned = json.loads(asset.assigned_to_users)
        except:
            current_assigned = []
            
    for uid in users:
        if uid not in current_assigned:
            current_assigned.append(uid)
            
    asset.assigned_to_users = json.dumps(current_assigned)
    db.commit()
    
    return {"status": "success", "assigned_count": len(current_assigned)}

@router.put("/api/admin/policies/{policy_id}/archive")
def archive_policy(policy_id: int, db: Session = Depends(get_db)):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy.approval_status = "Archived"
    db.commit()
    return {"status": "success"}

@router.put("/api/admin/policies/{policy_id}/assign")
def assign_policy(policy_id: int, payload: AssetAssignRequest, db: Session = Depends(get_db)):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    
    existing = []
    if policy.assigned_to_users:
        import json
        try:
            existing = json.loads(policy.assigned_to_users)
        except:
            pass
            
    users_to_add = []
    if payload.user_id:
        users_to_add.append(payload.user_id)
        
    if payload.team_id:
        from .models import Team
        team = db.get(Team, payload.team_id)
        if team:
            users_to_add.extend([u.id for u in team.members])
            
    if payload.channel:
        from .models import User
        channel_users = db.query(User).filter(User.channel == payload.channel).all()
        users_to_add.extend([u.id for u in channel_users])
            
    existing.extend(users_to_add)
    import json
    policy.assigned_to_users = json.dumps(list(set(existing)))
    db.commit()
    return {"status": "success"}
