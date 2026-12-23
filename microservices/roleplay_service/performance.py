"""Performance-based lead assignment: each learner's results decide whether they get leads, how many,
from which wealth segments, and which kind of lead suits their strengths.

Pure functions only (the data is fetched in matching.py), so every rule here is unit-tested.

1. Skill profile, 0-10, from the latest attempt at each assessment and the last 3 scored calls
   (Roleplay-section scenario calls and lead practice calls):
     product knowledge  = 40% MCQ accuracy + 20% True/False accuracy + 40% roleplay domain knowledge
     applied judgement  = scenario (written) question marks
     persuasion, empathy = 75% roleplay + 25% the AI's soft-skill score on the written answers
   A missing part is left out and the others re-weighted; a skill with no data is None.
   Levels: Strong >= 7, Developing 5-7, Weak < 5.
   Compliance: Hold if the latest call has a high-severity flag, Warning if any flag in the last 3, else Clean.
2. Gate: a passed assessment, at least one scored call, and compliance not on Hold.
3. Tier (by the average of the skills that have data): cap on open leads and the segments allowed.
4. Lead fit: strong skills pull matching lead types, weak ones push them away; customers 60+ need
   Clean compliance and empathy >= 6. Ties go to the learner holding the fewest open leads.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

STRONG, WEAK = 7.0, 5.0
SKILLS = ["product_knowledge", "judgement", "persuasion", "empathy"]
SKILL_LABEL = {"product_knowledge": "product knowledge", "judgement": "applied judgement",
               "persuasion": "persuasion", "empathy": "empathy"}
RECENT_CALLS = 3

STARTER_SEGMENTS = ["Mass Market", "Emerging Affluent"]
TIERS = [  # name, open-lead cap, segments it adds (each tier also gets every lower tier's)
    ("Starter", 5, STARTER_SEGMENTS),
    ("Silver", 10, ["Affluent"]),
    ("Gold", 15, ["Rural HNI", "Urban HNI", "Urban HNI Salaries"]),
    ("Platinum", 20, ["Ultra HNI"]),
]

# Lead types (one lead can be several)
COLD_SOURCES = {"website callback", "whatsapp campaign", "call-center enquiry", "call centre enquiry"}
COLD_NEEDS = {"return of premium curiosity", "tax-season protection discussion"}
FAMILY_NEEDS = {"family protection", "child-goal protection", "spouse cover conversation"}
NUMBERS_NEEDS = {"loan protection"}
WARM_SOURCES = {"bank branch referral", "renewal cross-sell"}
COMPLEX_OCCUPATIONS = ("business owner", "freelancer", "farmer")
TYPE_FOR_SKILL = {"persuasion": "cold", "empathy": "family", "product_knowledge": "numbers", "judgement": "complex"}
TYPE_LABEL = {"cold": "a cold or hesitant lead", "family": "a family-sensitive lead", "numbers": "a number-heavy lead",
              "complex": "a complex profile", "warm": "a warm, straightforward lead"}


def _avg(values: Iterable[Optional[float]]) -> Optional[float]:
    """Average of the values that are not None, to two decimal places (None if there are none)."""
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def _blend(parts: List[Tuple[Optional[float], float]]) -> Optional[float]:
    """Weighted mean of the parts that have data, re-weighted over those."""
    have = [(v, w) for v, w in parts if v is not None]
    if not have:
        return None
    return round(sum(v * w for v, w in have) / sum(w for _, w in have), 2)


def level(score: Optional[float]) -> str:
    """Name a skill score's level: Strong, Developing, Weak or No data."""
    if score is None:
        return "No data"
    return "Strong" if score >= STRONG else "Developing" if score >= WEAK else "Weak"


@dataclass
class Profile:
    """A learner's performance profile: skill scores, compliance, eligibility and lead tier."""
    user_id: int
    name: str = ""
    skills: Dict[str, Optional[float]] = field(default_factory=dict)
    parts: Dict[str, Any] = field(default_factory=dict)
    compliance: str = "Clean"
    passed_assessment: bool = False
    scored_calls: int = 0
    eligible: bool = False
    blockers: List[str] = field(default_factory=list)
    tier: Optional[str] = None
    cap: int = 0
    segments: List[str] = field(default_factory=list)

    @property
    def average(self) -> Optional[float]:
        """The average of the learner's skill scores."""
        return _avg(self.skills.get(s) for s in SKILLS)

    def strong(self) -> List[str]:
        """The skills the learner is strong in."""
        return [s for s in SKILLS if (self.skills.get(s) or 0) >= STRONG]

    def weak(self) -> List[str]:
        """The skills the learner is weak in."""
        return [s for s in SKILLS if self.skills.get(s) is not None and self.skills[s] < WEAK]

    def as_dict(self) -> Dict[str, Any]:
        """The profile as a dict for JSON."""
        return {"user_id": self.user_id, "name": self.name, "skills": self.skills,
                "levels": {s: level(self.skills.get(s)) for s in SKILLS}, "average": self.average,
                "parts": self.parts, "compliance": self.compliance, "passed_assessment": self.passed_assessment,
                "scored_calls": self.scored_calls, "eligible": self.eligible, "blockers": self.blockers,
                "tier": self.tier, "cap": self.cap, "segments": self.segments,
                "strengths": self.strong(), "weaknesses": self.weak()}


def latest_per_assessment(attempts: List[dict]) -> List[dict]:
    """Keep only each test's latest attempt."""
    latest: Dict[Any, dict] = {}
    for att in attempts:
        key = att.get("assessment_id")
        if key not in latest or (att.get("created_at") or "", att.get("id") or 0) > \
                (latest[key].get("created_at") or "", latest[key].get("id") or 0):
            latest[key] = att
    return list(latest.values())


def question_kind(q: dict) -> str:
    """A question's kind: 'mcq', 'truefalse' or 'scenario'."""
    kind = str(q.get("type") or q.get("question_type") or "").replace(" ", "").replace("/", "").lower()
    return "mcq" if kind == "mcq" else "truefalse" if kind == "truefalse" else "scenario"


def build_profile(user_id: int, attempts: List[dict], calls: List[dict], name: str = "") -> Profile:
    """attempts: this learner's assessment attempts (assessment-engine /export/attempts, admin view);
    calls: this learner's scored calls, any order, scores 0-10 and flag severities."""
    p = Profile(user_id=user_id, name=name)
    p.passed_assessment = any(a.get("passed") for a in attempts)

    marks: Dict[str, List[float]] = {"mcq": [], "truefalse": [], "scenario": []}
    soft_emp, soft_pers = [], []
    for att in latest_per_assessment(attempts):
        for q in att.get("questions") or []:
            earned = q.get("earned")
            if earned is None:
                earned = 1.0 if q.get("correct") else 0.0
            marks[question_kind(q)].append(float(earned))
        soft_emp.append(att.get("empathy_score"))
        soft_pers.append(att.get("persuasion_score"))
    acc = {k: (round(10 * sum(v) / len(v), 2) if v else None) for k, v in marks.items()}
    scen_emp = _avg(soft_emp)
    scen_pers = _avg(soft_pers)
    scen_emp = None if scen_emp is None else round(scen_emp / 10, 2)
    scen_pers = None if scen_pers is None else round(scen_pers / 10, 2)

    recent = sorted(calls, key=lambda c: c.get("at") or "", reverse=True)[:RECENT_CALLS]
    p.scored_calls = len(calls)
    rp = {k: _avg(c.get(k) for c in recent) for k in ("persuasion", "empathy", "domain_knowledge")}

    p.skills = {
        "product_knowledge": _blend([(acc["mcq"], 0.4), (acc["truefalse"], 0.2), (rp["domain_knowledge"], 0.4)]),
        "judgement": acc["scenario"],
        "persuasion": _blend([(rp["persuasion"], 0.75), (scen_pers, 0.25)]),
        "empathy": _blend([(rp["empathy"], 0.75), (scen_emp, 0.25)]),
    }
    p.parts = {"mcq": acc["mcq"], "true_false": acc["truefalse"], "scenario": acc["scenario"],
               "scenario_persuasion": scen_pers, "scenario_empathy": scen_emp,
               "roleplay_persuasion": rp["persuasion"], "roleplay_empathy": rp["empathy"],
               "roleplay_domain_knowledge": rp["domain_knowledge"], "calls_counted": len(recent)}

    if recent and "high" in (recent[0].get("flags") or []):
        p.compliance = "Hold"
    elif any(c.get("flags") for c in recent):
        p.compliance = "Warning"

    if not p.passed_assessment:
        p.blockers.append("Pass an assessment")
    if not p.scored_calls:
        p.blockers.append("Complete a scored roleplay call (100+ words)")
    if p.compliance == "Hold":
        p.blockers.append("Compliance hold: your latest call had a high-severity flag. Your next clean call lifts it")
    p.eligible = not p.blockers
    if p.eligible:
        _set_tier(p)
    return p


def _set_tier(p: Profile) -> None:
    """Set the learner's lead tier (Platinum, Gold, ...) and how many leads they can get."""
    avg = p.average or 0
    s = p.skills
    clean = p.compliance == "Clean"
    if avg >= 8 and (s.get("product_knowledge") or 0) >= 8 and (s.get("judgement") or 0) >= 8 and clean:
        name = "Platinum"
    elif avg >= 7 and not p.weak() and clean:
        name = "Gold"
    elif avg >= 5.5:
        name = "Silver"
    else:
        name = "Starter"
    p.tier = name
    segments: List[str] = []
    for tier, cap, adds in TIERS:
        segments += adds
        if tier == name:
            p.cap = cap
            break
    p.segments = segments


def lead_types(lead: Any) -> List[str]:
    """The kinds of lead this is (high value, cautious, young, ...), used to match leads to learners."""
    need = str(getattr(lead, "inferred_need", "") or getattr(lead, "intent", "") or "").lower()
    source = str(getattr(lead, "lead_source", "") or "").lower()
    confidence = str(getattr(lead, "confidence_level", "") or "").lower()
    occupation = str(getattr(lead, "occupation", "") or "").lower()
    location = str(getattr(lead, "location", "") or "").lower()
    age = getattr(lead, "age", 0) or 0
    income = getattr(lead, "annual_income", 0) or 0
    cibil = getattr(lead, "cibil_score", 0) or 0
    types = []
    if confidence == "low" or source in COLD_SOURCES or need in COLD_NEEDS:
        types.append("cold")
    if need in FAMILY_NEEDS or age >= 50:
        types.append("family")
    if need in NUMBERS_NEEDS or source == "renewal cross-sell":
        types.append("numbers")
    if (any(o in occupation for o in COMPLEX_OCCUPATIONS) or "rural" in location or "village" in location
            or (cibil and cibil < 650 and income >= 1_500_000)):
        types.append("complex")
    if confidence == "high" and source in WARM_SOURCES:
        types.append("warm")
    return types


def fit(profile: Profile, lead: Any) -> Tuple[Optional[float], str]:
    """How well a lead suits the learner (higher is better) and why; None when the learner may not have it."""
    if getattr(lead, "wealth_segment", None) not in profile.segments:
        return None, ""
    if (getattr(lead, "age", 0) or 0) >= 60 and (profile.compliance != "Clean" or (profile.skills.get("empathy") or 0) < 6):
        return None, ""
    types = lead_types(lead)
    strong, weak = profile.strong(), profile.weak()
    weak_types = {TYPE_FOR_SKILL[s] for s in weak}
    # steer away: a lead whose only types are ones the learner is weak at is not given (warm leads always are)
    typed = [t for t in types if t != "warm"]
    if typed and "warm" not in types and all(t in weak_types for t in typed):
        return None, ""
    score, reasons = 1.0, []
    for skill in strong:
        if TYPE_FOR_SKILL[skill] in types:
            score += 2
            reasons.append(f"your strong {SKILL_LABEL[skill]} ({TYPE_LABEL[TYPE_FOR_SKILL[skill]]})")
    score -= sum(1 for t in typed if t in weak_types)
    if not strong and "warm" in types:
        score += 2
        reasons.append("building experience (a warm, straightforward lead)")
    # the higher segments the tier unlocked come first among equals
    order = [seg for _, _, adds in TIERS for seg in adds]
    score += 0.1 * order.index(lead.wealth_segment) / len(order)
    if reasons:
        why = "Matched to " + " and ".join(reasons)
    else:
        why = f"Within your {profile.tier} tier ({lead.wealth_segment})"
    return round(score, 3), why


def plan(pool: List[Any], profiles: List[Profile], open_load: Dict[int, int]) -> Tuple[List[Tuple[Any, int, str]], Dict[str, Any]]:
    """Hand pool leads to eligible learners in rounds: each round, the learner with the fewest open leads
    (ties: lowest id) takes their best-fitting lead still free, until nobody can take one.
    open_load (leads each learner holds and has not yet practised) is updated as leads are planned."""
    taken = set()
    learners = [p for p in profiles if p.eligible]
    ranked: Dict[int, List[Tuple[float, int, Any, str]]] = {}
    for p in learners:  # each learner's candidates, best first (ties: lowest lead id)
        options = []
        for lead in pool:
            score, why = fit(p, lead)
            if score is not None:
                options.append((-score, lead.id, lead, why))
        options.sort(key=lambda o: (o[0], o[1]))
        ranked[p.user_id] = options
    cursor = {p.user_id: 0 for p in learners}
    assigned: List[Tuple[Any, int, str]] = []
    given: Dict[int, int] = {}
    active = {p.user_id: p for p in learners}
    while active:
        uid = min(active, key=lambda u: (open_load.get(u, 0), u))
        p = active[uid]
        options, i = ranked[uid], cursor[uid]
        while i < len(options) and options[i][1] in taken:
            i += 1
        cursor[uid] = i
        if open_load.get(uid, 0) >= p.cap or i >= len(options):
            del active[uid]
            continue
        _, lead_id, lead, why = options[i]
        taken.add(lead_id)
        assigned.append((lead, uid, why))
        open_load[uid] = open_load.get(uid, 0) + 1
        given[uid] = given.get(uid, 0) + 1
    return assigned, {"assigned": len(assigned), "pool": len(pool), "per_learner": given}
