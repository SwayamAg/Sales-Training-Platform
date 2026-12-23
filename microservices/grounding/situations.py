"""Customer situations per policy topic, shared by Scenario questions (mcq-gen-service) and remedial
lessons (video-gen-service): who the customer is and what worries them, the words a good explanation
uses, and what a strong agent does besides giving the figure."""
from typing import Dict, List, Tuple

CUSTOMERS = ["Mr. Rakesh Iyer", "Mrs. Kavita Nair", "Mr. Sandeep Joshi", "Ms. Ananya Rao", "Mr. Farhan Qureshi",
             "Mrs. Meena Pillai", "Mr. Harpreet Singh", "Mrs. Deepa Kulkarni", "Mr. Arjun Menon", "Ms. Pooja Bansal"]

# topic -> (situation, extra rubric words, what a strong answer does besides giving the figure).
# {name} is the customer, {first} their title and surname for later mentions, {title} the product.
SITUATIONS: Dict[str, Tuple[str, List[str], str]] = {
    "Free-look Period": (
        "{name} bought {title} through you and received the policy document a few days ago. A relative has "
        "since told them the premium is too high for their budget, and they call you upset, saying they "
        "feel stuck with a policy they cannot afford. How do you respond, and what can {first} do now?",
        ["free look", "refund"],
        "Stay calm, acknowledge the worry, explain the free-look window and how to return the policy for a "
        "refund (less any deductions the brochure lists), and check whether a lower premium would solve the "
        "real problem first."),
    "Grace Period": (
        "{name} holds {title}. Their salary has been delayed, the premium due date has just passed and the "
        "premium is still unpaid. They are worried that their family is no longer protected. What do you "
        "tell {first}?",
        ["grace", "covered"],
        "Reassure them that cover continues during the grace period, give the exact period, and agree when "
        "they will pay so the policy does not lapse."),
    "Suicide Exclusion": (
        "While you are explaining {title}, {name} goes quiet and then asks what their family would receive "
        "if the policyholder died by suicide in the early years of the policy. How do you answer clearly "
        "and with care?",
        ["suicide"],
        "Answer honestly and gently, state the exclusion period and what is paid instead, without judging; "
        "if the question sounds personal, show concern and point them to support."),
    "Policy Revival": (
        "{name} stopped paying {title} premiums when they lost their job, and the policy has lapsed. Now "
        "they are working again and ask whether they can restart it, or whether everything they paid is "
        "lost. What do you tell {first}?",
        ["reviv", "lapse"],
        "Acknowledge the setback, explain that the policy can be revived within the revival period from the "
        "first unpaid premium, and what revival needs (unpaid premiums, interest, possibly health details)."),
    "Policy Loan": (
        "{name} needs money urgently for their daughter's college admission. They have been paying "
        "{title} premiums for several years and ask whether they have to surrender the policy to get cash. "
        "What do you suggest?",
        ["loan", "surrender value"],
        "Show them they need not give up the cover: explain the policy loan, its limits against the "
        "surrender value, and what happens if the loan and interest are not repaid."),
    "Surrender Value": (
        "{name} says they want to stop {title} and take out whatever money has built up in it. What do "
        "you explain to {first} before they decide?",
        ["surrender"],
        "Find out why first, explain what surrender pays and what cover and benefits they would give up, "
        "and mention alternatives such as a policy loan."),
    "Guaranteed Loyalty Addition": (
        "{name} is comparing {title} with a bank fixed deposit and says: \"Tell me plainly, what extra do I "
        "get for staying with this plan till the end?\" How do you answer?",
        ["loyalty addition", "guaranteed"],
        "Explain the guaranteed loyalty addition with its exact figure, when it is paid, and why it rewards "
        "staying invested, in plain words."),
    "Survival Benefit": (
        "{name} has two children and asks: \"If I am alive through the policy term of {title}, what money "
        "do I actually get back, and when?\" How do you explain it?",
        ["survival benefit", "guaranteed"],
        "Explain the survival and maturity payouts with their exact figures and timing, and link them to the "
        "customer's goal (for example the children's education)."),
    "Guaranteed Income": (
        "{name} is close to retirement and wants a steady income. They ask how much {title} would pay them "
        "regularly and for how long. How do you answer?",
        ["income", "guaranteed"],
        "Give the guaranteed income with its exact figure and duration, and tie it to the income they need."),
    "Death Benefit": (
        "{name} is the only earner in a young family. They ask what their family would receive from {title} "
        "if something happened to them during the policy term. How do you answer?",
        ["death", "family"],
        "Answer with care, give the death benefit with its exact figure or basis, and check the cover is "
        "enough for the family's needs."),
    "Maturity Benefit": (
        "{name} asks: \"If I keep paying {title} until the end, what will I receive on maturity?\" How do "
        "you answer?",
        ["maturity"],
        "Explain the maturity benefit with its exact figure and what it includes, in plain words."),
    "Eligibility": (
        "{name} wants to buy {title} for their father and asks whether his age allows him to take the plan. "
        "What do you tell them?",
        ["age"],
        "State the age limit that applies, and if the father is outside it, suggest a suitable alternative."),
    "Premium Payment Term": (
        "{name} likes {title} but worries about committing to premiums for too many years. They ask how "
        "long they would have to keep paying. What do you tell {first}?",
        ["premium"],
        "Give the premium payment term with its figure, compare it with the cover period, and relate it to "
        "their earning years."),
    "Policy Term": (
        "{name} asks how long {title} would protect them, and whether that suits someone their age. What "
        "do you tell {first}?",
        ["policy term"],
        "Give the policy term with its figure and relate it to the customer's goals and age."),
}
GENERIC = (
    "{name} is interested in {title} but is unsure about the {topic_lower} and how it affects them. They ask "
    "you to explain it before they decide. What do you tell {first}?",
    [],
    "Explain the {topic_lower} in plain words with the exact figure from the brochure, and relate it to the "
    "customer's situation.")


# For a topic with several brochure figures, the sentence a scenario's situation is really about
# (the loan scenario asks "do I have to surrender to get cash?": the loan limit, not the interest rate)
PREFERRED = {
    "Policy Loan": ("maximum", "surrender value", "minimum loan"),
    "Grace Period": ("grace period of",),
    "Suicide Exclusion": ("suicide within", "within"),
    "Policy Revival": ("revival period",),
    "Free-look Period": ("free-look period of", "free look period of", "days"),
    "Survival Benefit": ("end of policy term", "survival benefit"),
    "Death Benefit": ("sum assured on death", "higher of"),
}


def situation_score(topic: str, sentence: str) -> int:
    """Higher for the sentence a topic's scenario should be built on (0 when nothing matches)."""
    lower = sentence.lower()
    prefs = PREFERRED.get(topic, ())
    return next((len(prefs) - i for i, p in enumerate(prefs) if p in lower), 0)
