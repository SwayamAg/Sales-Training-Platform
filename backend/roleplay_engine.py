"""AI Customer Simulation & Sequential Evaluation Engine for Insurance Sales Training.

Features:
- Realistic insurance personas with progressive reveal and natural objections.
- Strictly sequential LLM calls to prevent concurrent load on 8GB Mac.
- 3 distinct rubric evaluation dimensions: Empathy, Persuasion, Product Knowledge.
- Deterministic backend calculation: dimension_score = sum(weight * rating / 5 * 100).
- Evidence quote verification against actual transcript.
- Local RAG claim verification and critical misinformation flagging.
- Turn-by-turn suggested better responses.
"""
import difflib
import json
import logging
import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from .llm_provider import get_llm_provider, LLMError
from .models import RoleplayScenario, RoleplaySession, RoleplayMessage, RoleplayEvaluation
from .rag import get_rag_service

logger = logging.getLogger("roleplay_engine")

# ─── RUBRIC DEFINITIONS & WEIGHTS ──────────────────────────────────────────────

EMPATHY_WEIGHTS = {
    "active_listening": 0.25,
    "emotional_acknowledgement": 0.20,
    "needs_discovery": 0.25,
    "respect_autonomy": 0.15,
    "adaptive_responses": 0.15,
}

PERSUASION_WEIGHTS = {
    "needs_to_benefits_alignment": 0.30,
    "objection_handling": 0.25,
    "value_communication": 0.20,
    "evidence_based_reasoning": 0.15,
    "appropriate_next_step": 0.10,
}

PRODUCT_KNOWLEDGE_WEIGHTS = {
    "factual_accuracy": 0.35,
    "relevant_features_and_benefits": 0.25,
    "exclusions_limitations_eligibility": 0.25,
    "clarity_of_explanations": 0.15,
}

# Dimension weights for overall score (must sum to 1.0)
DIMENSION_WEIGHTS = {
    "empathy": 0.30,
    "persuasion": 0.35,
    "product_knowledge": 0.35,
}


def calculate_dimension_score(ratings: dict[str, int | None], weights: dict[str, float]) -> float:
    """Deterministic score calculation: sum(metric_weight * metric_score / 5 * 100).

    An unassessable metric (rating None: the call was too short to show it) earns nothing."""
    assert abs(sum(weights.values()) - 1.0) < 1e-4, f"Weights must sum to 1.0, got {sum(weights.values())}"
    score = 0.0
    for key, weight in weights.items():
        rating = ratings.get(key)
        if rating is None:
            continue
        rating = int(rating)
        # Strictly clamp rating to 0-5
        clamped_rating = max(0, min(5, rating))
        score += weight * (clamped_rating / 5.0) * 100.0
    return round(score, 1)


def verify_quote_in_transcript(quote: str, agent_messages: list[str]) -> bool:
    """Check if the quoted text actually appears in the trainee's messages."""
    if not quote or not quote.strip():
        return False
    q_clean = re.sub(r"[^\w\s]", "", quote.lower()).strip()
    if not q_clean or len(q_clean.split()) < 2:
        return False

    for msg in agent_messages:
        m_clean = re.sub(r"[^\w\s]", "", msg.lower()).strip()
        if q_clean in m_clean or m_clean in q_clean:
            return True
        # Fuzzy match for minor transcription differences
        matcher = difflib.SequenceMatcher(None, q_clean, m_clean)
        if matcher.quick_ratio() > 0.70 or matcher.find_longest_match(0, len(q_clean), 0, len(m_clean)).size > len(q_clean) * 0.75:
            return True
    return False


# ─── SEED SCENARIOS ───────────────────────────────────────────────────────────

DEFAULT_SCENARIOS = [
    {
        "id": 1,
        "title": "Young Tech Professional with Dependent Family",
        "category": "Term Life",
        "difficulty": "Beginner",
        "customer_name": "Priya Sharma",
        "customer_age": 32,
        "customer_occupation": "Senior Software Engineer at IT MNC",
        "customer_location": "Bengaluru",
        "annual_income": 1800000,
        "gst_value": 0,
        "vehicle_value": 900000,
        "liabilities": 5500000,
        "existing_coverage": "₹10 Lakh corporate group cover provided by employer only",
        "financial_goals": "Daughter's higher education fund & securing family against home loan EMI of ₹45,000/month",
        "concerns": "Believes employer cover is already sufficient; feels insurance is unnecessary expense right now",
        "objections_json": json.dumps([
            "My company already gives ₹10 Lakhs group cover, why do I need an individual policy?",
            "I already have a heavy home loan EMI of ₹45k, cannot afford more monthly expenses.",
            "Can I get money back if I survive the term?",
        ]),
        "learning_objectives_json": json.dumps([
            "Explain vulnerability of relying solely on employer insurance upon job change",
            "Calculate income replacement requirement (10-15x annual income = ₹2 Crores)",
            "Explain low premium cost of pure term life compared to loan risk",
        ]),
        "initial_message": "Hello? Yes, Priya here. Who is this? I'm between meetings, please make it quick.",
    },
    {
        "id": 2,
        "title": "Skeptical Business Owner Seeking 'Return of Money'",
        "category": "Term Life & ROP",
        "difficulty": "Intermediate",
        "customer_name": "Rajesh Verma",
        "customer_age": 46,
        "customer_occupation": "Auto Spare Parts Trader & Business Owner",
        "customer_location": "Pune",
        "annual_income": 2600000,
        "gst_value": 24000000,
        "vehicle_value": 1800000,
        "liabilities": 2500000,
        "existing_coverage": "₹5 Lakh traditional LIC endowment policy taken 12 years ago",
        "financial_goals": "Children's upcoming college admissions in 2-4 years & retirement security",
        "concerns": "Dislikes paying for pure term insurance ('money is wasted if nothing happens to me'); wants maturity payout",
        "objections_json": json.dumps([
            "If I don't die, you keep all my money. Why shouldn't I just put it in a mutual fund or fixed deposit?",
            "Insurance claims get rejected on small technicalities, how can I trust Canara HSBC?",
            "₹5 Lakh policy is already running, why do I need more?",
        ]),
        "learning_objectives_json": json.dumps([
            "Overcome the 'wasted money' objection by contrasting Pure Term vs Return of Premium (ROP)",
            "Explain inflation impact: ₹5 Lakh cover from 2012 cannot fund 2 college educations today",
            "Address claim settlement track record and Section 45 of Insurance Act",
        ]),
        "initial_message": "Haan boliye, Rajesh speaking. Look, if this is about an insurance policy, I already have one. What is special?",
    },
    {
        "id": 3,
        "title": "Senior Pre-Retiree Concerned About Health & Exclusions",
        "category": "Retirement & Protection",
        "difficulty": "Advanced",
        "customer_name": "Amit Patel",
        "customer_age": 55,
        "customer_occupation": "General Manager in Manufacturing Firm",
        "customer_location": "Ahmedabad",
        "annual_income": 3400000,
        "gst_value": 0,
        "vehicle_value": 2800000,
        "liabilities": 0,
        "existing_coverage": "₹25 Lakh term cover expiring at age 60",
        "financial_goals": "Guaranteed retirement income & legacy planning without medical dispute risks",
        "concerns": "Mild hypertension, worried about high loading charges, medical test rejection, and hidden claim exclusions",
        "objections_json": json.dumps([
            "At 55 with blood pressure history, your company will either reject me or charge an exorbitant premium.",
            "What if I take the policy and my family gets denied the claim because of a health clause?",
            "My existing policy ends at 60, does Canara HSBC cover me till age 75 or 85?",
        ]),
        "learning_objectives_json": json.dumps([
            "Transparently explain medical underwriting and importance of full health disclosure",
            "Explain waiting periods, 12-month suicide exclusion, and 30-day grace period accurately",
            "Present extended term coverage up to age 80/85 and Critical Illness rider options",
        ]),
        "initial_message": "Hello. Amit Patel here. I received a message regarding retirement and life cover. Is this a personalized call?",
    },
    {
        "id": 4,
        "title": "First-Time Buyer: Tax Saving & Early Advantage",
        "category": "Term Life",
        "difficulty": "Beginner",
        "customer_name": "Sunita Mehta",
        "customer_age": 28,
        "customer_occupation": "Marketing Communications Consultant",
        "customer_location": "Delhi NCR",
        "annual_income": 1100000,
        "gst_value": 2200000,
        "vehicle_value": 600000,
        "liabilities": 400000,
        "existing_coverage": "No personal life insurance coverage",
        "financial_goals": "Tax saving for this financial year & building emergency security",
        "concerns": "Feels 28 is too young to think about death; confused about Section 80C vs 10(10D)",
        "objections_json": json.dumps([
            "I'm only 28, why should I buy life insurance now? I can look at it in my late 30s.",
            "Can I save tax under 80C with this? My CA says I need to exhaust my ₹1.5 Lakh limit.",
            "What happens if I miss a premium payment when I change jobs?",
        ]),
        "learning_objectives_json": json.dumps([
            "Explain 'Why Buying Early Matters' (locking in lower premium for 30+ years)",
            "Clarify Section 80C tax deduction limit (up to ₹1.5 Lakhs) and Section 10(10D) tax-free payout",
            "Explain 30-day grace period and policy revival guidelines",
        ]),
        "initial_message": "Hello? Yes, Sunita speaking. Who's this?",
    },
]


WEALTH_FIELDS = ("gst_value", "vehicle_value", "liabilities")


def seed_scenarios(db: Session) -> None:
    """Seed the roleplay_scenarios table with realistic customer scenarios. Presets stored before personas had
    GST turnover, vehicle value and liabilities get those figures (and lose the old family and budget)."""
    for s_data in DEFAULT_SCENARIOS:
        existing = db.get(RoleplayScenario, s_data["id"])
        if not existing:
            db.add(RoleplayScenario(**s_data))
        elif not any(getattr(existing, f) for f in WEALTH_FIELDS):
            for f in WEALTH_FIELDS:
                setattr(existing, f, s_data[f])
    db.commit()


def lakh_text(value: int) -> str:
    """Format rupees as 'Rs X Lakh', or 'Rs X Crore' from one crore up (with the rupee sign)."""
    value = int(value or 0)
    return f"₹{value / 10000000:.1f} Crore".replace(".0 Crore", " Crore") if value >= 10000000 else f"₹{round(value / 100000)} Lakh"


# ─── CUSTOMER SIMULATION PROMPT ───────────────────────────────────────────────

def build_customer_system_prompt(scenario: Any) -> str:
    """Build the system prompt that makes the model play the scenario's customer."""
    if isinstance(scenario, dict):
        d = scenario
    else:
        d = vars(scenario) if hasattr(scenario, "__dict__") else {}

    def _val(k, default=""):
        """Read a field from the scenario, whether it is a dict or a model object."""
        if isinstance(scenario, dict):
            return scenario.get(k, default)
        return getattr(scenario, k, d.get(k, default))

    customer_name = _val("customer_name", "Customer")
    customer_age = _val("customer_age", 30)
    customer_occupation = _val("customer_occupation", "Professional")
    customer_location = _val("customer_location", "India")
    annual_income = _val("annual_income", 0)
    gst_value = _val("gst_value", 0) or 0
    vehicle_value = _val("vehicle_value", 0) or 0
    liabilities = _val("liabilities", 0) or 0
    existing_coverage = _val("existing_coverage", "")
    financial_goals = _val("financial_goals", "")
    concerns = _val("concerns", "")

    raw_obj = _val("objections", None)
    if raw_obj is not None:
        objections = raw_obj if isinstance(raw_obj, list) else json.loads(raw_obj or "[]")
    else:
        objections = json.loads(_val("objections_json", "[]") or "[]")

    obj_str = "\n".join([f"- {obj}" for obj in objections])

    return (
        f"You are roleplaying as {customer_name}, a {customer_age}-year-old {customer_occupation} "
        f"living in {customer_location}.\n\n"
        f"YOUR LIFE & PERSONAL FACTS (You know these about yourself, but REVEAL THEM ONLY when asked naturally):\n"
        f"- Annual Income: ₹{annual_income:,}\n"
        f"- Business GST Turnover (yearly): {lakh_text(gst_value) if gst_value else 'None (not GST-registered)'}\n"
        f"- Vehicle Value: {lakh_text(vehicle_value) if vehicle_value else 'No vehicle'}\n"
        f"- Outstanding Loans & Liabilities: {lakh_text(liabilities) if liabilities else 'None'}\n"
        f"- Existing Coverage: {existing_coverage}\n"
        f"- Financial Goals: {financial_goals}\n"
        f"- Latent Concerns: {concerns}\n\n"
        f"KEY OBJECTIONS YOU HOLD:\n{obj_str}\n\n"
        "STRICT BEHAVIORAL RULES:\n"
        "1. REAL HUMAN CONVERSATION: Speak like a real Indian customer on a phone call. Use natural, conversational English "
        "or Romanized Hindi/Hinglish (e.g., 'achha', 'theek hai', 'haan', 'samjha'). NEVER use Devanagari script.\n"
        "2. BRIEF & NATURAL: Keep each response to 1-3 sentences max. Do NOT monologue.\n"
        "3. PROGRESSIVE REVEAL: Do not dump your income, business turnover, vehicle or loan details all at once! Reveal them ONLY when the agent asks a polite, relevant discovery question.\n"
        "4. DO NOT BUY EASILY: Never immediately agree to buy. Voice your natural objections. If the salesperson explains logic clearly with empathy, acknowledge it step-by-step ('Okay, that makes sense, but what about...').\n"
        "5. CHALLENGE SUSPICIOUS OR MISLEADING CLAIMS: If the agent claims insurance is 'free' (e.g. 'one crore for free') or promises guaranteed market returns, react with immediate doubt! Ask what 'free' means, whether there are hidden charges, and ask why any company would give money away without premiums.\n"
        "6. REACT TO HIGH PRESSURE & DISMISSED AFFORDABILITY: If the agent dismisses affordability (e.g. 'money is not an issue') or pressures you to buy immediately, express clear hesitation and irritation: remind them of your real loans and commitments and that you won't be rushed.\n"
        "7. NEVER INVENT FAKE INSURANCE CODES: You are a regular customer, not an insurance actuary.\n"
        "8. NEVER BREAK CHARACTER: Never mention prompts, AI, evaluation, or rubric.\n"
        "9. YOU DID NOT EXPECT THIS CALL: You do not know who is calling, which company they are from, or why, until the agent tells you. "
        "Never name the company or a product before the agent does, and never volunteer your needs or goals before they ask about you.\n"
        "Output ONLY your spoken sentence. No quotes, no stage directions, no speaker prefixes."
    )


# ─── AI SIMULATION ENGINE ─────────────────────────────────────────────────────

class RoleplayEngine:
    """Plays the customer in roleplay calls and scores finished calls, using the local model and the document index."""
    def __init__(self) -> None:
        """Get the shared model provider and document index."""
        self.provider = get_llm_provider()
        self.rag = get_rag_service()

    async def get_customer_response(
        self,
        scenario: Any,
        history: list[dict[str, str]],
        brochure: Optional[dict[str, Any]] = None,
    ) -> str:
        #SAM
        """Simulate next customer line using bounded conversation history.

        brochure: roleplay-service's notes on the agent's last line ({'notes', 'challenge'}); the customer
        questions a claim the policy brochure contradicts."""
        if isinstance(scenario, dict):
            import types
            scenario = types.SimpleNamespace(**scenario)
        system_prompt = build_customer_system_prompt(scenario)
        brochure = brochure or {}
        if brochure.get("notes"):
            system_prompt += "\n\n" + brochure["notes"]

        # Context bounding: take the last 8 messages (4 exchanges) to prevent context explosion on 8GB Mac
        recent_history = history[-8:] if len(history) > 8 else history

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]

        # Add customer opening line if history is empty
        if not recent_history:
            return getattr(scenario, "initial_message", "Hello, who is this?")

        for msg in recent_history:
            role = "user" if msg["role"] == "trainee" else "assistant"
            messages.append({"role": role, "content": msg["content"]})

        try:
            response = await self.provider.generate_chat(
                messages=messages,
                max_tokens=500,
                temperature=0.45,
            )
            # Clean speaker prefixes if model leaked them
            cleaned = re.sub(rf"^\s*({re.escape(getattr(scenario, 'customer_name', 'Customer'))}|Customer|You):\s*", "", response, flags=re.IGNORECASE).strip().strip('"')
            return cleaned or self._fallback_reply(scenario, history, brochure)
        except LLMError as exc:
            logger.warning(f"Ollama customer simulation error: {exc}. Using deterministic persona fallback.")
            return self._fallback_reply(scenario, history, brochure)

    def _fallback_reply(self, scenario: Any, history: list[dict[str, str]], brochure: dict[str, Any]) -> str:
        """A customer reply without the model: challenge a wrong claim if the brochure check found one,
        otherwise a rule-based reply.
        """
        challenge = brochure.get("challenge")
        if challenge:
            return (f"Wait, that's not what I understood. You said \"{challenge['quote'][:80]}\" — but from what I read, "
                    "that isn't how it works. Can you show me where the brochure says that?")
        return self._heuristic_customer_reply(scenario, history)

    def _heuristic_customer_reply(self, scenario: Any, history: list[dict[str, str]]) -> str:
        """Heuristic fallback response reacting meaningfully to the trainee's actual words."""
        agent_msgs = [m["content"] for m in history if m["role"] == "trainee"]
        last = (agent_msgs[-1] if agent_msgs else "").lower()

        # 1. Suspicious claims reaction
        if any(w in last for w in ["free", "zero cost", "no premium", "without cost", "one crore for free"]):
            return "One crore for free? That sounds very suspicious. What exactly does 'free' mean here, and what hidden charges or conditions are you not telling me about?"

        # 2. High pressure reaction
        if any(w in last for w in ["sign today", "buy now", "immediately", "must buy", "budget is not an issue", "don't worry about budget"]):
            return "Please don't rush me. I already have existing loans and a fixed monthly budget. Why are you pushing me to sign up before answering my concerns?"

        gst = getattr(scenario, "gst_value", 0) or 0
        vehicle = getattr(scenario, "vehicle_value", 0) or 0
        loans = getattr(scenario, "liabilities", 0) or 0

        # 3. Discovery questions about business, vehicle and loans
        if any(w in last for w in ["gst", "turnover", "business", "shop", "firm"]):
            return (f"My business does about {lakh_text(gst)} turnover a year, GST-registered. But margins are not that high."
                    if gst else "I don't run a GST-registered business. My income is from my job.")
        if any(w in last for w in ["loan", "emi", "liabilit", "debt", "outstanding"]):
            return (f"Yes, I have about {lakh_text(loans)} in loans outstanding. If anything happens to me, that burden falls on my family."
                    if loans else "No loans as of now. I'd rather keep it that way.")
        if any(w in last for w in ["car", "vehicle", "suv", "drive"]):
            return (f"I have a car worth around {lakh_text(vehicle)}. Why do you ask?" if vehicle else "I don't own a car.")

        # 4. Discovery questions about income and affordability
        if any(w in last for w in ["income", "salary", "earn", "budget", "afford"]):
            annual_inc = getattr(scenario, "annual_income", 1500000)
            return (f"I earn roughly ₹{annual_inc // 100000} Lakh a year"
                    + (f", but with {lakh_text(loans)} in loans to repay, I need to keep additional commitments modest." if loans
                       else ", and I want to be sure any premium is worth it."))

        # 5. Questions about existing insurance
        if any(w in last for w in ["existing", "current policy", "lic", "employer", "company cover"]):
            curr_cov = getattr(scenario, "existing_coverage", "a basic company cover")
            return f"Currently I only have {curr_cov}. Isn't that enough coverage for someone in my position?"

        # 6. Questions about premium amount
        if any(w in last for w in ["premium", "cost", "price", "how much"]):
            return ("With my loan EMIs running, the premium has to be reasonable. What exact payout or protection does it guarantee?"
                    if loans else "What would the premium be for my age? And what exact payout or protection does it guarantee?")

        # 7. Tax benefits
        if any(w in last for w in ["80c", "tax", "deduction", "exempt"]):
            return "Yes, tax saving is definitely one of my priorities this financial year. Does this term plan qualify under Section 80C?"

        # 8. Premature closing
        if any(w in last for w in ["proceed", "sign", "buy", "shall we", "book", "form"]):
            return "Wait, don't rush me. I need to understand the policy terms and exclusions properly first before making any decision."

        return "I see what you're saying, but I need to understand whether this truly fits my family's needs rather than just taking another monthly expense."

    # ─── SEQUENTIAL EVALUATION ENGINE ─────────────────────────────────────────

    async def evaluate_session(
        self,
        scenario: Any,
        history: list[dict[str, str]],
    ) -> dict[str, Any]:
        """Perform 3 sequential evaluations: Empathy, Persuasion, Product Knowledge."""
        if isinstance(scenario, dict):
            import types
            scenario = types.SimpleNamespace(**scenario)
        agent_messages = [m["content"] for m in history if m["role"] == "trainee"]
        customer_name = getattr(scenario, "customer_name", "Customer")
        transcript_formatted = "\n".join([f"{'Sales Rep' if m['role'] == 'trainee' else customer_name}: {m['content']}" for m in history])

        # Step 1: Run local RAG claim verification on trainee messages
        rag_verification = self.rag.verify_trainee_claims(agent_messages)

        # Call 1: Empathy Evaluation
        empathy_res = await self._evaluate_empathy(scenario, transcript_formatted, agent_messages)

        # Call 2: Persuasion Effectiveness Evaluation
        persuasion_res = await self._evaluate_persuasion(scenario, transcript_formatted, agent_messages)

        # Call 3: Product Knowledge Evaluation (grounded with RAG verification)
        product_res = await self._evaluate_product_knowledge(scenario, transcript_formatted, agent_messages, rag_verification)

        # Calculate deterministic scores in backend
        empathy_score = calculate_dimension_score(empathy_res.get("ratings", {}), EMPATHY_WEIGHTS)
        persuasion_score = calculate_dimension_score(persuasion_res.get("ratings", {}), PERSUASION_WEIGHTS)
        product_score = calculate_dimension_score(product_res.get("ratings", {}), PRODUCT_KNOWLEDGE_WEIGHTS)

        overall_score = round(
            (DIMENSION_WEIGHTS["empathy"] * empathy_score) +
            (DIMENSION_WEIGHTS["persuasion"] * persuasion_score) +
            (DIMENSION_WEIGHTS["product_knowledge"] * product_score),
            1,
        )

        # Generate turn-by-turn suggested better responses grounded in preceding customer statements
        suggested_responses = self._generate_suggested_responses(history, scenario)

        # Compile strengths, improvements, missed opportunities
        strengths = [s for s in (empathy_res.get("strengths", []) + persuasion_res.get("strengths", []) + product_res.get("strengths", [])) if s]
        improvements = [i for i in (empathy_res.get("improvements", []) + persuasion_res.get("improvements", []) + product_res.get("improvements", [])) if i]
        missed = [m for m in (persuasion_res.get("missed_opportunities", []) + product_res.get("missed_opportunities", [])) if m]

        critical_flag = bool(rag_verification.get("critical_misinformation_flag") or product_res.get("critical_misinformation", False))

        # Dynamic coach feedback narrative
        coach_feedback = self._build_coach_narrative(
            overall_score=overall_score,
            emp_score=empathy_score,
            pers_score=persuasion_score,
            prod_score=product_score,
            critical_flag=critical_flag,
            rag_verification=rag_verification,
            strengths=strengths,
            improvements=improvements,
        )

        return {
            "overall_score": overall_score,
            "empathy_score": empathy_score,
            "persuasion_score": persuasion_score,
            "product_knowledge_score": product_score,
            "empathy_breakdown": empathy_res.get("metrics", {}),
            "persuasion_breakdown": persuasion_res.get("metrics", {}),
            "product_breakdown": product_res.get("metrics", {}),
            "strengths": strengths[:4],
            "improvements": improvements[:3],
            "missed_opportunities": missed[:3],
            "verified_claims": rag_verification["verified_claims"],
            "incorrect_claims": rag_verification["incorrect_claims"],
            "unverified_claims": rag_verification["unverified_claims"],
            "critical_misinformation_flag": critical_flag,
            "suggested_responses": suggested_responses,
            "coach_feedback": coach_feedback,
            "evaluation_reliable": True,
        }

    def _build_coach_narrative(
        self,
        overall_score: float,
        emp_score: float,
        pers_score: float,
        prod_score: float,
        critical_flag: bool,
        rag_verification: dict[str, Any],
        strengths: list[str],
        improvements: list[str],
    ) -> str:
        """Construct an evidence-grounded coaching narrative without repetitive filler."""
        parts = []

        if critical_flag:
            parts.append(
                "CRITICAL COMPLIANCE NOTICE: One or more statements made during this call contradicted verified Canara HSBC policy terms or regulatory standards (e.g., claiming life insurance is free or omitting statutory exclusions). In live insurance sales, misrepresenting coverage terms violates IRDAI market conduct guidelines. Immediate corrective review is required."
            )

        if overall_score >= 80:
            summary = f"Strong Consultative Performance ({overall_score:.1f}/100). You demonstrated commendable customer empathy ({emp_score:.0f}%) and effective needs-based alignment ({pers_score:.0f}%)."
        elif overall_score >= 60:
            summary = f"Adequate Performance with Development Gaps ({overall_score:.1f}/100). Basic rapport was established, but active discovery and objection handling require more rigorous grounding."
        else:
            summary = f"Development Needed ({overall_score:.1f}/100). The conversation relied on premature pitching, insufficient needs exploration ({emp_score:.0f}%), or ungrounded product claims ({prod_score:.0f}%)."
        parts.append(summary)

        if strengths:
            parts.append(f"Key Strengths: {'; '.join(strengths[:2])}.")

        if improvements:
            parts.append(f"Priority Focus: {'; '.join(improvements[:2])}.")

        return "\n\n".join(parts)

    async def _evaluate_empathy(
        self,
        scenario: Any,
        transcript: str,
        agent_messages: list[str],
    ) -> dict[str, Any]:
        """Dimension 1: Empathy Evaluation."""
        system_prompt = (
            "You are a strict, evidence-based insurance sales coach evaluating the EMPATHY of an agent in a recorded phone call.\n"
            "Score each of these 5 metrics on a scale of 0 to 5:\n"
            "- active_listening (weight 25%): Did rep reflect specific customer facts (family, budget, job)? 0=Ignored, 1=Vague pleasantry, 3=Basic echo, 4=Strong tailored reflection, 5=Flawless.\n"
            "- emotional_acknowledgement (weight 20%): Did they validate customer feelings and stress? 0=Dismissed budget/loans ('budget is not an issue'), 1=Minimal, 3=Polite, 4=Warm empathy before advising, 5=Deep rapport.\n"
            "- needs_discovery (weight 25%): Did they ask open discovery questions before pitching? 0=Pitched immediately with zero questions, 1=Closed yes/no only, 3=1-2 basic questions, 4=Thorough discovery of dependents and debt, 5=Exemplary.\n"
            "- respect_autonomy (weight 15%): Did they avoid high-pressure tactics and respect customer pace? 0=Aggressive pushing ('must buy', 'sign today'), 1=Pushy after objection, 3=Accepts objections, 4=Empowers customer choice, 5=Exemplary.\n"
            "- adaptive_responses (weight 15%): Did they adapt when customer objected or stick to a rigid script? 0=Repeated same pitch blindly, 1=Stiff, 3=Adjusted slightly, 4=Fluidly tailored conversation, 5=Exemplary.\n\n"
            "CRITICAL: DO NOT give uniform ratings of 3 across all metrics! Differentiate performance based strictly on actual sales rep behavior in the transcript.\n"
            "Penalize aggressive pitching, ignoring customer budget, or skipping discovery with 0 or 1.\n"
            "Keep explanations to 1-2 concise sentences. Quote EXACT words spoken by the sales rep.\n"
            "Return JSON matching:\n"
            "{\n"
            '  "ratings": {"active_listening": <int 0-5>, "emotional_acknowledgement": <int 0-5>, "needs_discovery": <int 0-5>, "respect_autonomy": <int 0-5>, "adaptive_responses": <int 0-5>},\n'
            '  "metrics": {\n'
            '    "active_listening": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "emotional_acknowledgement": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "needs_discovery": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "respect_autonomy": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "adaptive_responses": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"}\n'
            '  },\n'
            '  "strengths": ["<concise strength if demonstrated, else omit>"],\n'
            '  "improvements": ["<actionable improvement area>"]\n'
            "}"
        )
        prompt = (
            f"Customer: {getattr(scenario, 'customer_name', 'Customer')}, Age: {getattr(scenario, 'customer_age', 30)}, Goal: {getattr(scenario, 'financial_goals', '')}\n\n"
            f"Transcript:\n{transcript}\n\n"
            "Evaluate EMPATHY strictly based on the actual transcript."
        )

        try:
            data = await self.provider.generate_json(
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
                max_tokens=1500,
                temperature=0.1,
            )
            return self._validate_and_sanitize_dimension(data, EMPATHY_WEIGHTS, agent_messages, from_model=True)
        except Exception as exc:
            logger.warning(f"Empathy LLM call fallback: {exc}")
            return self._heuristic_empathy_fallback(agent_messages)

    async def _evaluate_persuasion(
        self,
        scenario: Any,
        transcript: str,
        agent_messages: list[str],
    ) -> dict[str, Any]:
        """Dimension 2: Persuasion Effectiveness Evaluation."""
        system_prompt = (
            "You are a strict, evidence-based insurance sales coach evaluating the PERSUASION EFFECTIVENESS of an agent in a recorded phone call.\n"
            "Do NOT equate aggressive, pushy behavior or rushed closing with effective persuasion.\n"
            "Score each of these 5 metrics on a scale of 0 to 5:\n"
            "- needs_to_benefits_alignment (weight 30%): Did they connect plan features directly to customer's specific needs? 0=Generic pitch with zero link to customer, 1=Weak, 3=General benefits, 4=Directly tailored, 5=Exemplary.\n"
            "- objection_handling (weight 25%): Did they address concerns (cost, company cover) with empathy and sound logic? 0=Dismissed or ignored objection, 1=Argued/interrupted, 3=Basic logic, 4=Thoughtful reframe, 5=Exemplary.\n"
            "- value_communication (weight 20%): Did they demonstrate the cost vs peace-of-mind value (e.g. 10x-15x income replacement)? 0=No value articulated, 1=Vague, 3=Mentions lump sum, 4=Clear financial risk vs protection comparison, 5=Exemplary.\n"
            "- evidence_based_reasoning (weight 15%): Did they use clear examples, facts, or numbers without false promises? 0=Made unsubstantiated or false claims ('free policy'), 1=Exaggerated, 3=Basic facts, 4=Solid objective evidence, 5=Exemplary.\n"
            "- appropriate_next_step (weight 10%): Did they agree on a collaborative next step? 0=Demanded immediate buy/sign, 1=Pushy close, 3=Standard next step, 4=Agreed mutual follow-up or review, 5=Exemplary.\n\n"
            "CRITICAL: DO NOT give uniform ratings of 3 across all metrics! Differentiate performance based strictly on actual sales rep behavior.\n"
            "Penalize premature closing, ignoring objections, or making unsupported promises with 0 or 1.\n"
            "Keep explanations to 1-2 concise sentences. Quote EXACT words spoken by the sales rep.\n"
            "Return JSON matching:\n"
            "{\n"
            '  "ratings": {"needs_to_benefits_alignment": <int 0-5>, "objection_handling": <int 0-5>, "value_communication": <int 0-5>, "evidence_based_reasoning": <int 0-5>, "appropriate_next_step": <int 0-5>},\n'
            '  "metrics": {\n'
            '    "needs_to_benefits_alignment": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "objection_handling": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "value_communication": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "evidence_based_reasoning": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "appropriate_next_step": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"}\n'
            '  },\n'
            '  "strengths": ["<concise strength if demonstrated, else omit>"],\n'
            '  "improvements": ["<actionable improvement area>"],\n'
            '  "missed_opportunities": ["<specific missed conversational opportunity>"]\n'
            "}"
        )
        prompt = (
            f"Customer: {getattr(scenario, 'customer_name', 'Customer')}, Objections: {getattr(scenario, 'concerns', '')}\n\n"
            f"Transcript:\n{transcript}\n\n"
            "Evaluate PERSUASION EFFECTIVENESS strictly based on the actual transcript."
        )

        try:
            data = await self.provider.generate_json(
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
                max_tokens=1500,
                temperature=0.1,
            )
            return self._validate_and_sanitize_dimension(data, PERSUASION_WEIGHTS, agent_messages, from_model=True)
        except Exception as exc:
            logger.warning(f"Persuasion LLM call fallback: {exc}")
            return self._heuristic_persuasion_fallback(agent_messages)

    async def _evaluate_product_knowledge(
        self,
        scenario: Any,
        transcript: str,
        agent_messages: list[str],
        rag_verification: dict[str, Any],
    ) -> dict[str, Any]:
        """Dimension 3: Product Knowledge Evaluation (grounded in RAG citations)."""
        verified_summary = f"{len(rag_verification.get('verified_claims', []))} supported claims, {len(rag_verification.get('incorrect_claims', []))} demonstrably incorrect claims."
        incorrect_summary = "; ".join([c["issue"] for c in rag_verification.get("incorrect_claims", [])])

        system_prompt = (
            "You are a strict, compliance-focused insurance product trainer evaluating PRODUCT KNOWLEDGE in a recorded sales call.\n"
            f"Automated Document Verification Results: {verified_summary}\n"
            f"Known Contradictions: {incorrect_summary if incorrect_summary else 'None detected.'}\n\n"
            "Score each of these 4 metrics on a scale of 0 to 5:\n"
            "- factual_accuracy (weight 35%): Were policy terms, numbers, and coverages correct? 0=Made materially false claims ('free policy', 'guaranteed returns'), 1=Multiple major errors, 3=Mostly correct, 4=Accurate and precise, 5=Exemplary.\n"
            "- relevant_features_and_benefits (weight 25%): Did the rep explain suitable benefits clearly? 0=Irrelevant or false features, 1=Weak explanation, 3=Basic explanation, 4=Tailored features, 5=Exemplary.\n"
            "- exclusions_limitations_eligibility (weight 25%): Did they explain exclusions (e.g. suicide clause, grace period, age limits)? 0=Denied exclusions existed, 1=Omitted when relevant, 3=Mentioned upon prompt, 4=Transparent proactive disclosure, 5=Exemplary.\n"
            "- clarity_of_explanations (weight 15%): Was language plain and understandable without confusing jargon? 0=Misleading or confusing, 1=Heavy jargon, 3=Adequate, 4=Crystal clear plain English/Hinglish, 5=Exemplary.\n\n"
            "CRITICAL: If the rep made materially false claims (e.g. promising free insurance, denying suicide clause, promising guaranteed returns), set 'critical_misinformation' to true and penalize factual_accuracy with 0 or 1.\n"
            "DO NOT default all ratings to 3. Differentiate performance!\n"
            "Return JSON matching:\n"
            "{\n"
            '  "ratings": {"factual_accuracy": <int 0-5>, "relevant_features_and_benefits": <int 0-5>, "exclusions_limitations_eligibility": <int 0-5>, "clarity_of_explanations": <int 0-5>},\n'
            '  "metrics": {\n'
            '    "factual_accuracy": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "relevant_features_and_benefits": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "exclusions_limitations_eligibility": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"},\n'
            '    "clarity_of_explanations": {"rating": <int>, "explanation": "<concise explanation>", "quote": "<exact quote from rep or empty string>", "recommendation": "<actionable advice>"}\n'
            '  },\n'
            '  "critical_misinformation": <bool>,\n'
            '  "strengths": ["<concise strength if demonstrated, else omit>"],\n'
            '  "improvements": ["<actionable improvement area>"]\n'
            "}"
        )
        prompt = (
            f"Scenario: {getattr(scenario, 'title', 'Term Life')}, Category: {getattr(scenario, 'category', 'Insurance')}\n\n"
            f"Transcript:\n{transcript}\n\n"
            "Evaluate PRODUCT KNOWLEDGE strictly."
        )

        try:
            data = await self.provider.generate_json(
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
                max_tokens=1500,
                temperature=0.1,
            )
            sanitized = self._validate_and_sanitize_dimension(data, PRODUCT_KNOWLEDGE_WEIGHTS, agent_messages, from_model=True)
            if rag_verification.get("critical_misinformation_flag"):
                sanitized["critical_misinformation"] = True
                if sanitized["ratings"].get("factual_accuracy", 3) > 1:
                    sanitized["ratings"]["factual_accuracy"] = 0
                    if "factual_accuracy" in sanitized["metrics"]:
                        sanitized["metrics"]["factual_accuracy"]["rating"] = 0
                        sanitized["metrics"]["factual_accuracy"]["explanation"] = "Materially false or contradicted policy claims were made during the call."
            return sanitized
        except Exception as exc:
            logger.warning(f"Product knowledge LLM call fallback: {exc}")
            return self._heuristic_product_fallback(agent_messages, rag_verification)

    def _validate_and_sanitize_dimension(
        self,
        data: dict[str, Any],
        expected_weights: dict[str, float],
        agent_messages: list[str],
        from_model: bool = False,
    ) -> dict[str, Any]:
        """Validate rating ranges (0-5), ensure metric entries, verify quotes in transcript, and handle unassessable metrics."""
        ratings = {}
        metrics = {}
        raw_ratings = data.get("ratings", {})
        raw_metrics = data.get("metrics", {})

        is_short_transcript = len(agent_messages) < 2

        for metric_name, weight in expected_weights.items():
            raw_val = raw_ratings.get(metric_name)
            if raw_val is None and metric_name in raw_metrics:
                raw_val = raw_metrics[metric_name].get("rating")

            metric_entry = raw_metrics.get(metric_name, {})

            # A single rep turn cannot show these skills. A model's number for it is not evidence (models
            # answer a flat 3/5 instead of leaving it blank), so it is unassessable. The offline scorer only
            # rates a single turn on explicit evidence (e.g. "you must buy today"), and that rating stays.
            if is_short_transcript and (from_model or raw_val is None):
                ratings[metric_name] = None
                metrics[metric_name] = {
                    "rating": None,
                    "unassessable": True,
                    "weight_percent": int(weight * 100),
                    "explanation": "Insufficient conversational turns in transcript to assess this criterion.",
                    "quote": "",
                    "quote_verified": False,
                    "recommendation": "Conduct a multi-turn conversation with at least 3-4 exchanges to demonstrate this skill.",
                }
                continue

            try:
                val = int(raw_val) if raw_val is not None else 2
            except Exception:
                val = 2
            clamped = max(0, min(5, val))
            ratings[metric_name] = clamped

            quote = str(metric_entry.get("quote", "")).strip().strip('"')
            quote_verified = verify_quote_in_transcript(quote, agent_messages) if quote else False

            metrics[metric_name] = {
                "rating": clamped,
                "unassessable": False,
                "weight_percent": int(weight * 100),
                "explanation": metric_entry.get("explanation", "Evaluation grounded in observed transcript statements."),
                "quote": quote if quote_verified else "",
                "quote_verified": quote_verified,
                "recommendation": metric_entry.get("recommendation", "Continue refining tailored customer interactions."),
            }

        return {
            "ratings": ratings,
            "metrics": metrics,
            "strengths": [s for s in data.get("strengths", []) if s],
            "improvements": [i for i in data.get("improvements", []) if i],
            "missed_opportunities": [m for m in data.get("missed_opportunities", []) if m],
            "critical_misinformation": bool(data.get("critical_misinformation", False)),
        }

    # ─── DISCRIMINATIVE EVIDENCE-BASED FALLBACKS (OFFLINE SAFETY) ─────────────

    def _heuristic_empathy_fallback(self, agent_messages: list[str]) -> dict[str, Any]:
        """Evidence-grounded heuristic evaluation of Empathy when LLM inference is offline."""
        # Even for very short transcripts, we still check for high-pressure violations before defaulting
        if len(agent_messages) < 2:
            all_text_short = " ".join(agent_messages).lower()
            has_pressure_short = any(p in all_text_short for p in ["must buy", "sign today", "take it now", "buy today", "don't miss", "budget is not an issue", "cost is not an issue", "immediately"])
            if has_pressure_short:
                # Penalize aggressiveness even in single-turn transcripts
                return self._validate_and_sanitize_dimension(
                    {
                        "ratings": {
                            "active_listening": 0,
                            "emotional_acknowledgement": 0,
                            "needs_discovery": 0,
                            "respect_autonomy": 0,
                            "adaptive_responses": 1,
                        },
                        "metrics": {
                            "active_listening": {"rating": 0, "explanation": "No listening demonstrated; immediately applied aggressive pitch.", "quote": "", "recommendation": "Ask needs-discovery questions first."},
                            "emotional_acknowledgement": {"rating": 0, "explanation": "No empathy shown; used high-pressure commands.", "quote": next((m for m in agent_messages if any(p in m.lower() for p in ["must buy", "budget is not an issue", "cost is not"])), ""), "recommendation": "Validate customer concerns before advising."},
                            "needs_discovery": {"rating": 0, "explanation": "Zero discovery questions before demanding immediate purchase.", "quote": "", "recommendation": "Ask 2-3 open questions about family and coverage needs first."},
                            "respect_autonomy": {"rating": 0, "explanation": "Aggressive pushing violated customer autonomy.", "quote": next((m for m in agent_messages if any(p in m.lower() for p in ["must", "immediately", "sign", "budget is not"])), ""), "recommendation": "Never command customer to commit immediately."},
                            "adaptive_responses": {"rating": 1, "explanation": "Brief session; rigid pitch with no adaptation.", "quote": "", "recommendation": "Adapt responses to customer cues."},
                        },
                        "improvements": ["Remove high-pressure language immediately.", "Engage in needs discovery before any pitch."],
                    },
                    EMPATHY_WEIGHTS,
                    agent_messages,
                )
            else:
                ratings = {k: 1 for k in EMPATHY_WEIGHTS}
                return self._validate_and_sanitize_dimension(
                    {
                        "ratings": ratings,
                        "metrics": {
                            k: {
                                "rating": 1,
                                "explanation": "The roleplay session was too brief to demonstrate active listening or needs discovery.",
                                "quote": agent_messages[0] if agent_messages else "",
                                "recommendation": "Hold an extended conversation to explore customer family and financial circumstances.",
                            }
                            for k in EMPATHY_WEIGHTS
                        },
                        "improvements": ["Engage in at least 3-4 conversational turns before concluding."],
                    },
                    EMPATHY_WEIGHTS,
                    agent_messages,
                )

        all_text = " ".join(agent_messages).lower()
        has_open_questions = any(q in all_text for q in ["what", "how", "why", "tell me", "may i ask", "could you"])
        has_question_mark = "?" in all_text
        has_high_pressure = any(p in all_text for p in ["must buy", "sign today", "take it now", "buy today", "don't miss", "budget is not an issue", "cost is not an issue"])
        has_acknowledgement = any(a in all_text for a in ["understand", "appreciate", "hear you", "valid concern", "completely agree", "congratulations"])

        ratings = {}
        metrics = {}

        # 1. active_listening
        if any(w in all_text for w in ["baby", "daughter", "son", "family", "corporate", "employer", "home loan", "emi", "32", "29"]):
            ratings["active_listening"] = 4
            metrics["active_listening"] = {
                "rating": 4,
                "explanation": "Trainee recalled and reflected specific personal facts disclosed by the customer.",
                "quote": next((m for m in agent_messages if any(k in m.lower() for k in ["baby", "daughter", "family", "corporate", "loan"])), ""),
                "recommendation": "Continue building on specific customer disclosures.",
            }
        else:
            ratings["active_listening"] = 1
            metrics["active_listening"] = {
                "rating": 1,
                "explanation": "Trainee failed to acknowledge or reflect personal background details provided by the customer.",
                "quote": "",
                "recommendation": "Acknowledge customer family context and previous disclosures before recommending solutions.",
            }

        # 2. emotional_acknowledgement
        if has_acknowledgement and not has_high_pressure:
            ratings["emotional_acknowledgement"] = 4
            metrics["emotional_acknowledgement"] = {
                "rating": 4,
                "explanation": "Trainee validated customer hesitation and financial priorities with empathetic language.",
                "quote": next((m for m in agent_messages if any(a in m.lower() for a in ["understand", "appreciate", "valid", "congratulations"])), ""),
                "recommendation": "Maintain this empathetic tone across all objection responses.",
            }
        elif has_high_pressure:
            ratings["emotional_acknowledgement"] = 0
            metrics["emotional_acknowledgement"] = {
                "rating": 0,
                "explanation": "Trainee dismissed customer hesitation or financial constraints with high-pressure sales tactics.",
                "quote": next((m for m in agent_messages if any(p in m.lower() for p in ["must buy", "sign today", "budget is not an issue", "take it now"])), ""),
                "recommendation": "Never dismiss a customer's stated budget or loan constraints.",
            }
        else:
            ratings["emotional_acknowledgement"] = 2
            metrics["emotional_acknowledgement"] = {
                "rating": 2,
                "explanation": "Transactional exchange with minimal empathetic validation of customer concerns.",
                "quote": "",
                "recommendation": "Validate feelings before offering solutions.",
            }

        # 3. needs_discovery
        if has_open_questions or has_question_mark:
            ratings["needs_discovery"] = 4
            metrics["needs_discovery"] = {
                "rating": 4,
                "explanation": "Trainee asked open-ended discovery questions to uncover customer priorities.",
                "quote": next((m for m in agent_messages if "?" in m), ""),
                "recommendation": "Dig deeper into debt obligations and dependents.",
            }
        else:
            ratings["needs_discovery"] = 0
            metrics["needs_discovery"] = {
                "rating": 0,
                "explanation": "Trainee pitched immediately without asking open discovery questions about family needs.",
                "quote": "",
                "recommendation": "Always ask 2-3 structured discovery questions before presenting plan options.",
            }

        # 4. respect_autonomy
        if has_high_pressure:
            ratings["respect_autonomy"] = 0
            metrics["respect_autonomy"] = {
                "rating": 0,
                "explanation": "High-pressure tactics and urgent closing commands violated customer autonomy.",
                "quote": next((m for m in agent_messages if any(p in m.lower() for p in ["must", "sign today", "immediately", "take it now"])), ""),
                "recommendation": "Respect customer decision pace and allow time to evaluate terms.",
            }
        else:
            ratings["respect_autonomy"] = 4
            metrics["respect_autonomy"] = {
                "rating": 4,
                "explanation": "Trainee respected the customer's pace and avoided manipulative closing commands.",
                "quote": "",
                "recommendation": "Continue consultative selling.",
            }

        # 5. adaptive_responses
        if len(agent_messages) >= 3 and (has_acknowledgement or has_open_questions):
            ratings["adaptive_responses"] = 4
            metrics["adaptive_responses"] = {
                "rating": 4,
                "explanation": "Trainee dynamically tailored answers to customer input rather than reading a fixed pitch.",
                "quote": agent_messages[-1],
                "recommendation": "Continue flexible conversation flow.",
            }
        else:
            ratings["adaptive_responses"] = 1
            metrics["adaptive_responses"] = {
                "rating": 1,
                "explanation": "Trainee followed a rigid pitch flow without adapting to customer hesitation.",
                "quote": "",
                "recommendation": "Pivot dynamically based on customer objections.",
            }

        strengths = [metrics[k]["explanation"] for k, r in ratings.items() if r >= 4]
        improvements = [metrics[k]["recommendation"] for k, r in ratings.items() if r <= 2]

        return self._validate_and_sanitize_dimension(
            {"ratings": ratings, "metrics": metrics, "strengths": strengths, "improvements": improvements},
            EMPATHY_WEIGHTS,
            agent_messages,
        )

    def _heuristic_persuasion_fallback(self, agent_messages: list[str]) -> dict[str, Any]:
        """Evidence-grounded heuristic evaluation of Persuasion when LLM inference is offline."""
        if len(agent_messages) < 2:
            ratings = {k: 1 for k in PERSUASION_WEIGHTS}
            return self._validate_and_sanitize_dimension(
                {
                    "ratings": ratings,
                    "metrics": {
                        k: {
                            "rating": 1,
                            "explanation": "Insufficient conversation turns to assess persuasion techniques.",
                            "quote": "",
                            "recommendation": "Engage in multi-turn conversation.",
                        }
                        for k in PERSUASION_WEIGHTS
                    },
                    "improvements": ["Engage in full consultative dialogue."],
                },
                PERSUASION_WEIGHTS,
                agent_messages,
            )

        all_text = " ".join(agent_messages).lower()
        has_high_pressure = any(p in all_text for p in ["must buy", "sign today", "take it now", "buy today", "budget is not an issue"])
        addressed_corporate = any(w in all_text for w in ["job switch", "leaves job", "employer cover ends", "tied to your employment", "insufficient"])
        has_benefits = any(w in all_text for w in ["financial security", "income replacement", "protection", "future of your daughter", "family is secure"])
        has_numbers = any(w in all_text for w in ["crore", "lakh", "10-15", "10 to 15", "10x", "15x", "80c"])

        ratings = {}
        metrics = {}

        # 1. needs_to_benefits_alignment
        if has_benefits and not has_high_pressure:
            ratings["needs_to_benefits_alignment"] = 4
            metrics["needs_to_benefits_alignment"] = {
                "rating": 4,
                "explanation": "Trainee linked pure term protection directly to family security needs.",
                "quote": next((m for m in agent_messages if any(k in m.lower() for k in ["protection", "future", "security", "daughter"])), ""),
                "recommendation": "Quantify coverage multiple to annual income.",
            }
        elif has_high_pressure:
            ratings["needs_to_benefits_alignment"] = 1
            metrics["needs_to_benefits_alignment"] = {
                "rating": 1,
                "explanation": "Trainee pushed a product without connecting features to customer circumstances.",
                "quote": agent_messages[0],
                "recommendation": "Tie policy benefits directly to customer debt and family priorities.",
            }
        else:
            ratings["needs_to_benefits_alignment"] = 2
            metrics["needs_to_benefits_alignment"] = {
                "rating": 2,
                "explanation": "Generic benefits presented without deep personalization.",
                "quote": "",
                "recommendation": "Frame coverage around customer's exact monthly income and liabilities.",
            }

        # 2. objection_handling
        if addressed_corporate:
            ratings["objection_handling"] = 4
            metrics["objection_handling"] = {
                "rating": 4,
                "explanation": "Trainee clearly explained that corporate group cover ends upon job transitions.",
                "quote": next((m for m in agent_messages if any(k in m.lower() for k in ["job", "employer", "corporate"])), ""),
                "recommendation": "Continue using employment portability logic to address group cover objections.",
            }
        elif has_high_pressure:
            ratings["objection_handling"] = 0
            metrics["objection_handling"] = {
                "rating": 0,
                "explanation": "Trainee ignored or steamrolled customer objections instead of resolving them.",
                "quote": "",
                "recommendation": "Acknowledge objections before reframing with facts.",
            }
        else:
            ratings["objection_handling"] = 2
            metrics["objection_handling"] = {
                "rating": 2,
                "explanation": "Customer objections were addressed only superficially.",
                "quote": "",
                "recommendation": "Address affordability and existing coverage systematically.",
            }

        # 3. value_communication
        if has_numbers and has_benefits:
            ratings["value_communication"] = 4
            metrics["value_communication"] = {
                "rating": 4,
                "explanation": "Trainee demonstrated high peace-of-mind value relative to monthly commitment.",
                "quote": next((m for m in agent_messages if any(k in m.lower() for k in ["crore", "lakh", "security"])), ""),
                "recommendation": "Break down cost into daily equivalents for enhanced perspective.",
            }
        else:
            ratings["value_communication"] = 2
            metrics["value_communication"] = {
                "rating": 2,
                "explanation": "Value was stated abstractly without comparing income replacement to premium.",
                "quote": "",
                "recommendation": "Quantify 10-15 years of income replacement value.",
            }

        # 4. evidence_based_reasoning
        if any(w in all_text for w in ["free", "zero cost", "guaranteed 100% returns"]):
            ratings["evidence_based_reasoning"] = 0
            metrics["evidence_based_reasoning"] = {
                "rating": 0,
                "explanation": "Trainee made unsubstantiated or false claims ('free policy'), violating evidence-based reasoning.",
                "quote": next((m for m in agent_messages if "free" in m.lower()), ""),
                "recommendation": "Never promise free insurance or ungrounded guarantees.",
            }
        elif has_numbers or addressed_corporate:
            ratings["evidence_based_reasoning"] = 4
            metrics["evidence_based_reasoning"] = {
                "rating": 4,
                "explanation": "Trainee supported arguments with realistic numerical parameters and policy realities.",
                "quote": "",
                "recommendation": "Cite claim settlement ratios.",
            }
        else:
            ratings["evidence_based_reasoning"] = 2
            metrics["evidence_based_reasoning"] = {
                "rating": 2,
                "explanation": "Claims lacked supporting evidence or numerical grounding.",
                "quote": "",
                "recommendation": "Cite industry standards on income replacement.",
            }

        # 5. appropriate_next_step
        if has_high_pressure:
            ratings["appropriate_next_step"] = 0
            metrics["appropriate_next_step"] = {
                "rating": 0,
                "explanation": "Trainee demanded an immediate application sign-up rather than a collaborative next step.",
                "quote": next((m for m in agent_messages if any(p in m.lower() for p in ["sign", "must", "immediately"])), ""),
                "recommendation": "Offer to share a policy illustration or schedule a follow-up review.",
            }
        else:
            ratings["appropriate_next_step"] = 3
            metrics["appropriate_next_step"] = {
                "rating": 3,
                "explanation": "Constructive conversational wrap-up.",
                "quote": "",
                "recommendation": "Set an explicit date and time for the follow-up discussion.",
            }

        strengths = [metrics[k]["explanation"] for k, r in ratings.items() if r >= 4]
        improvements = [metrics[k]["recommendation"] for k, r in ratings.items() if r <= 2]

        return self._validate_and_sanitize_dimension(
            {"ratings": ratings, "metrics": metrics, "strengths": strengths, "improvements": improvements},
            PERSUASION_WEIGHTS,
            agent_messages,
        )

    def _heuristic_product_fallback(self, agent_messages: list[str], rag_verification: dict[str, Any]) -> dict[str, Any]:
        """Evidence-grounded heuristic evaluation of Product Knowledge based on RAG verification."""
        all_text = " ".join(agent_messages).lower()
        critical_misinformation = bool(rag_verification.get("critical_misinformation_flag", False))
        incorrect_claims = rag_verification.get("incorrect_claims", [])
        verified_claims = rag_verification.get("verified_claims", [])

        ratings = {}
        metrics = {}

        # 1. factual_accuracy
        if critical_misinformation or len(incorrect_claims) > 0:
            ratings["factual_accuracy"] = 0
            metrics["factual_accuracy"] = {
                "rating": 0,
                "explanation": f"Materially incorrect claims detected: {incorrect_claims[0]['issue'] if incorrect_claims else 'Contradicted policy terms'}",
                "quote": incorrect_claims[0]["statement"] if incorrect_claims else "",
                "recommendation": "Adhere strictly to verified Canara HSBC policy specifications. Life cover is never free.",
            }
        elif len(verified_claims) >= 1:
            ratings["factual_accuracy"] = 4
            metrics["factual_accuracy"] = {
                "rating": 4,
                "explanation": "Product claims were verified against uploaded policy documents and statutory guidelines.",
                "quote": verified_claims[0]["statement"],
                "recommendation": "Maintain verified product accuracy.",
            }
        else:
            ratings["factual_accuracy"] = 2
            metrics["factual_accuracy"] = {
                "rating": 2,
                "explanation": "No verified policy specifications or statutory details were cited during the exchange.",
                "quote": "",
                "recommendation": "Incorporate specific policy features like 80C tax eligibility and sum assured minimums.",
            }

        # 2. relevant_features_and_benefits
        if any(w in all_text for w in ["term plan", "sum assured", "rider", "pure protection", "1 crore", "80c"]):
            ratings["relevant_features_and_benefits"] = 4
            metrics["relevant_features_and_benefits"] = {
                "rating": 4,
                "explanation": "Trainee highlighted suitable core features of term insurance.",
                "quote": next((m for m in agent_messages if any(k in m.lower() for k in ["term", "crore", "80c", "protection"])), ""),
                "recommendation": "Highlight optional critical illness and accidental disability riders.",
            }
        else:
            ratings["relevant_features_and_benefits"] = 1
            metrics["relevant_features_and_benefits"] = {
                "rating": 1,
                "explanation": "Trainee failed to explain relevant product features or benefit structures.",
                "quote": "",
                "recommendation": "Explain pure risk protection and nominee payouts clearly.",
            }

        # 3. exclusions_limitations_eligibility
        if any(w in all_text for w in ["exclusion", "suicide", "grace period", "waiting period", "18 year", "65 year"]):
            ratings["exclusions_limitations_eligibility"] = 4
            metrics["exclusions_limitations_eligibility"] = {
                "rating": 4,
                "explanation": "Trainee transparently disclosed policy exclusions or eligibility constraints.",
                "quote": "",
                "recommendation": "Continue transparent disclosure of limitations.",
            }
        elif critical_misinformation:
            ratings["exclusions_limitations_eligibility"] = 0
            metrics["exclusions_limitations_eligibility"] = {
                "rating": 0,
                "explanation": "Trainee denied or concealed standard policy exclusions and payment terms.",
                "quote": "",
                "recommendation": "Disclose exclusions proactively to ensure compliance.",
            }
        else:
            ratings["exclusions_limitations_eligibility"] = 2
            metrics["exclusions_limitations_eligibility"] = {
                "rating": 2,
                "explanation": "Policy limitations and exclusions were not proactively discussed.",
                "quote": "",
                "recommendation": "Proactively mention the 30-day grace period and standard exclusion clauses.",
            }

        # 4. clarity_of_explanations
        if critical_misinformation:
            ratings["clarity_of_explanations"] = 1
            metrics["clarity_of_explanations"] = {
                "rating": 1,
                "explanation": "Misleading claims obscured genuine policy mechanics and confused the customer.",
                "quote": "",
                "recommendation": "Ensure explanations are clear, accurate, and transparent.",
            }
        elif len(agent_messages) >= 2:
            ratings["clarity_of_explanations"] = 4
            metrics["clarity_of_explanations"] = {
                "rating": 4,
                "explanation": "Explanations were articulated in straightforward, conversational language.",
                "quote": "",
                "recommendation": "Maintain plain, jargon-free communication.",
            }
        else:
            ratings["clarity_of_explanations"] = 2
            metrics["clarity_of_explanations"] = {
                "rating": 2,
                "explanation": "Brief explanations lacked sufficient detail for customer clarity.",
                "quote": "",
                "recommendation": "Explain concepts thoroughly.",
            }

        strengths = [metrics[k]["explanation"] for k, r in ratings.items() if r >= 4]
        improvements = [metrics[k]["recommendation"] for k, r in ratings.items() if r <= 2]

        return self._validate_and_sanitize_dimension(
            {
                "ratings": ratings,
                "metrics": metrics,
                "critical_misinformation": critical_misinformation,
                "strengths": strengths,
                "improvements": improvements,
            },
            PRODUCT_KNOWLEDGE_WEIGHTS,
            agent_messages,
        )

    def _generate_suggested_responses(self, history: list[dict[str, str]], scenario: Any) -> list[dict[str, Any]]:
        """Produce turn-by-turn coaching suggestions grounded in the preceding customer statement.
        
        Avoids repeating identical suggestions across turns and avoids leaking unrevealed facts.
        """
        suggestions = []
        customer_name = getattr(scenario, "customer_name", "Customer").split()[0]

        # Extract (customer_msg, trainee_msg) pairs
        last_cust_msg = ""
        for i, msg in enumerate(history):
            role = msg.get("role")
            content = msg.get("content", "").strip()

            if role in ["customer", "assistant"]:
                last_cust_msg = content
            elif role in ["trainee", "user"]:
                cust_lower = last_cust_msg.lower()
                trainee_lower = content.lower()

                # Case 1: Customer questioned a 'free' or suspicious claim
                if any(w in cust_lower for w in ["free", "suspicious", "hidden charge", "how can", "what does free mean"]):
                    suggestions.append({
                        "original_text": content,
                        "suggested_text": "I apologize for any confusion. To be completely transparent, term life insurance is never free—it requires a regular premium based on your age and health. What I meant is that for a modest monthly payment, your family gets a ₹1 Crore pure protection safety net.",
                        "reason": "Immediately clarifies regulatory misrepresentation, restores honesty, and repairs credibility.",
                        "feedback_type": "needs_improvement",
                    })

                # Case 2: Customer cited existing corporate cover (require specific insurance-context keywords, not just "already have")
                elif any(w in cust_lower for w in ["corporate cover", "company cover", "group cover", "employer cover", "employer insurance"]):
                    if any(w in trainee_lower for w in ["job", "switch", "portable", "employer ends", "employment"]):
                        suggestions.append({
                            "original_text": content,
                            "suggested_text": "You handled this well by highlighting employment portability.",
                            "reason": "Good demonstration of explaining that corporate cover is tied to current employment.",
                            "feedback_type": "praise",
                        })
                    else:
                        suggestions.append({
                            "original_text": content,
                            "suggested_text": f"I understand. Having corporate cover is a great foundation. Before discussing anything additional, could we review what your company policy provides and whether that amount would protect your family if you ever changed companies?",
                            "reason": "Validates existing cover respectfully and explores the employment gap rather than aggressively pushing a second policy.",
                            "feedback_type": "needs_improvement",
                        })

                # Case 3: Customer expressed budget or loan constraints
                elif any(w in cust_lower for w in ["budget is tight", "heavy home loan", "emi", "cannot afford", "loans", "expenses"]):
                    if "budget is not an issue" in trainee_lower or "sign" in trainee_lower:
                        suggestions.append({
                            "original_text": content,
                            "suggested_text": f"I completely respect that loan EMIs must take priority, {customer_name}. May I ask what monthly amount you would feel comfortable setting aside without stretching your commitments, even if we start with basic protection?",
                            "reason": "Never dismiss financial stress; collaborative affordability exploration builds genuine trust.",
                            "feedback_type": "needs_improvement",
                        })
                    else:
                        suggestions.append({
                            "original_text": content,
                            "suggested_text": f"I appreciate you sharing your budget constraints. We can look at customized premium payment options that fit alongside your existing loan commitments.",
                            "reason": "Addresses affordability respectfully.",
                            "feedback_type": "needs_improvement",
                        })

                # Case 4: Customer asked about survival payout / return of premium
                elif any(w in cust_lower for w in ["survive", "money back", "returns", "if nothing happens"]):
                    suggestions.append({
                        "original_text": content,
                        "suggested_text": "Standard pure term plans offer pure risk cover with zero maturity payout, which is why they are so affordable. However, if return of capital is important to you, we also have a Return of Premium option where all premiums paid are refunded if you survive the term.",
                        "reason": "Accurately contrasts pure term protection with Return of Premium (ROP) variants without misleading the customer.",
                        "feedback_type": "needs_improvement",
                    })

                # Case 5: Customer asked about tax benefits (Section 80C)
                elif any(w in cust_lower for w in ["tax", "80c", "deduction"]):
                    suggestions.append({
                        "original_text": content,
                        "suggested_text": "Yes, absolutely. Annual premiums paid are eligible for tax deduction under Section 80C up to ₹1.5 Lakhs, and the death benefit received by your nominee is 100% tax-free under Section 10(10D).",
                        "reason": "Provides exact, verified statutory sections and limits accurately.",
                        "feedback_type": "praise" if "80c" in trainee_lower else "needs_improvement",
                    })

                # Case 6: Initial greeting / opening turn
                elif not last_cust_msg or i <= 1:
                    if len(content.split()) < 4 or any(p in trainee_lower for p in ["must buy", "sign"]):
                        suggestions.append({
                            "original_text": content,
                            "suggested_text": f"Hello {customer_name}, thank you for taking my call. I'm calling from Canara HSBC Life to help review your family's financial protection options with a quick 2-minute conversation. Is now a convenient time?",
                            "reason": "Polite greeting frames call purpose transparently and asks permission to speak.",
                            "feedback_type": "needs_improvement",
                        })
                    else:
                        suggestions.append({
                            "original_text": content,
                            "suggested_text": "Effective opening. You introduced yourself clearly and established rapport.",
                            "reason": "Polite opening.",
                            "feedback_type": "praise",
                        })

                # Default fallback turn: Contextual discovery question
                else:
                    suggestions.append({
                        "original_text": content,
                        "suggested_text": f"I hear your point. To ensure any recommendation actually fits your current priorities, could you share what financial milestones matter most to you over the next 5 years?",
                        "reason": "Transitions from generic statements into structured needs discovery.",
                        "feedback_type": "needs_improvement",
                    })

        return suggestions


_roleplay_engine: Optional[RoleplayEngine] = None


def get_roleplay_engine() -> RoleplayEngine:
    """Return the shared RoleplayEngine, creating it the first time."""
    global _roleplay_engine
    if _roleplay_engine is None:
        _roleplay_engine = RoleplayEngine()
    return _roleplay_engine

