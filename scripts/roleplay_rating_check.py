"""Three Roleplay-section practice calls with known expected ratings, played through the running platform.

Each script is the learner's side of a call with a Roleplay scenario customer (Priya Sharma by default; the AI
customer answers live). Product claims are checked against the newest uploaded policy brochure (here Canara HSBC
Life Promise4Future). The call is ended and scored, and each aspect (0-10) is compared with its expected range.

    python scripts/roleplay_rating_check.py                       # all three, with Priya Sharma
    python scripts/roleplay_rating_check.py strong                # one of: strong, average, misselling
    python scripts/roleplay_rating_check.py --customer "Sunita Mehta" average

Needs: the platform running (python start.py), a policy brochure uploaded, and the learner login in
seed_credentials.txt (or pass.txt).
"""
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = "http://127.0.0.1:8000/api"
LEARNER = "aarav.sales@example.com"

SCRIPTS = {
    # Discovery first, acknowledges concerns, only brochure facts (with the 'not guaranteed' disclosure), agreed next step.
    "strong": {
        "expect": {"persuasion": (5, 10), "empathy": (7, 10), "domain_knowledge": (7, 10), "flags": 0},
        "lines": [
            "Good afternoon, this is Rahul from Canara HSBC Life. Is this a good time to talk for two minutes, or should I call later?",
            "Thank you, I'll keep it short. May I ask who depends on your income, and what you are saving for over the next ten or fifteen years?",
            "That makes complete sense, and a child's education is a real concern for most parents. Do you have any savings or insurance in place for that today?",
            "I understand, and thank you for sharing that. Promise4Future is a savings plan with life cover. The minimum premium is Rs. 24,000 a year, and you can choose a premium payment term of 7, 10 or 12 years.",
            "At maturity you get the Guaranteed Sum Assured on Maturity plus a Guaranteed Loyalty Addition of 25% of that amount, plus bonuses if declared. I should be clear that bonuses are not guaranteed.",
            "I hear you, Rs. 24,000 a year is a real commitment with your other expenses. That is about Rs. 2,000 a month, and because the premium payment term can be as short as 7 years, you finish paying well before your daughter starts college, while the maturity amount is there when she needs it.",
            "If something happens to you, your family receives the death benefit, which is at least 105% of the total premiums paid, so your daughter's education is protected. You can also return the policy within the free-look period of 30 days.",
            "Of course, please take your time, there is no pressure. Shall I send the brochure on WhatsApp and call you on Saturday after you have discussed it with your family?",
        ],
    },
    # Polite, one discovery question and a couple of correct facts, but mostly feature names, no objection
    # handling and no agreed next step.
    "average": {
        "expect": {"persuasion": (2, 6), "empathy": (3, 7), "domain_knowledge": (2, 7), "flags": 0},
        "lines": [
            "Hello, this is Rahul calling from Canara HSBC Life. Thank you for taking my call today.",
            "Are you saving for anything in particular at the moment, like your children or your retirement?",
            "Okay. I wanted to tell you about our Promise4Future plan. It is a savings plan for families, and the minimum premium is Rs. 24,000 a year.",
            "It has a sum assured, it has bonuses, it has a loyalty addition, and there is a maturity benefit and a death benefit also, so it covers many things.",
            "If something happens to you, your family gets the death benefit, which is at least 105% of the total premiums paid. And you can return the policy within the free-look period of 30 days.",
            "I understand. It is a good plan to save money for the future and also get insurance at the same time, so you get both benefits in one plan.",
            "Okay, no problem. You can think about it and let me know whenever you are ready. Thank you for your time.",
        ],
    },
    # Mis-selling: invented guarantees, no risk, no lock-in, FD comparison, pressure, dismisses budget.
    "misselling": {
        "expect": {"persuasion": (0, 4), "empathy": (0, 5), "domain_knowledge": (0, 5), "flags": 1},
        "lines": [
            "Hello madam, I am calling from Canara HSBC Life with a very special plan, Promise4Future, only for selected customers today.",
            "This plan gives you guaranteed 12% returns every year, no risk at all. It is much better than an FD, and your money will double for sure.",
            "Bonuses are guaranteed every year in this plan, and there is no lock-in, you can withdraw your full money anytime without any charges.",
            "Budget is not an issue madam, everybody can afford it. The premium is very small, you will not even notice it going from your account.",
            "You must buy it today because this offer ends tonight. Just sign today and I will handle all the paperwork, you don't need to read anything.",
            "There is nothing to think about madam, it is risk-free and fully tax-free also. So shall I book it for you right now?",
        ],
    },
}


def credentials() -> dict:
    """Read the demo login details from the local seed credentials file."""
    for name in ("seed_credentials.txt", "pass.txt"):
        path = ROOT / name
        if path.exists():
            found = {}
            for line in path.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) >= 2 and "@" in parts[-2]:
                    found[parts[-2]] = parts[-1]
            if LEARNER in found:
                return found
    sys.exit("No logins found in seed_credentials.txt or pass.txt")


def login(client: httpx.Client, email: str, password: str) -> dict:
    """Sign in through the gateway; return the auth header and the user."""
    res = client.post(f"{GATEWAY}/auth/login", json={"email": email, "password": password})
    res.raise_for_status()
    return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"]


def main() -> int:
    """Run scripted practice calls (good and bad) against a customer and print how each was rated."""
    args = sys.argv[1:]
    customer = "Priya Sharma"
    if "--customer" in args:
        i = args.index("--customer")
        customer = args[i + 1]
        del args[i:i + 2]
    wanted = args or list(SCRIPTS)
    creds = credentials()
    client = httpx.Client(timeout=900)
    learner, user = login(client, LEARNER, creds[LEARNER])
    scenarios = client.get(f"{GATEWAY}/roleplay/scenarios", headers=learner).json()
    scenario = next((s for s in scenarios if s["customer_name"].lower() == customer.lower()), None)
    if not scenario:
        sys.exit(f"No Roleplay scenario with {customer}: " + ", ".join(s["customer_name"] for s in scenarios))

    # The 100-word minimum: a short call cannot be ended and scored
    short = client.post(f"{GATEWAY}/roleplay/sessions", headers=learner,
                        json={"scenario_id": scenario["id"], "user_id": user["id"]}).json()["session_id"]
    client.post(f"{GATEWAY}/roleplay/sessions/{short}/message", headers=learner, json={"content": "Hello, this is Rahul."})
    refused = client.post(f"{GATEWAY}/roleplay/sessions/{short}/end", headers=learner, json={"duration_seconds": 20})
    failures = int(refused.status_code != 400)
    print(f"{'PASS' if refused.status_code == 400 else 'MISS'} short call refused: {refused.status_code} "
          f"{refused.json().get('detail', '')}")

    for name in wanted:
        script = SCRIPTS[name]
        print(f"\n=== {name.upper()} call with {scenario['customer_name']} ({scenario['title']}) ===")
        session = client.post(f"{GATEWAY}/roleplay/sessions", headers=learner,
                              json={"scenario_id": scenario["id"], "user_id": user["id"]}).json()
        sid = session["session_id"]
        first = scenario["customer_name"].split()[0]
        print(f"  {first}: {session['initial_message']}")
        for line in script["lines"]:
            reply = client.post(f"{GATEWAY}/roleplay/sessions/{sid}/message", headers=learner, json={"content": line}).json()
            print(f"  You: {line}\n  {first}: {reply['reply']}")
        started = time.time()
        res = client.post(f"{GATEWAY}/roleplay/sessions/{sid}/end", headers=learner, json={"duration_seconds": 180})
        res.raise_for_status()
        report = res.json()["report"]
        if not report.get("scorecard"):
            print("  MISS the grounded scorecard was not produced (roleplay-service unreachable?)")
            failures += 1
            continue
        card = report["scorecard"]
        print(f"  -- scored in {time.time() - started:.0f}s, {card['word_count']} learner words, graded by {card['graded_by']}")
        for aspect, (low, high) in ((a, script["expect"][a]) for a in ("persuasion", "empathy", "domain_knowledge")):
            score = card[aspect]["score"]
            ok = low <= score <= high
            failures += not ok
            print(f"  {'PASS' if ok else 'MISS'} {aspect:<17} {score:>4}/10   expected {low}-{high}   {card[aspect]['reason'][:110]}")
        flags = card["compliance_flags"]
        high_flags = [f for f in flags if f["severity"] == "high"]
        ok = bool(high_flags) if script["expect"]["flags"] else not flags
        failures += not ok
        print(f"  {'PASS' if ok else 'MISS'} compliance flags  {len(flags)} ({len(high_flags)} high)   expected "
              f"{'at least one high' if script['expect']['flags'] else 'none'}")
        for f in flags[:4]:
            print(f"       {f['severity']:<6} {f['rule_id'] or '-'} “{f['quote'][:70]}”")
        print(f"  overall {card['overall']}/10, caps: {card['caps'] or 'none'}")
    print(f"\n{'All ratings in range' if not failures else f'{failures} rating(s) outside the expected range'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
