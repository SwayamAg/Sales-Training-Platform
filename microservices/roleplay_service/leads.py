"""Lead pool management: CSV import, wealth segment, and handing leads to learners by hand or by
assignment rules."""
import csv
import io
from typing import Any, Dict, Iterable, List, Tuple

from sqlalchemy.orm import Session

from .models import LEAD_PROFILE_FIELDS, Lead

INT_FIELDS = {"age": 30, "cibil_score": 700, "annual_income": 500000, "gst_value": 0, "vehicle_value": 0, "liabilities": 0}

WEALTH_SEGMENTS = ["Ultra HNI", "Urban HNI", "Urban HNI Salaries", "Rural HNI", "Affluent", "Emerging Affluent", "Mass Market"]

# How each wealth signal counts towards the income a lead is assessed on (rupees in, rupees out)
GST_SHARE = 0.10        # 10% of yearly GST turnover: the business's typical net margin
VEHICLE_SHARE = 0.20    # 20% of the value of the vehicles owned: a lifestyle signal of unreported income
LIABILITY_SHARE = 0.15  # 15% of outstanding loans and liabilities: about a year of repayments, taken off

RURAL_HNI_FROM = 2000000  # ₹20 L (was ₹40 L): rural HNIs earn less on paper than urban ones
URBAN_HNI_FROM = 5000000
ULTRA_HNI_FROM = 10000000

# The lead sheet's columns are the database's own names; these spoken-style headers are accepted too
CSV_COLUMNS = ["name", "masked_phone", "age", "annual_income", "gst_value", "vehicle_value", "liabilities",
               "cibil_score", "location", "occupation", "intent", "vehicle_profile", "lead_source",
               "epfo_status", "gst_registration", "vahan_no", "tier"]
CSV_ALIASES = {
    "phone": "masked_phone", "mobile": "masked_phone", "income": "annual_income", "annual income": "annual_income",
    "gst": "gst_value", "gst value": "gst_value", "gst turnover": "gst_value", "gst_turnover": "gst_value",
    "vehicle value": "vehicle_value", "vehicle": "vehicle_profile", "car": "vehicle_profile",
    "liability": "liabilities", "loans": "liabilities", "loan": "liabilities", "loan/liability": "liabilities",
    "loan_liability": "liabilities", "outstanding loans": "liabilities", "cibil": "cibil_score",
    "cibil score": "cibil_score", "family_profile": "occupation", "source": "lead_source", "lead source": "lead_source",
}


def _rupees(value: Any) -> int:
    """Parse a rupee amount (commas allowed) as a whole number; 0 if it is not a number."""
    try:
        return int(float(str(value or 0).replace(",", "")))
    except ValueError:
        return 0


def assessed_income(row: Dict[str, Any]) -> int:
    """The income a lead is segmented on: declared income, plus a share of GST turnover and of vehicle
    value, minus a share of loans and liabilities (never below zero)."""
    value = (_rupees(row.get("annual_income")) + GST_SHARE * _rupees(row.get("gst_value"))
             + VEHICLE_SHARE * _rupees(row.get("vehicle_value")) - LIABILITY_SHARE * _rupees(row.get("liabilities")))
    return max(0, int(round(value)))


def wealth_segment_of(row: Dict[str, Any]) -> str:
    """Wealth segment from the assessed income (rural leads have a lower HNI line, ₹20 L).

    CIBIL score is not part of the segment: the monolith's version used it and the car type, so an SUV
    owner with CIBIL 750 on ₹18 L came out 'Ultra HNI'. Vehicles now count by their value instead."""
    income = assessed_income(row)
    location = str(row.get("location", "")).lower()
    occupation = str(row.get("occupation") or row.get("family_profile") or "").lower()
    is_rural = "rural" in location or "village" in location or "tier 3" in location
    if income >= ULTRA_HNI_FROM:
        return "Ultra HNI"
    if income >= URBAN_HNI_FROM and not is_rural:
        return "Urban HNI Salaries" if "salari" in occupation else "Urban HNI"
    if income >= RURAL_HNI_FROM and is_rural:
        return "Rural HNI"
    if income >= 1500000:
        return "Affluent"
    if income >= 500000:
        return "Emerging Affluent"
    return "Mass Market"


def csv_template() -> str:
    """The lead sheet: a header row with the database column names, and one example row."""
    example = {"name": "Ramesh Patil", "masked_phone": "98*****21", "age": 44, "annual_income": 1800000,
               "gst_value": 3000000, "vehicle_value": 1000000, "liabilities": 0, "cibil_score": 760,
               "location": "Rural Village", "occupation": "Business Owner", "intent": "Family protection",
               "vehicle_profile": "SUV owner", "lead_source": "Bank branch referral", "epfo_status": "Unknown",
               "gst_registration": "Yes", "vahan_no": "MH12AB1234", "tier": "High"}
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerow(example)
    return out.getvalue()


def rule_matches(rule: Dict[str, Any], lead: Lead) -> bool:
    """A rule matches when the lead is in one of its wealth segments (an empty list matches any)."""
    return not rule["wealth_segments"] or lead.wealth_segment in rule["wealth_segments"]


def plan_assignment(leads: Iterable[Lead], rules: List[Dict[str, Any]], learners: Dict[int, List[int]],
                    load: Dict[int, int]) -> Tuple[List[Tuple[Lead, int]], Dict[str, Any]]:
    """Which learner each unassigned lead goes to, and a report per rule.

    Rules are tried in order; the first active one that matches the lead decides. The lead goes to
    that rule's learner holding the fewest leads (ties: lowest id), skipping anyone at the rule's
    max_per_learner. `learners` maps rule id to its learner ids; `load` is leads held per learner
    and is updated as leads are planned."""
    report = {r["id"]: {"rule_id": r["id"], "name": r["name"], "matched": 0, "assigned": 0,
                        "learners": len(learners.get(r["id"], [])), "full": 0} for r in rules}
    plan, unmatched = [], 0
    active = [r for r in rules if r["active"]]
    for lead in leads:
        rule = next((r for r in active if rule_matches(r, lead)), None)
        if rule is None:
            unmatched += 1
            continue
        entry = report[rule["id"]]
        entry["matched"] += 1
        cap = rule.get("max_per_learner") or 0
        open_ = [u for u in learners.get(rule["id"], []) if not cap or load.get(u, 0) < cap]
        if not open_:
            entry["full"] += 1
            continue
        user_id = min(open_, key=lambda u: (load.get(u, 0), u))
        load[user_id] = load.get(user_id, 0) + 1
        plan.append((lead, user_id))
        entry["assigned"] += 1
    return plan, {"assigned": len(plan), "unmatched": unmatched, "rules": list(report.values())}


def parse_lead_csv(content: bytes, max_rows: int) -> Tuple[List[Lead], List[Dict[str, Any]]]:
    """Leads from a CSV, and the rows that were skipped with the reason.

    FUTURE: leads arrive as CSV uploads. Pulling them from the bank's CRM / lead system through its API
    (with a scheduled sync) would keep them current and remove manual uploads.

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
        row = {CSV_ALIASES.get(k.strip().lower(), k.strip().lower().replace(" ", "_")): (v or "").strip()
               for k, v in row.items() if k}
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
            gst_value=numbers["gst_value"], vehicle_value=numbers["vehicle_value"], liabilities=numbers["liabilities"],
            location=(values.get("location") or "Unknown")[:80], profile_tag=(values.get("profile_tag") or values.get("segment") or "Unknown")[:80],
            wealth_segment=wealth_segment_of(values), occupation=(values.get("occupation") or "")[:160],
            intent=(values.get("intent") or "")[:120],
            **{f: values[f] for f in ("vehicle_profile", "epfo_status", "gst_registration", "vahan_no", "tier") if values.get(f)}))
    return leads, skipped


def give_leads(db: Session, leads: List[Lead], user_ids: List[int]) -> int:
    """Each learner gets every lead: pool leads are handed over, assigned ones are copied for them."""
    added = 0
    for uid in user_ids:
        for lead in leads:
            if lead.user_id is None:
                lead.user_id = uid
            elif lead.user_id != uid:
                db.add(Lead(**{f: getattr(lead, f) for f in LEAD_PROFILE_FIELDS}, user_id=uid))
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
        gst = random.randint(10, 300) * 100000 if occupation == "Business Owner" else 0
        vehicle_value = {"Entry car owner": 500000, "Hatchback owner": 600000, "Family car owner": 900000,
                         "Sedan owner": 1400000, "SUV owner": 2200000, "Premium car owner": 6000000}[vehicle]
        loans = random.choice([0, 0, 500000, 1500000, 3500000, 8000000])
        wealth = {"annual_income": income, "gst_value": gst, "vehicle_value": vehicle_value, "liabilities": loans}
        leads.append(Lead(
            name=f"{first} {last}", masked_phone=f"98*****{10 + (index % 90):02d}", age=24 + ((index * 7) % 39),
            cibil_score=cibil, annual_income=income, gst_value=gst, vehicle_value=vehicle_value, liabilities=loans,
            wealth_segment=wealth_segment_of({**wealth, "location": location, "occupation": occupation}),
            location=location, profile_tag=f"{'Urban' if urban else 'Rural'} · {vehicle.split(' owner')[0]}",
            occupation=occupation, intent=needs[index % len(needs)], vehicle_profile=vehicle, asset_signal="",
            lead_source=sources[(index * 3) % len(sources)], digital_signal="",
            confidence_level=["High", "Medium", "Low"][index % 3], inferred_need=needs[index % len(needs)],
            epfo_status=["Active", "Inactive", "Unknown"][index % 3], gst_registration="Yes" if index % 4 == 0 else "No",
            vahan_no=f"MH{12 + (index % 8):02d}AB{1000 + index}",
            tier="High" if cibil >= 750 else "Medium" if cibil >= 650 else "Low"))
    return leads
