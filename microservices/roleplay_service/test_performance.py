"""Performance-based lead assignment rules (performance.py): profiles, gate, tiers, lead fit and the hand-out.

    python -m pytest microservices/roleplay_service/test_performance.py
"""
from types import SimpleNamespace

from microservices.roleplay_service.performance import build_profile, fit, lead_types, level, plan
from microservices.testkit import passed_attempt, scored_call


def lead(id=1, wealth_segment="Mass Market", need="", source="Partner lead", confidence="Medium", age=35,
         occupation="Salaried Professional", location="Urban tier 1", income=400000, cibil=720):
    """A lead-like object for matching tests."""
    return SimpleNamespace(id=id, wealth_segment=wealth_segment, inferred_need=need, intent="", lead_source=source,
                           confidence_level=confidence, age=age, occupation=occupation, location=location,
                           annual_income=income, cibil_score=cibil, name=f"Lead {id}")


def profile(mcq=1.0, tf=1.0, scenario=1.0, calls=None, passed=True, soft=None):
    """A learner profile built from one test attempt and the given calls."""
    extra = {"empathy_score": soft[0], "persuasion_score": soft[1]} if soft else {}
    attempts = [passed_attempt(7, mcq=mcq, true_false=tf, scenario=scenario, passed=passed, **extra)]
    return build_profile(7, attempts, calls if calls is not None else [scored_call(7)])


def test_skills_blend_tests_and_calls_with_the_agreed_weights():
    """Skill scores blend test parts and calls with the agreed weights."""
    p = profile(mcq=0.5, tf=1.0, scenario=0.7, calls=[scored_call(7, persuasion=8, empathy=4, domain_knowledge=6)],
                soft=(60, 20))
    assert p.skills["product_knowledge"] == round(0.4 * 5 + 0.2 * 10 + 0.4 * 6, 2)       # 6.4
    assert p.skills["judgement"] == 7.0
    assert p.skills["persuasion"] == round(0.75 * 8 + 0.25 * 2, 2)                       # 6.5
    assert p.skills["empathy"] == round(0.75 * 4 + 0.25 * 6, 2)                          # 4.5
    assert [level(p.skills[s]) for s in ("judgement", "persuasion", "empathy")] == ["Strong", "Developing", "Weak"]


def test_only_the_latest_attempt_per_test_and_the_last_three_calls_count():
    """Only each test's latest attempt and the last three calls count."""
    old = passed_attempt(7, mcq=0.0, at="2026-01-01T00:00:00Z")
    new = passed_attempt(7, mcq=1.0, at="2026-02-01T00:00:00Z", id=2)
    calls = [scored_call(7, persuasion=0, at="2026-01-01"), *[scored_call(7, persuasion=9, at=f"2026-02-0{d}") for d in (1, 2, 3)]]
    p = build_profile(7, [old, new], calls)
    assert p.parts["mcq"] == 10.0 and p.parts["roleplay_persuasion"] == 9.0 and p.parts["calls_counted"] == 3


def test_a_missing_part_is_left_out_not_counted_as_zero():
    """A missing part is left out of a score, not counted as zero."""
    p = build_profile(7, [], [scored_call(7, domain_knowledge=8)])
    assert p.skills["product_knowledge"] == 8.0 and p.skills["judgement"] is None


def test_the_gate_needs_a_pass_a_scored_call_and_no_compliance_hold():
    """Leads need a passed test, a scored call and no compliance hold."""
    assert profile(passed=False).blockers == ["Pass an assessment"]
    assert profile(calls=[]).blockers == ["Complete a scored roleplay call (100+ words)"]
    held = profile(calls=[scored_call(7, flags=["high"], at="2026-02-02"), scored_call(7, at="2026-02-01")])
    assert held.compliance == "Hold" and not held.eligible and held.tier is None
    # a clean call after the flagged one lifts the hold; the flag still counts as a warning
    lifted = profile(calls=[scored_call(7, at="2026-02-03"), scored_call(7, flags=["high"], at="2026-02-02")])
    assert lifted.compliance == "Warning" and lifted.eligible


def test_tiers_set_the_cap_and_segments():
    """Each tier sets how many leads and which wealth segments a learner gets."""
    starter = profile(mcq=0.3, tf=0.3, scenario=0.3, calls=[scored_call(7, 4, 4, 4)])
    assert (starter.tier, starter.cap, starter.segments) == ("Starter", 5, ["Mass Market", "Emerging Affluent"])
    silver = profile(mcq=0.6, tf=0.6, scenario=0.6, calls=[scored_call(7, 6, 6, 6)])
    assert (silver.tier, silver.cap) == ("Silver", 10) and "Affluent" in silver.segments
    gold = profile()  # 8.4 / 10 / 6 / 6
    assert (gold.tier, gold.cap) == ("Gold", 15) and "Urban HNI" in gold.segments and "Ultra HNI" not in gold.segments
    platinum = profile(calls=[scored_call(7, 9, 9, 9)])
    assert (platinum.tier, platinum.cap) == ("Platinum", 20) and "Ultra HNI" in platinum.segments
    # a compliance warning keeps an otherwise Platinum learner at Silver
    warned = profile(calls=[scored_call(7, 9, 9, 9, flags=["medium"])])
    assert warned.tier == "Silver"


def test_lead_types():
    """Leads are classified into the expected types."""
    assert lead_types(lead(confidence="Low")) == ["cold"]
    assert lead_types(lead(need="Child-goal protection")) == ["family"]
    assert lead_types(lead(need="Loan protection")) == ["numbers"]
    assert lead_types(lead(occupation="Business Owner")) == ["complex"]
    assert lead_types(lead(confidence="High", source="Bank branch referral")) == ["warm"]
    assert lead_types(lead(age=55, location="Rural Village")) == ["family", "complex"]


def test_strong_persuasion_gets_cold_leads_first():
    """Strong persuaders are matched to cold leads first."""
    p = profile(calls=[scored_call(7, persuasion=9, empathy=5, domain_knowledge=6)], scenario=0.5)
    cold, family = lead(1, confidence="Low"), lead(2, need="Family protection")
    assert fit(p, cold)[0] > fit(p, family)[0]
    assert "strong persuasion" in fit(p, cold)[1]


def test_strong_empathy_gets_family_leads_and_weak_persuasion_is_steered_away_from_cold_ones():
    """Strong empathy gets family leads; weak persuaders get no cold-only leads."""
    p = profile(calls=[scored_call(7, persuasion=3, empathy=9, domain_knowledge=6)])
    assert "strong empathy" in fit(p, lead(1, need="Child-goal protection"))[1]
    assert fit(p, lead(2, need="Return of premium curiosity"))[0] is None        # only cold: not given
    assert fit(p, lead(3, need="Return of premium curiosity", confidence="High",
                       source="Bank branch referral"))[0] is not None          # warm leads always can be


def test_customers_over_60_need_clean_compliance_and_empathy_of_6():
    """Customers over 60 go only to learners with clean compliance and empathy of 6+."""
    senior = lead(1, age=64)
    assert fit(profile(calls=[scored_call(7, empathy=7)]), senior)[0] is not None
    assert fit(profile(calls=[scored_call(7, empathy=5)]), senior)[0] is None
    assert fit(profile(calls=[scored_call(7, empathy=8, flags=["low"])]), senior)[0] is None


def test_outside_the_tier_no_lead_is_given():
    """No lead is given outside the learner's tier."""
    starter = profile(mcq=0.3, tf=0.3, scenario=0.3, calls=[scored_call(7, 4, 4, 4)])
    assert fit(starter, lead(wealth_segment="Ultra HNI"))[0] is None


def test_the_hand_out_is_fair_respects_caps_and_skips_ineligible_learners():
    """Leads are shared fairly within caps, skipping ineligible learners."""
    a = build_profile(1, [passed_attempt(1, mcq=0.3, true_false=0.3, scenario=0.3)], [scored_call(1, 4, 4, 4)])  # Starter, 5
    b = build_profile(2, [passed_attempt(2, mcq=0.3, true_false=0.3, scenario=0.3)], [scored_call(2, 4, 4, 4)])
    blocked = build_profile(3, [passed_attempt(3, passed=False)], [scored_call(3)])
    pool = [lead(i) for i in range(1, 15)]
    load = {1: 3}  # learner 1 already holds 3 open leads
    assigned, report = plan(pool, [a, b, blocked], load)
    per = report["per_learner"]
    assert per == {1: 2, 2: 5} and 3 not in per          # caps: 3+2 = 5 and 0+5 = 5
    assert load == {1: 5, 2: 5}
    assert len({l.id for l, _, _ in assigned}) == len(assigned)  # no lead twice
    assert all(why for _, _, why in assigned)
