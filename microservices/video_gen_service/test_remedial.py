import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from microservices.video_gen_service.main import _audio_stub  # noqa: E402
from microservices.video_gen_service.remedial import video_spec_for, write_lesson  # noqa: E402
from microservices.video_gen_service.validator import validate  # noqa: E402

SENTENCE = "The minimum loan amount that can be availed is Rs. 20,000 and the maximum is 80% of prevailing Surrender Value."
BRIEF = {"attempt_id": 7, "learner_name": "Aarav Sharma", "assessment_title": "Test 1", "mistakes": [
    {"index": 1, "type": "MCQ", "format": "TrueFalse", "topic": "Policy Loan", "prompt": "True or False: minimum loan is Rs. 40,000",
     "selected_answer": "True", "correct_answer": "False", "marks": 1, "earned_marks": 0, "figure": "",
     "explanation": f'False: the brochure states Rs. 20,000, not Rs. 40,000. Brochure, page 5: "{SENTENCE}"',
     "brochure_sentence": SENTENCE, "page_number": 5},
    {"index": 2, "type": "Scenario", "topic": "Grace Period", "prompt": "Mr. Iyer's premium is late. What do you tell him?",
     "selected_answer": "15 days", "correct_answer": "Reassure him...", "marks": 2, "earned_marks": 0.8, "figure": "15 days",
     "grading_note": "figure correct (15 days); explanation: no explanation, only the figure",
     "brochure_sentence": "A grace period of 15 days for monthly mode is allowed.", "page_number": 4}]}


def test_lesson_teaches_each_mistake_from_the_brochure():
    lesson, scenes, used = asyncio.run(write_lesson(BRIEF, "template"))
    assert used == "template" and lesson["learner"] == "Aarav"
    topics = {t["topic"]: t for t in lesson["topics"]}
    assert set(topics) == {"Policy Loan", "Grace Period"}
    assert "Rs. 40,000" in topics["Policy Loan"]["what_went_wrong"][0]["said"]
    assert topics["Policy Loan"]["figure"] == "Rs. 20,000"
    assert "did not explain" in topics["Grace Period"]["what_went_wrong"][0]["said"]
    assert all(SENTENCE in t["plain_words"] or t["topic"] != "Policy Loan" for t in lesson["topics"])
    spec, _ = video_spec_for(lesson, scenes)
    assert not [i for i in validate(spec, _audio_stub(spec)) if i["severity"] == "blocker"]


def test_nothing_to_revise_is_an_error():
    try:
        asyncio.run(write_lesson({"mistakes": []}, "template"))
    except ValueError:
        return
    raise AssertionError("expected ValueError")
