"""Section-aware chunking.

Chunks follow the document's sections: a new heading always starts a new chunk, a
section longer than the target is split with a small overlap inside it, and a chunk
never spans two pages (so its page number is exact). Every chunk carries its
section path ("EPIC 2: Training Content > Key Features"). Tables become chunks of
their own, as Markdown, and are never split."""
import re
import hashlib
from collections import Counter
from typing import List, Dict, Any, Optional, Set

HEADING_LINE = re.compile(r"^[A-Z][A-Z0-9 &'’/:,()-]{3,60}$")
NUMBERED_HEADING = re.compile(r"^(EPIC|SECTION|PART|CHAPTER|MODULE)\s*\d+\s*[:.]", re.IGNORECASE)
CODE_TOKEN = re.compile(r"^(?=(?:\D*\d){3})(?=.*[A-Za-z])[A-Za-z0-9/-]{6,}$")  # UIN / form codes: 136N119V01


def approximate_token_count(text: str) -> int:
    """Approximate tokens based on whitespace split and punctuation."""
    return max(1, len(re.findall(r"\w+|[^\w\s]", text)))


def _norm(line: str) -> str:
    """Lower-case a line and keep only letters and digits, for comparing headings."""
    return re.sub(r"[^a-z0-9]+", " ", line.lower()).strip()


def _is_noise(heading: str) -> bool:
    """Headings that are really codes, fragments or decoration ('UIN: 136N119V01', 'Give Get')."""
    words = re.findall(r"[A-Za-z0-9]+", heading)
    if not words or re.search(r"\bUIN\b", heading, re.IGNORECASE):
        return True
    if any(CODE_TOKEN.match(w) for w in heading.replace(":", " ").split()):
        return True
    return all(len(w) <= 4 for w in words)  # only short words: a fragment of a graphic


def _heading(line: str) -> Optional[str]:
    """Return the line as a section heading if it looks like one (ALL CAPS or 'EPIC 2: ...')."""
    s = line.strip().rstrip(":")
    if len(s) > 80:
        return None
    if NUMBERED_HEADING.match(s):
        return s
    if HEADING_LINE.match(s) and sum(c.isalpha() for c in s) >= 4 and not _is_noise(s):
        return s.title()
    return None


def running_lines(pages_data: List[Dict[str, Any]]) -> Set[str]:
    """Short lines printed on most pages (running headers and footers), normalised."""
    pages = [p for p in pages_data if p.get("text")]
    if len(pages) < 4:
        return set()
    counts: Counter = Counter()
    for p in pages:
        counts.update({_norm(l) for l in p["text"].split("\n") if 0 < len(l.strip()) <= 80} - {""})
    return {line for line, n in counts.items() if n >= max(3, 0.6 * len(pages))}


def is_brand(heading: str, title: str) -> bool:
    """'CANARA HSBC LIFE INSURANCE' on a 'Canara HSBC Life Insurance Promise4Future' document: the brand, not a section."""
    norm = _norm(heading)
    return bool(title) and len(norm) >= 8 and title.startswith(norm) and norm != title


class SectionTracker:
    """The current section path, from the PDF's outline when it has one, else from heading lines."""

    def __init__(self, outline: Optional[List[Dict[str, Any]]] = None, title: str = ""):
        """Index the document's outline by title and by page, so lines can be matched to sections."""
        self.path: List[str] = []
        self.title = _norm(title)
        self.by_title: Dict[str, List[str]] = {}
        self.by_page: Dict[int, List[List[str]]] = {}
        stack: List[str] = []
        for entry in outline or []:
            level = max(1, int(entry.get("level") or 1))
            stack = stack[:level - 1] + [entry["title"]]
            path = list(stack)
            self.by_title.setdefault(_norm(entry["title"]), path)
            if entry.get("page_number"):
                self.by_page.setdefault(entry["page_number"], []).append(path)
        self.has_outline = bool(self.by_title)

    def start_page(self, page_number: int, page_lines: Set[str]) -> None:
        """An outline entry for this page whose title is not printed on it still starts here."""
        for path in self.by_page.get(page_number, []):
            if _norm(path[-1]) not in page_lines:
                self.path = path
                return

    def heading(self, line: str) -> Optional[List[str]]:
        """The new path if the line starts a section, else None."""
        if self.has_outline:
            return self.by_title.get(_norm(line))
        heading = _heading(line)
        if not heading or is_brand(heading, self.title):
            return None
        if NUMBERED_HEADING.match(heading):
            return [heading]
        top = self.path[:1] if self.path and NUMBERED_HEADING.match(self.path[0]) else []
        return top + [heading]


def document_sections(pages_data: List[Dict[str, Any]], outline: Optional[List[Dict[str, Any]]] = None,
                      title: str = "") -> List[str]:
    """The document's top-level sections in reading order: outline titles, else cleaned heading lines."""
    if outline:
        return list(dict.fromkeys(e["title"] for e in outline if (e.get("level") or 1) == 1))
    running = running_lines(pages_data)
    found = []
    for page in pages_data:
        for line in page["text"].split("\n"):
            heading = _heading(line)
            if heading and _norm(line) not in running and not is_brand(heading, _norm(title)):
                found.append(heading)
    return list(dict.fromkeys(found))


def _tail(lines: List[str], overlap_tokens: int) -> List[str]:
    """Trailing lines of a flushed chunk, up to overlap_tokens, carried into the next chunk."""
    kept, total = [], 0
    for line in reversed(lines):
        tokens = approximate_token_count(line) if line else 0
        if total + tokens > overlap_tokens:
            break
        kept.insert(0, line)
        total += tokens
    while kept and not kept[0]:
        kept.pop(0)
    return kept


def create_document_chunks(
    document_id: str,
    pages_data: List[Dict[str, Any]],
    target_tokens: int = 500,
    overlap_tokens: int = 50,
    outline: Optional[List[Dict[str, Any]]] = None,
    tables: Optional[List[Dict[str, Any]]] = None,
    title: str = "",
) -> List[Dict[str, Any]]:
    """
    Split document pages into section-aware chunks with exact page numbers and section paths.
    Chunks whose text repeats an earlier chunk (duplicated PDF pages) are dropped.
    """
    chunks: List[Dict[str, Any]] = []
    seen_hashes = set()
    tracker = SectionTracker(outline, title)
    running = running_lines(pages_data)
    tables_by_page: Dict[int, List[Dict[str, Any]]] = {}
    for table in tables or []:
        tables_by_page.setdefault(table["page_number"], []).append(table)

    def emit(text: str, page_num: int, path: List[str], kind: str = "text") -> None:
        """Add a chunk for this text, skipping empty text and exact duplicates."""
        text = text.strip()
        if not text:
            return
        digest = hashlib.sha1(" ".join(text.split()).encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            return
        seen_hashes.add(digest)
        index = len(chunks)
        chunks.append({
            "chunk_id": f"doc_{document_id}_p{page_num}_c{index}",
            "document_id": document_id,
            "chunk_index": index,
            "page_number": page_num,
            "section_heading": path[-1] if path else "General",
            "section_path": list(path),
            "kind": kind,
            "content": text,
            "token_count": approximate_token_count(text),
        })

    for page_entry in pages_data:
        page_num = page_entry["page_number"]
        lines = page_entry.get("text", "").split("\n")
        tracker.start_page(page_num, {_norm(l) for l in lines})
        buffer: List[str] = []
        buffer_tokens = 0
        has_body = False

        for raw in lines:
            line = raw.strip()
            if not line:
                if buffer and buffer[-1]:
                    buffer.append("")  # paragraph break
                continue
            if _norm(line) in running:
                continue
            new_path = tracker.heading(line)
            if new_path is not None:
                if has_body:  # a new section always starts a new chunk
                    emit("\n".join(buffer), page_num, tracker.path)
                    buffer, buffer_tokens = [], 0
                tracker.path = new_path
                buffer.append(line)
                buffer_tokens += approximate_token_count(line)
                has_body = False
                continue
            tokens = approximate_token_count(line)
            if has_body and buffer_tokens + tokens > target_tokens:
                emit("\n".join(buffer), page_num, tracker.path)
                buffer = _tail(buffer, overlap_tokens)
                buffer_tokens = sum(approximate_token_count(l) for l in buffer if l)
            buffer.append(line)
            buffer_tokens += tokens
            has_body = True

        if has_body:
            emit("\n".join(buffer), page_num, tracker.path)
        for table in tables_by_page.get(page_num, []):
            where = " > ".join(tracker.path)
            emit(f"Table on page {page_num}" + (f" ({where})" if where else "") + f"\n{table['markdown']}",
                 page_num, tracker.path, kind="table")
            table["section_path"] = list(tracker.path)

    return chunks
