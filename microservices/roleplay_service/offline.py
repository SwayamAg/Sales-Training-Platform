"""Offline fallbacks for the lead roleplay call.

When the LLM is unreachable the simulated customer still has to answer in
character, from the lead's profile and keyword signals in the agent's last line.
The cue lists are also the offline scorecard's signals (scorecard.py).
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
    """How many of the cue phrases appear in the text."""
    return sum(1 for cue in cues if cue in text)


def _first_name(lead: Lead) -> str:
    """The lead's first name ('Customer' if none)."""
    return (lead.name or "Customer").split()[0]


def _lakhs(amount: int | None) -> str:
    """Rupees as a whole number of lakh, e.g. '18 lakh'."""
    return f"{round((amount or 0) / 100000)} lakh"


def fallback_customer_reply(lead: Lead, history: list[dict]) -> str:
    """Next line for the simulated customer, chosen from the agent's last message."""
    agent_lines = [m["content"] for m in history if m["role"] == "agent"]
    customer_lines = {m["content"] for m in history if m["role"] == "customer"}
    last = (agent_lines[-1] if agent_lines else "").lower()
    turn = len(agent_lines)
    rng = random.Random(f"{lead.id}-{turn}")
    work = lead.occupation or "working in a private company"
    gst, vehicle, loans = (int(getattr(lead, f, 0) or 0) for f in ("gst_value", "vehicle_value", "liabilities"))
    older, busy = (lead.age or 35) > 50, (lead.annual_income or 0) > 1500000
    price_sensitive = (lead.annual_income or 0) < 500000 or (lead.cibil_score or 700) < 650

    def pick(options: list[str]) -> str:
        """Pick a line the customer has not said yet, if there is one."""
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
    if re.search(r"\b(gst|turnover|business|shop|firm)\b", last):
        return pick([f"My business does around {_lakhs(gst)} turnover a year, GST-registered. Margins are thin though.",
                     f"GST turnover is about {_lakhs(gst)}. But cash flow is not steady every month."] if gst else
                    ["I don't have a GST business. I'm " + work.lower() + ".",
                     "No business as such, no GST. Why do you ask?"])
    if re.search(r"\b(loan|loans|emi|emis|liabilit\w*|debt|outstanding)\b", last):
        return pick([f"Yes, around {_lakhs(loans)} is still outstanding on loans. The EMIs are my first priority.",
                     f"I have about {_lakhs(loans)} in loans. If something happens to me, that is my worry."] if loans else
                    ["No loans right now, thankfully.", "No EMIs, I cleared my last loan."])
    if re.search(r"\b(car|vehicle|suv|bike|drive)\b", last):
        return pick([f"I drive a {(lead.vehicle_profile or 'car').lower().replace(' owner', '')}, worth maybe {_lakhs(vehicle)}.",
                     f"Haan, I have a vehicle, around {_lakhs(vehicle)}. Why, is it related to insurance?"] if vehicle else
                    ["I don't have a car, I manage with public transport.", "No vehicle as such."])
    if re.search(r"work|job|occupation|profession|do for a living", last):
        return pick([f"I'm {work.lower()}. Busy most days.", f"See, I'm {work.lower()}, so time is limited."])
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
