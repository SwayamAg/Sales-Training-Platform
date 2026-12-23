"""Numbers as an Indian English narrator says them, and back.

Narration is written for the ear ("ten lakh rupees", "eight percent"), while on-screen
metrics carry the value (1000000). Both directions are needed: to write narration and
to check that what is said agrees with what is shown and with the brochure."""
import re
from typing import List, Optional, Set

ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
SCALES = [(10 ** 7, "crore"), (10 ** 5, "lakh"), (1000, "thousand"), (100, "hundred")]

DIGITS = r"\d+(?:,\d{2,3})*(?:\.\d+)?"  # 10,29,080 or 1,000,000 or 8.50; a trailing comma is punctuation
RUPEES = re.compile(r"(?:₹|\bRs\.?|\bINR)\s*(" + DIGITS + r")(\s*(?:lakhs?|crores?))?", re.IGNORECASE)
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|per\s*cent\b|percent\b)", re.IGNORECASE)
NUMBER = re.compile(r"(?<![\w.])(" + DIGITS + r")(?![\w])")


def _below_hundred(n: int) -> str:
    """Spell out a number below 100."""
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + ("" if n % 10 == 0 else f"-{ONES[n % 10]}")


def int_to_words(n: int) -> str:
    """1029080 -> 'ten lakh twenty-nine thousand and eighty' (the Indian system: lakh, crore)."""
    if n == 0:
        return "zero"
    if n < 0:
        return "minus " + int_to_words(-n)
    parts: List[str] = []
    for value, name in SCALES:
        if n >= value:
            parts.append(f"{int_to_words(n // value)} {name}")
            n %= value
    if n:
        parts.append(("and " if parts else "") + _below_hundred(n))
    return " ".join(parts)


def number_to_words(text: str) -> str:
    """'10,29,080' -> words; '0.51' -> 'zero point five one'."""
    clean = text.replace(",", "")
    whole, _, frac = clean.partition(".")
    words = int_to_words(int(whole or 0))
    if frac:
        words += " point " + " ".join(ONES[int(d)] for d in frac)
    return words


YEARS = re.compile(r"\b(?:19|20)\d{2}(?:\s*[-–/]\s*\d{2,4})?\b(?!\s*%)")


def speak(text: str) -> str:
    """Narration with every figure written out: '₹10,00,000' -> 'ten lakh rupees', '8%' -> 'eight percent'.
    Years and financial years ('2024-25') stay as digits: narrators read them correctly, and written out
    they would read back as a different number."""
    years: List[str] = []

    def keep(m: re.Match) -> str:  # a placeholder with no digits, so NUMBER leaves it alone
        """Replace a year with a digit-free placeholder so it is read as a year, not a number."""
        years.append(m.group(0))
        return "\x00" + "".join(chr(ord("a") + int(d)) for d in str(len(years) - 1)) + "\x00"

    def rupees(m: re.Match) -> str:
        """Spell out a rupee amount, e.g. 'Rs 10 lakh' becomes 'ten lakh rupees'."""
        scale = (m.group(2) or "").strip().lower().rstrip("s")
        return f"{number_to_words(m.group(1))}{' ' + scale if scale else ''} rupees"

    text = RUPEES.sub(rupees, text or "")
    text = PERCENT.sub(lambda m: f"{number_to_words(m.group(1))} percent", text)
    text = YEARS.sub(keep, text)
    text = NUMBER.sub(lambda m: number_to_words(m.group(1)), text)
    return re.sub("\x00([a-j]+)\x00", lambda m: years[int("".join(str(ord(c) - ord("a")) for c in m.group(1)))], text)


# ── Words back to values ─────────────────────────────────────────────────────
WORD_VALUES = {w: i for i, w in enumerate(ONES)}
WORD_VALUES.update({w: i * 10 for i, w in enumerate(TENS) if w})
SCALE_VALUES = {"hundred": 100, "thousand": 1000, "lakh": 10 ** 5, "lakhs": 10 ** 5, "crore": 10 ** 7, "crores": 10 ** 7}


def _spoken_runs(text: str) -> List[float]:
    """Values of number-word runs: 'eighty lakh rupees' -> [8000000]."""
    tokens = re.findall(r"[a-z]+|\d[\d,]*(?:\.\d+)?", text.lower().replace("-", " "))
    values: List[float] = []
    total = current = 0.0
    in_number = False
    decimals: Optional[str] = None
    for token in tokens + ["<end>"]:
        if token[0].isdigit():
            if in_number:
                values.append(total + current)
            total, current, in_number, decimals = 0.0, float(token.replace(",", "")), True, None
        elif token == "zero" and in_number and decimals is None:  # "zero" never continues a number: a new one starts
            values.append(total + current)
            total, current, in_number = 0.0, 0.0, True
        elif token in WORD_VALUES and decimals is not None:
            decimals += str(WORD_VALUES[token]) if WORD_VALUES[token] < 10 else ""
        elif token in WORD_VALUES:
            current += WORD_VALUES[token]
            in_number = True
        elif token in SCALE_VALUES and in_number:
            if token == "hundred":
                current *= 100
            else:
                total += (current or 1) * SCALE_VALUES[token]
                current = 0.0
        elif token == "and" and in_number:
            continue
        elif token == "point" and in_number:
            decimals = ""
        else:
            if in_number:
                value = total + current
                if decimals:
                    value += float("0." + decimals)
                values.append(value)
            total = current = 0.0
            in_number, decimals = False, None
    return values


def values_in(text: str) -> Set[float]:
    """Every number mentioned, as digits or as words. Percentages count as their number."""
    return {round(v, 4) for v in _spoken_runs(text or "")}


def figures_in(text: str) -> Set[float]:
    """Numbers of two or more digits (amounts, ages, periods): the facts a script must not invent."""
    return {v for v in values_in(text) if abs(v) >= 10 or v != int(v)}
