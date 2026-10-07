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


def demo_leads(count: int = 100) -> List[Lead]:
    """Practice leads for a brand-new install (moved from the monolith's seed_database)."""
    import random
    first_names = ["Aditi", "Rohan", "Sanjay", "Pooja", "Nikhil", "Farah", "Vikram", "Neha", "Manish", "Tara"]
    last_names = ["Rao", "Verma", "Nair", "Singh", "Mehta", "Ali", "Das", "Kapoor", "Jain", "Bose"]
    vehicles = ["Entry car owner", "SUV owner", "Sedan owner", "Hatchback owner", "Premium car owner", "Family car owner"]
    sources = ["Bank branch referral", "Website callback", "WhatsApp campaign", "Partner lead", "Renewal cross-sell",
               "Call-center enquiry"]
    needs = ["Family protection", "Loan protection", "Spouse cover conversation", "Return of premium curiosity",
             "Tax-season protection discussion", "Child-goal protection"]
    leads = []
    for index in range(count):
        first, last = first_names[index % 10], last_names[(index // 10) % 10]
        urban = index % 3 != 0
        vehicle = vehicles[index % len(vehicles)]
        cibil = random.randint(550, 850)
        income = random.randint(3, 150) * 100000
        occupation = random.choice(["Salaried Professional", "Business Owner", "Farmer", "Freelancer"])
        location = "Urban tier 1" if urban else "Rural Village"
        leads.append(Lead(
            name=f"{first} {last}", masked_phone=f"98*****{10 + (index % 90):02d}", age=24 + ((index * 7) % 39),
            cibil_score=cibil, annual_income=income,
            category=categorize_lead({"annual_income": income, "cibil_score": cibil, "location": location,
                                      "family_profile": occupation, "vehicle_profile": vehicle}),
            location=location, segment=f"{'Urban' if urban else 'Rural'} · {vehicle.split(' owner')[0]}",
            family_profile=occupation, intent=needs[index % len(needs)], vehicle_profile=vehicle, asset_signal="",
            lead_source=sources[(index * 3) % len(sources)], digital_signal="",
            confidence_level=["High", "Medium", "Low"][index % 3], inferred_need=needs[index % len(needs)],
            epfo_status=["Active", "Inactive", "Unknown"][index % 3], gst_registration="Yes" if index % 4 == 0 else "No",
            vahan_no=f"MH{12 + (index % 8):02d}AB{1000 + index}",
            tier="High" if cibil >= 750 else "Medium" if cibil >= 650 else "Low"))
    return leads
