import re
import hashlib
from typing import List, Dict, Any

def approximate_token_count(text: str) -> int:
    """Approximate tokens based on whitespace split and punctuation."""
    return max(1, len(re.findall(r"\w+|[^\w\s]", text)))

def create_document_chunks(
    document_id: str,
    pages_data: List[Dict[str, Any]],
    target_tokens: int = 500,
    overlap_tokens: int = 50
) -> List[Dict[str, Any]]:
    """
    Split document pages into clean, overlapping semantic chunks while
    preserving exact page numbers and nearby section headers.
    """
    chunks = []
    chunk_index = 0
    current_section = "Product Overview"

    heading_pattern = re.compile(
        r"^(SECTION|\d+\.|\b[A-Z\s]{4,30}\b|ELIGIBILITY|PLAN OPTIONS|BENEFITS|EXCLUSIONS)",
        re.MULTILINE
    )

    for page_entry in pages_data:
        page_num = page_entry["page_number"]
        page_text = page_entry["text"]
        if not page_text:
            continue

        # Check for headers on this page
        headers_found = heading_pattern.findall(page_text)
        if headers_found:
            first_header = headers_found[0].strip().title()
            if len(first_header) > 3:
                current_section = first_header

        # Split page into logical paragraphs
        paragraphs = [p.strip() for p in page_text.split("\n\n") if p.strip()]
        if not paragraphs:
            paragraphs = [page_text]

        buffer = []
        buffer_tokens = 0

        for para in paragraphs:
            para_tokens = approximate_token_count(para)
            if buffer_tokens + para_tokens > target_tokens and buffer:
                # Flush chunk
                chunk_text = "\n\n".join(buffer)
                cid = f"doc_{document_id}_p{page_num}_c{chunk_index}"
                chunks.append({
                    "chunk_id": cid,
                    "document_id": document_id,
                    "chunk_index": chunk_index,
                    "page_number": page_num,
                    "section_heading": current_section,
                    "content": chunk_text,
                    "token_count": buffer_tokens
                })
                chunk_index += 1
                
                # Keep overlap paragraphs
                buffer = [buffer[-1], para] if len(buffer) > 1 else [para]
                buffer_tokens = approximate_token_count("\n\n".join(buffer))
            else:
                buffer.append(para)
                buffer_tokens += para_tokens

        # Flush any remaining text for the page
        if buffer:
            chunk_text = "\n\n".join(buffer)
            cid = f"doc_{document_id}_p{page_num}_c{chunk_index}"
            chunks.append({
                "chunk_id": cid,
                "document_id": document_id,
                "chunk_index": chunk_index,
                "page_number": page_num,
                "section_heading": current_section,
                "content": chunk_text,
                "token_count": buffer_tokens
            })
            chunk_index += 1

    return chunks
