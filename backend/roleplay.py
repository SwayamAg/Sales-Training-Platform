"""Offline fallbacks for the lead roleplay call.

When the LLM is unreachable the simulated customer still has to answer in
character, and the finished call still needs a scorecard. Both are built here
from the lead's profile and simple keyword signals in the transcript.
"""
import random
import re

from .models import Lead

EMPATHY_CUES = ["understand", "sorry", "appreciate", "i hear", "concern", "take your time", "valid point",
                "makes sense", "of course", "absolutely", "family", "worry", "comfortable", "no pressure", "thank"]
PRODUCT_CUES = ["premium", "cover", "sum assured", "term", "rider", "maturity", "tax", "80c", "claim", "nominee",
                "policy term", "benefit", "guaranteed", "return", "lakh", "crore", "payout", "waiver", "surrender"]
PERSUASION_CUES = ["protect", "secure", "future", "peace of mind", "imagine", "for example", "today", "value",
                   "only", "per day", "less than", "compared", "children", "education", "retirement", "start now"]
CLOSING_CUES = ["proceed", "sign", "documents", "send you", "whatsapp", "meet", "visit", "shall we", "go ahead",
                "book", "start the process", "details on"]


def _count(text: str, cues: list[str]) -> int:
    return sum(1 for cue in cues if cue in text)


def _first_name(lead: Lead) -> str:
    return (lead.name or "Customer").split()[0]


def _lakhs(amount: int | None) -> str:
    return f"{round((amount or 0) / 100000)} lakh"


def fallback_customer_reply(lead: Lead, history: list[dict]) -> str:
    """Next line for the simulated customer, chosen from the agent's last message."""
    agent_lines = [m["content"] for m in history if m["role"] == "agent"]
    customer_lines = {m["content"] for m in history if m["role"] == "customer"}
    last = (agent_lines[-1] if agent_lines else "").lower()
    turn = len(agent_lines)
    rng = random.Random(f"{lead.id}-{turn}")
    family = lead.family_profile or "married, two kids"
    older, busy = (lead.age or 35) > 50, (lead.annual_income or 0) > 1500000
    price_sensitive = (lead.annual_income or 0) < 500000 or (lead.cibil_score or 700) < 650

    def pick(options: list[str]) -> str:
        fresh = [o for o in options if o not in customer_lines]
        return rng.choice(fresh or options)

    if turn <= 1 and not customer_lines:
        return pick([
            "Hello? Haan, kaun bol raha hai?",
            "Yes, hello... who is this? I'm a little busy right now.",
            "Haan ji, boliye. Which company did you say?",
            "Hello. Is this a sales call? I only have a couple of minutes.",
        ])
    if re.search(r"\b(bye|goodbye|have a (good|nice) day)\b", last):
        return pick(["Okay, bye.", "Theek hai, bye.", "Alright, thank you. Bye."])
    if _count(last, CLOSING_CUES):
        discovery = sum(1 for line in agent_lines if "?" in line)
        if discovery >= 2:
            return pick(["Theek hai, send me the details on WhatsApp, I'll go through them with my family.",
                         "Okay, you can share the brochure. If the premium is fine, we can meet this weekend."])
        return pick(["Abhi decide nahi kar sakta. Call me after a few days.",
                     "Hmm, I need to think about it. You haven't really asked what I need."])
    if re.search(r"family|wife|husband|kids|children|dependent|married", last):
        return pick([f"Achha, family? Well, {family.lower()}, and they all depend on my income only.",
                     f"See, my situation is {family.lower()}. That's why I'm careful with money."])
    if re.search(r"income|salary|earn|monthly|annual", last):
        return pick([f"Roughly {_lakhs(lead.annual_income)} a year. Why do you need to know that?",
                     f"Around {_lakhs(lead.annual_income)} per annum, but there are many expenses also."])
    if re.search(r"existing|already have|any (other )?(policy|insurance)|currently (have|covered)", last):
        return pick(["I have one LIC policy my father took years ago. Not sure how much cover it gives.",
                     "Office gives some group cover. Isn't that enough?" if not older else
                     "I have an old endowment plan. It matures in a few years."])
    if re.search(r"goal|plan|future|need|worried|concern|retire|education|protect", last):
        need = lead.inferred_need or "securing the family"
        return pick([f"Honestly, my main worry is {need.lower()}.",
                     "Kids' education is the big thing on my mind. And maybe retirement later."
                     if not older else "Retirement is close, I want something safe, no risk."])
    if re.search(r"premium|cost|price|how much|amount|afford|per (month|year)", last):
        if price_sensitive:
            return pick(["Itna? That's too much for me right now. Is there a smaller option?",
                         "Monthly I can't spare much, EMI is already going on."])
        return pick(["What exactly will I get for that premium? Is any part of it returned?",
                     "Hmm, okay. And is that fixed for the whole term or will it increase?"])
    if re.search(r"tax|80c|10\(10d\)|deduction", last):
        return pick(["Tax benefit is good, my CA keeps telling me to save tax.",
                     "Achha, so I can claim it under 80C? That helps a bit."])
    if _count(last, PRODUCT_CUES):
        return pick(["What happens if I miss a premium payment?",
                     "Is the payout guaranteed? I've heard claims get rejected.",
                     "And if nothing happens to me, do I get anything back?",
                     "How is this better than just putting money in an FD?" if busy else
                     "Samjha nahi properly, can you explain simply?"])
    objections = ["I already have a policy, I don't think I need another one.",
                  "Dekhiye, I'm a bit busy. Can you tell me quickly what this is about?",
                  "Insurance companies always make it complicated. Why should I trust this?",
                  "Will this be expensive? Money is tight these days."]
    if older:
        objections.append("At my age, will they even give me cover?")
    return pick(objections)


def heuristic_call_scores(history: list[dict], length_penalty: int) -> dict:
    """Scorecard built from transcript signals when the AI evaluator is unavailable."""
    agent_lines = [m["content"] for m in history if m["role"] == "agent"]
    agent_text = " ".join(agent_lines).lower()
    questions = sum(1 for line in agent_lines if "?" in line)

    empathy = min(95, 25 + 9 * _count(agent_text, EMPATHY_CUES) + 4 * questions)
    product = min(95, 20 + 8 * _count(agent_text, PRODUCT_CUES))
    persuasion = min(95, 20 + 8 * _count(agent_text, PERSUASION_CUES) + 6 * min(3, _count(agent_text, CLOSING_CUES)))
    scores = {
        "empathy_score": max(0, empathy - length_penalty),
        "product_knowledge_score": max(0, product - length_penalty),
        "persuasion_score": max(0, persuasion - length_penalty),
    }
    overall = sum(scores.values()) / 3
    weakest = min(scores, key=scores.get)
    advice = {
        "empathy_score": "Acknowledge the customer's concerns before answering them, and ask more about their family and goals.",
        "product_knowledge_score": "Use concrete plan facts — cover amount, premium, policy term, tax benefit — instead of general statements.",
        "persuasion_score": "Link the plan to what the customer told you, give a simple example, and end by proposing a clear next step.",
    }[weakest]
    feedback = (f"You asked {questions} discovery question{'s' if questions != 1 else ''} across {len(agent_lines)} "
                f"message{'s' if len(agent_lines) != 1 else ''}. {advice}")

    def line_score(line: str) -> int:
        low = line.lower()
        return _count(low, EMPATHY_CUES) + _count(low, PRODUCT_CUES) + _count(low, PERSUASION_CUES) + ("?" in line)

    ranked = sorted(agent_lines, key=line_score)
    suggestions = [{
        "original_agent_text": line,
        "suggested_better_text": "I understand. May I ask what matters most to you right now — your family's security, "
                                 "tax saving, or building savings? Then I can show only what fits you.",
        "reason": "Pairs empathy with a discovery question so the pitch can be tailored.",
    } for line in ranked[:2] if line_score(line) <= 1]

    return {
        **scores,
        "feedback": feedback,
        "customer_verdict": "Will Buy" if overall >= 70 else "Maybe" if overall >= 45 else "Will Not Buy",
        "likelihood_percentage": round(max(5, min(90, overall))),
        "suggested_responses": suggestions,
        "highlights": {"strongest": ranked[-1] if ranked else "", "weakest": ranked[0] if ranked else ""},
        "scored_by": "offline",
    }
