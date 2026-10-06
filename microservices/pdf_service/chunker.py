import re
import hashlib
from typing import List, Dict, Any, Optional

HEADING_LINE = re.compile(r"^[A-Z][A-Z0-9 &'’/:,()-]{3,60}$")
NUMBERED_HEADING = re.compile(r"^(EPIC|SECTION|PART|CHAPTER)\s*\d+\s*[:.]", re.IGNORECASE)


def approximate_token_count(text: str) -> int:
    """Approximate tokens based on whitespace split and punctuation."""
    return max(1, len(re.findall(r"\w+|[^\w\s]", text)))


def _heading(line: str) -> Optional[str]:
    """Return the line as a section heading if it looks like one (ALL CAPS or 'EPIC 2: ...')."""
    s = line.strip().rstrip(":")
    if len(s) > 80:
        return None
    if NUMBERED_HEADING.match(s):
        return s
    if HEADING_LINE.match(s) and sum(c.isalpha() for c in s) >= 4:
        return s.title()
    return None


def _split_oversized(para: str, target_tokens: int) -> List[str]:
    """Break a paragraph longer than the target into groups of lines.

    Brochure PDFs often have no blank lines at all, so a whole page arrives as
    one 'paragraph'; without this the 500-token target is never applied."""
    pieces, buf, buf_tokens = [], [], 0
    for line in (l for l in para.split("\n") if l.strip()):
        tokens = approximate_token_count(line)
        if buf and buf_tokens + tokens > target_tokens:
            pieces.append("\n".join(buf))
            buf, buf_tokens = [], 0
        buf.append(line)
        buf_tokens += tokens
    if buf:
        pieces.append("\n".join(buf))
    return pieces or [para]


def _tail(text: str, overlap_tokens: int) -> str:
    """Trailing lines of a flushed chunk, up to overlap_tokens, carried into the next chunk."""
    kept, total = [], 0
    for line in reversed(text.split("\n")):
        tokens = approximate_token_count(line)
        if total + tokens > overlap_tokens:
            break
        kept.insert(0, line)
        total += tokens
    return "\n".join(kept)


def create_document_chunks(
    document_id: str,
    pages_data: List[Dict[str, Any]],
    target_tokens: int = 500,
    overlap_tokens: int = 50
) -> List[Dict[str, Any]]:
    """
    Split document pages into clean, overlapping semantic chunks while
    preserving exact page numbers and nearby section headers.
    Chunks whose text repeats an earlier chunk (duplicated PDF pages) are dropped.
    """
    chunks = []
    seen_hashes = set()
    current_section = "Product Overview"

    def emit(text: str, page_num: int, tokens: int) -> None:
        nonlocal current_section
        headings = [h for h in (_heading(l) for l in text.split("\n")) if h]
        section = headings[0] if headings else current_section
        if headings:
            current_section = headings[-1]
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
            "section_heading": section,
            "content": text,
            "token_count": tokens
        })

    for page_entry in pages_data:
        page_num = page_entry["page_number"]
        page_text = page_entry["text"]
        if not page_text:
            continue

        # Split page into logical paragraphs, then cap each at the target size
        paragraphs = [p.strip() for p in page_text.split("\n\n") if p.strip()] or [page_text]
        pieces = []
        for para in paragraphs:
            if approximate_token_count(para) > target_tokens:
                pieces.extend(_split_oversized(para, target_tokens))
            else:
                pieces.append(para)

        buffer: List[str] = []
        buffer_tokens = 0
        for piece in pieces:
            piece_tokens = approximate_token_count(piece)
            if buffer and buffer_tokens + piece_tokens > target_tokens:
                chunk_text = "\n\n".join(buffer)
                emit(chunk_text, page_num, buffer_tokens)
                tail = _tail(chunk_text, overlap_tokens)
                buffer = [tail] if tail else []
                buffer_tokens = approximate_token_count(tail) if tail else 0
            buffer.append(piece)
            buffer_tokens += piece_tokens

        # Flush any remaining text for the page
        if buffer:
            emit("\n\n".join(buffer), page_num, buffer_tokens)

    return chunks
