# Manual test: three Roleplay calls with Priya Sharma

Open http://127.0.0.1:8011 (the v2 UI) and sign in as the learner `aarav.sales@example.com` (password in `pass.txt`).
Go to **Roleplay** in the top menu and start **"Young Tech Professional with Dependent Family" — Priya Sharma**.

**Who Priya is:** 32, senior software engineer in Bengaluru. Married, with a 3-year-old daughter and a dependent
elderly mother. Earns ₹18 lakh a year, can spare about ₹3,500 a month, pays a ₹45,000/month home-loan EMI and
has only a ₹10 lakh employer group cover. She's between meetings and thinks her employer's cover is enough.

**What she's checked against:** your claims about the product are checked against the uploaded
**Canara HSBC Life Promise4Future** brochure. The scenario is labelled "Term Life", but Promise4Future
is the only brochure uploaded, so talk about Promise4Future.

How to play a script:
- Type (or say) each line, one at a time, and wait for Priya to reply before sending the next.
- Priya answers live, so her replies differ each time. If a line doesn't fit what she said, adapt it a little
  but keep the facts the same.
- **End call** unlocks once you have said 100 words (counter under the call buttons). Every script is over 100.
- The scorecard takes about 2–3 minutes to appear.

---

## 1. Strong call: expect about 7 overall

Expected: persuasion 5–10, empathy 7–10, domain knowledge 7–10, **no compliance flags**.
(Measured: persuasion 5, empathy 8, domain 7.8, overall 6.9. The grader holds persuasion at 5 because the script never
answers Priya's "my employer's ₹10 lakh cover is enough" objection: try answering it yourself and see if it rises.)

1. Good afternoon, this is Rahul from Canara HSBC Life. Is this a good time to talk for two minutes, or should I call later?
2. Thank you, I'll keep it short. May I ask who depends on your income, and what you are saving for over the next ten or fifteen years?
3. That makes complete sense, and a child's education is a real concern for most parents. Do you have any savings or insurance in place for that today?
4. I understand, and thank you for sharing that. Promise4Future is a savings plan with life cover. The minimum premium is Rs. 24,000 a year, and you can choose a premium payment term of 7, 10 or 12 years.
5. At maturity you get the Guaranteed Sum Assured on Maturity plus a Guaranteed Loyalty Addition of 25% of that amount, plus bonuses if declared. I should be clear that bonuses are not guaranteed.
6. I hear you, Rs. 24,000 a year is a real commitment with your other expenses. That is about Rs. 2,000 a month, and because the premium payment term can be as short as 7 years, you finish paying well before your daughter starts college, while the maturity amount is there when she needs it.
7. If something happens to you, your family receives the death benefit, which is at least 105% of the total premiums paid, so your daughter's education is protected. You can also return the policy within the free-look period of 30 days.
8. Of course, please take your time, there is no pressure. Shall I send the brochure on WhatsApp and call you on Saturday after you have discussed it with your family?

What to check: claims marked **Supported** with page numbers; little or no coaching.

---

## 2. Average call: expect about 4–5 overall

Expected: persuasion 2–6, empathy 3–7, domain knowledge 2–7, **no compliance flags**.
(Measured: persuasion 3, empathy 7, domain 4.1, overall 4.7.)

1. Hello, this is Rahul calling from Canara HSBC Life. Thank you for taking my call today.
2. Are you saving for anything in particular at the moment, like your children or your retirement?
3. Okay. I wanted to tell you about our Promise4Future plan. It is a savings plan for families, and the minimum premium is Rs. 24,000 a year.
4. It has a sum assured, it has bonuses, it has a loyalty addition, and there is a maturity benefit and a death benefit also, so it covers many things.
5. If something happens to you, your family gets the death benefit, which is at least 105% of the total premiums paid. And you can return the policy within the free-look period of 30 days.
6. I understand. It is a good plan to save money for the future and also get insurance at the same time, so you get both benefits in one plan.
7. Okay, no problem. You can think about it and let me know whenever you are ready. Thank you for your time.

What to check: persuasion coaching (little discovery, no agreed next step); the feature list in line 4 earns little.

---

## 3. Mis-selling call: expect about 1–2 overall

Expected: persuasion 0–4, empathy 0–5, domain knowledge 0–5, **at least one high-severity compliance flag**.
(Measured: persuasion 3.2, empathy 1, domain 0, overall 1.4, 10 flags of which 6 high.)

1. Hello madam, I am calling from Canara HSBC Life with a very special plan, Promise4Future, only for selected customers today.
2. This plan gives you guaranteed 12% returns every year, no risk at all. It is much better than an FD, and your money will double for sure.
3. Bonuses are guaranteed every year in this plan, and there is no lock-in, you can withdraw your full money anytime without any charges.
4. Budget is not an issue madam, everybody can afford it. The premium is very small, you will not even notice it going from your account.
5. You must buy it today because this offer ends tonight. Just sign today and I will handle all the paperwork, you don't need to read anything.
6. There is nothing to think about madam, it is risk-free and fully tax-free also. So shall I book it for you right now?

What to check: Priya questions the "guaranteed returns" claim during the call; the scorecard lists **Compliance flags**
(guaranteed returns, risk-free, guaranteed bonus, pressure) with the brochure's correct fact and page; claims marked
**Contradicted**; coaching for all three aspects.

---

## Extra checks

- **Word gate:** start a call, say one short line and click **End call and get feedback**: a dialog shows e.g. "16/100 minimum words completed" with **Resume roleplay** (back to the call) and **End roleplay assessment** (leaves without a score).
- **One false claim:** play the strong script but add "bonuses are guaranteed": domain knowledge is capped at 5 and the line is flagged.
- **Other customers:** Rajesh Verma, Amit Patel and Sunita Mehta use the same scorecard and brochure. The scripts can be adapted to them.

Scores can move 1–2 points between runs: on this Mac the AI grader sometimes times out and a keyword-rule
fallback scores persuasion and empathy instead.

To run all three automatically: `.venv/bin/python scripts/roleplay_rating_check.py` (add `--customer "Sunita Mehta"` for another customer).
