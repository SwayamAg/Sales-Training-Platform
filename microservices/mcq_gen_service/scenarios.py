"""Customer situations for template-built Scenario questions.

A scenario puts the learner in front of a customer: who they are, what has happened and what
they are worried about. It never quotes the brochure sentence or leaves a blank in it (that is a
FillBlank question). The learner has to recognise which policy rule applies, give its figure and
handle the concern. The figure is still graded (it is the first rubric item), with a few words a
good explanation of that rule is bound to use."""
import hashlib
from typing import Dict, List, Optional, Tuple

from ..grounding.facts import Fact
from ..grounding.situations import CUSTOMERS, GENERIC, SITUATIONS


def _customer(fact: Fact) -> Tuple[str, str]:
    index = int(hashlib.sha1(f"{fact.topic}|{fact.sentence}".encode("utf-8")).hexdigest()[:8], 16)
    name = CUSTOMERS[index % len(CUSTOMERS)]
    honorific, *rest = name.split()
    return name, f"{honorific} {rest[-1]}"


def scenario_for(fact: Fact, title: str, topic_words: List[str]) -> Optional[Dict[str, object]]:
    """prompt, ideal_answer and rubric for a scenario built on this fact."""
    situation, words, advice = SITUATIONS.get(fact.topic, GENERIC)
    name, first = _customer(fact)
    fill = {"name": name, "first": first, "title": title, "topic_lower": fact.topic.lower()}
    rubric = [fact.value.lower()] + (words or topic_words[:2])
    return {
        "prompt": situation.format(**fill),
        "ideal_answer": f"{advice.format(**fill)} From the brochure: {fact.sentence}",
        "rubric": list(dict.fromkeys(rubric)),
    }
