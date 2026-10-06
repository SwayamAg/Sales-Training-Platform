"""Lead pool management: CSV import, categorisation, and handing leads to learners."""
import csv
import io
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from .models import LEAD_PROFILE_FIELDS, Lead

INT_FIELDS = {"age": 30, "cibil_score": 700, "annual_income": 500000}


def categorize_lead(row: Dict[str, Any]) -> str:
    """Wealth segment from income, CIBIL, location and vehicle (unchanged from the monolith)."""
    income = int(row.get("annual_income", 0) or 0)
    location = str(row.get("location", "")).lower()
    occupation = str(row.get("family_profile", "")).lower()
    cibil = int(row.get("cibil_score", 0) or 0)
    vehicle = str(row.get("vehicle_profile", "")).lower()
    is_rural = "rural" in location or "village" in location or "tier 3" in location
    has_luxury_car = "luxury" in vehicle or "premium" in vehicle or "suv" in vehicle
    if income >= 10000000 or (has_luxury_car and cibil >= 750):
        return "Ultra HNI"
    if income >= 5000000 and not is_rural:
        return "Urban HNI Salaries" if "salari" in occupation else "Urban HNI"
    if income >= 4000000 and is_rural:
        return "Rural HNI"
    if income >= 1500000 or cibil >= 780:
        return "Affluent"
    if income >= 500000 or cibil >= 700:
        return "Emerging Affluent"
    return "Mass Market"


def parse_lead_csv(content: bytes, max_rows: int) -> Tuple[List[Lead], List[Dict[str, Any]]]:
    """Leads from a CSV, and the rows that were skipped with the reason.

    The monolith crashed (500) on the first non-numeric age or income and imported nothing."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], [{"row": 0, "error": "The file is not UTF-8 text (save it as CSV UTF-8)"}]
    leads, skipped = [], []
    for number, row in enumerate(csv.DictReader(io.StringIO(text)), start=2):  # row 1 is the header
        if len(leads) >= max_rows:
            skipped.append({"row": number, "error": f"Over the {max_rows}-row limit; split the file"})
            break
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if not row.get("name"):
            skipped.append({"row": number, "error": "Missing name"})
            continue
        try:
            numbers = {k: int(float(row[k].replace(",", ""))) if row.get(k) else default for k, default in INT_FIELDS.items()}
        except ValueError as exc:
            skipped.append({"row": number, "error": f"Not a number: {exc}"})
            continue
        values = {**row, **numbers}
        leads.append(Lead(
            name=values["name"][:120], masked_phone=(values.get("masked_phone") or "0000000000")[:40],
            age=numbers["age"], cibil_score=numbers["cibil_score"], annual_income=numbers["annual_income"],
            location=(values.get("location") or "Unknown")[:80], segment=(values.get("segment") or "Unknown")[:80],
            category=categorize_lead(values), family_profile=(values.get("family_profile") or "")[:160],
            intent=(values.get("intent") or "")[:120],
            **{f: values[f] for f in ("vehicle_profile", "epfo_status", "gst_registration", "vahan_no", "tier") if values.get(f)}))
    return leads, skipped


def give_leads(db: Session, leads: List[Lead], user_ids: List[int]) -> int:
    """Each learner gets every lead: pool leads are handed over, assigned ones are copied for them."""
    added = 0
    for uid in user_ids:
        for lead in leads:
            if lead.assigned_to_id is None:
                lead.assigned_to_id = uid
            elif lead.assigned_to_id != uid:
                db.add(Lead(**{f: getattr(lead, f) for f in LEAD_PROFILE_FIELDS}, assigned_to_id=uid))
            else:
                continue
            added += 1
    return added
