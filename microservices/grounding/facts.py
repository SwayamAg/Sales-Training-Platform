"""Deterministic extraction of quantitative policy facts from document chunks.

Feeds the offline template generator: every fact is a real sentence from the
brochure with one number in it (days, years, %, Rs., times), plus the page and
chunk it came from, so the questions built on it carry a citation."""
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# (keyword, topic) - checked in order, so more specific phrases come first
CONCEPTS = [
    ("free look", "Free-look Period"), ("free-look", "Free-look Period"),
    ("grace period", "Grace Period"),
    ("suicide", "Suicide Exclusion"),
    ("revival", "Policy Revival"),
    ("loan", "Policy Loan"),
    ("surrender", "Surrender Value"),
    ("loyalty addition", "Guaranteed Loyalty Addition"),
    ("survival benefit", "Survival Benefit"),
    ("guaranteed income", "Guaranteed Income"),
    ("sum assured on death", "Death Benefit"), ("death", "Death Benefit"),
    ("maturity", "Maturity Benefit"),
    ("entry age", "Eligibility"), ("maximum age", "Eligibility"), ("minimum age", "Eligibility"),
    ("premium payment term", "Premium Payment Term"),
    ("policy term", "Policy Term"),
    ("bonus", "Bonuses"),
    ("rider", "Riders"),
    ("exclusion", "Exclusions"),
    ("tax", "Tax Benefits"),
    ("grievance", "Grievance Redressal"), ("complaint", "Grievance Redressal"), ("ombudsman", "Grievance Redressal"),
    ("rebate", "Regulatory Compliance"), ("penalty", "Regulatory Compliance"),
    ("premium", "Premiums"),
]
CONCEPT_RANK = {topic: i for i, (_, topic) in enumerate(CONCEPTS)}

QUANTITY = re.compile(
    r"(?:Rs\.?\s?|₹\s?|INR\s?)\d[\d,]*(?:\.\d+)?"
    r"|\b\d+(?:\.\d+)?\s?%"
    # durations, but not names like "10 Year G-Sec"
    r"|\b\d+(?:\.\d+)?\s(?:days?|months?|years?|times)\b(?!\s+(?-i:[A-Z]))",
    re.IGNORECASE,
)


@dataclass
class Fact:
    """A sentence from a document that states a quantity (an amount, %, or period), with where it came from."""
    sentence: str
    value: str          # the exact text of the quantity, e.g. "30 days"
    unit: str           # rs | % | days | months | years | times
    number: float
    topic: str
    page_number: int
    chunk_id: str
    section: str
    distractors: List[str] = field(default_factory=list)

    @property
    def cloze(self) -> str:
        """The sentence with its quantity blanked out."""
        return self.sentence.replace(self.value, "_____", 1)


def unit_of(value: str) -> str:
    """The unit of a quantity: 'rs', '%', or a plural word such as 'days'."""
    v = value.lower()
    if v.startswith(("rs", "₹", "inr")):
        return "rs"
    if v.endswith("%"):
        return "%"
    word = v.split()[-1]
    return word if word.endswith("s") else word + "s"


def number_of(value: str) -> float:
    """The number in a quantity, without commas."""
    return float(re.search(r"\d[\d,]*(?:\.\d+)?", value).group().replace(",", ""))


def _indian_grouping(n: int) -> str:
    """Format a whole number with Indian digit grouping (12,34,567)."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head] + groups + [tail]) if head else ",".join(groups + [tail])


def format_like(template: str, number: float) -> str:
    """Write a number in the same style as an existing value ("Rs. 20,000", "30 days", "8.50%")."""
    match = re.search(r"\d[\d,]*(?:\.\d+)?", template)
    old = match.group()
    if "." in old:
        text = f"{number:.{len(old.split('.')[1])}f}"
    else:
        text = str(int(round(number)))
        if "," in old:
            text = _indian_grouping(int(round(number)))
    out = template[:match.start()] + text + template[match.end():]
    unit_word = re.search(r"\b(day|month|year)s?\b", out)
    if unit_word:  # "1 year" but "2 years"
        word = unit_word.group(1) + ("" if text == "1" else "s")
        out = out[:unit_word.start()] + word + out[unit_word.end():]
    return out


def split_sentences(text: str) -> List[str]:
    """Split document text into sentences, treating bullets and numbered items as breaks.

    'Rs.' and 'No.' do not end a sentence.
    """
    sentences = []
    for unit in re.split(r"[•◦▪]|\n(?=\d{1,2}\.\s)", text):
        joined = " ".join(unit.split())
        # sentence ends before a capital, digit, "*" or quote - but "Rs. 20,000" / "No. 5" are not ends
        for s in re.split(r"(?<![Rr]s\.)(?<!No\.)(?<=[.!?])\s+(?=[A-Z0-9*\"(])", joined):
            s = re.sub(r"^\d{1,2}\.\s*", "", s).strip(" :;")
            if s:
                sentences.append(s)
    return sentences


VERB = re.compile(r"\b(is|are|was|will|shall|can|may|must|be|has|have|get|gets|allowed|payable|available)\b", re.I)
MAX_SENTENCE = 260


def _shorten(sentence: str) -> str:
    """Cut an over-long sentence down to the clauses around its first quantity."""
    if len(sentence) <= MAX_SENTENCE:
        return sentence
    match = QUANTITY.search(sentence)
    if not match:
        return sentence
    clauses = re.split(r"(?<=[,;])\s+", sentence)
    pos, idx = 0, 0
    for idx, clause in enumerate(clauses):
        if pos + len(clause) >= match.start():
            break
        pos += len(clause) + 1
    start, end = idx, idx + 1
    while start > 0 and len(" ".join(clauses[start - 1:end])) <= MAX_SENTENCE:
        start -= 1
    while end < len(clauses) and len(" ".join(clauses[start:end + 1])) <= MAX_SENTENCE:
        end += 1
    text = " ".join(clauses[start:end]).rstrip(",;")
    if len(text) <= MAX_SENTENCE:
        return text
    # A single clause is too long: keep a word window around the quantity
    words_before = text[:text.find(match.group())].split()
    words_after = text[text.find(match.group()):].split()
    before, after = words_before[-20:], words_after[:14]
    return ("… " if len(before) < len(words_before) else "") + " ".join(before + after) + \
        (" …" if len(after) < len(words_after) else "")


def is_prose(sentence: str, require_verb: bool = True) -> bool:
    """Reject table rows, list fragments and number soup: mostly words, a verb, few numbers.

    A window cut from a long sentence (see _shorten) may lack the verb but is not a fragment."""
    if not 40 <= len(sentence) <= MAX_SENTENCE:
        return False
    tokens = sentence.split()
    words = [t for t in tokens if re.fullmatch(r"[A-Za-z][A-Za-z'’\-/]*[,.;:)]?", t)]
    numeric_tokens = [t for t in tokens if re.search(r"\d", t)]
    return (len(words) >= 6 and len(words) / len(tokens) >= 0.6
            and len(QUANTITY.findall(sentence)) <= 2 and len(numeric_tokens) <= 4 and "@" not in sentence
            and (not require_verb or bool(VERB.search(sentence))))


def topic_of(sentence: str) -> Optional[str]:
    """The policy topic a sentence is about, from its keywords, or None."""
    lower = sentence.lower()
    return next((topic for keyword, topic in CONCEPTS if keyword in lower), None)


def _numeric_variants(number: float, unit: str) -> List[float]:
    """Plausible wrong numbers near the right one, for MCQ distractors."""
    if unit == "%":
        steps = [number - 10, number + 10, number / 2, number + 20, number - 20, number * 1.5]
        upper = 100 if number <= 100 else number * 2
        return [v for v in steps if 0 < v <= upper]
    if unit in ("days", "months", "years", "times"):
        return [v for v in (number * 2, number / 2, number + 5, number + 10, number - 5, number * 3) if v >= 1]
    return [v for v in (number * 2, number / 2, number * 5, number * 1.5, number / 4) if v > 0]


def _distractors(fact: Fact, same_unit_values: List[str], needed: int = 3) -> List[str]:
    """Wrong options: other values of the same kind from the document first, then nearby numbers."""
    picked: List[str] = []
    # Values already printed in the sentence would make the cloze ambiguous
    taken = {fact.number} | {number_of(m.group()) for m in QUANTITY.finditer(fact.sentence)}

    def add(n: float) -> None:
        """Add a distractor if, once formatted like the answer, it is a new positive number."""
        text = format_like(fact.value, n)  # compare after formatting: 8.5 written like "4%" is "8%"
        if number_of(text) > 0 and number_of(text) not in taken:
            picked.append(text)
            taken.add(number_of(text))

    for value in same_unit_values:
        n = number_of(value)
        # only plausible look-alikes: within 3x of the real value
        if min(n, fact.number) > 0 and max(n, fact.number) / min(n, fact.number) <= 3:
            add(n)
        if len(picked) == needed:
            return picked
    for n in _numeric_variants(fact.number, fact.unit):
        add(n)
        if len(picked) == needed:
            break
    return picked


def extract_facts(chunks: List[Dict[str, Any]]) -> List[Fact]:
    """All quantitative facts in the document, most important topics first."""
    facts: List[Fact] = []
    seen = set()
    for chunk in chunks:
        if chunk.get("kind") == "table":  # Markdown rows are not sentences; the page text has the same figures
            continue
        for full_sentence in split_sentences(chunk["content"]):
            sentence = _shorten(full_sentence)
            if not is_prose(sentence, require_verb=sentence == full_sentence):
                continue
            # judge the topic on the whole sentence: the kept window may have lost the
            # keyword ("Free look period: ... 30 days")
            topic = topic_of(full_sentence)
            match = QUANTITY.search(sentence)
            if not (topic and match):
                continue
            value = match.group().strip()
            # one fact per topic and value, however many pages repeat it
            key = (topic, unit_of(value), number_of(value))
            if key in seen:
                continue
            seen.add(key)
            facts.append(Fact(sentence=sentence, value=value, unit=unit_of(value), number=number_of(value),
                              topic=topic, page_number=chunk["page_number"], chunk_id=chunk["chunk_id"],
                              section=chunk.get("section_heading") or "General"))

    values_by_unit: Dict[str, List[str]] = {}
    for f in facts:
        for m in QUANTITY.finditer(f.sentence):
            values_by_unit.setdefault(unit_of(m.group()), []).append(m.group().strip())
    for f in facts:
        f.distractors = _distractors(f, values_by_unit.get(f.unit, []))
    facts = [f for f in facts if len(f.distractors) == 3]
    facts.sort(key=lambda f: (CONCEPT_RANK[f.topic], f.page_number))
    return facts


def chunks_by_fact_density(chunks: List[Dict[str, Any]], facts: List[Fact]) -> List[Dict[str, Any]]:
    """Chunks ordered by how many policy facts they hold; the default context when no topic is given."""
    counts: Dict[str, int] = {}
    for f in facts:
        counts[f.chunk_id] = counts.get(f.chunk_id, 0) + 1
    return sorted(chunks, key=lambda c: counts.get(c["chunk_id"], 0), reverse=True)
