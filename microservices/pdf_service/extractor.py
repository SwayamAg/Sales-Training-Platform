"""Text extraction for uploaded documents: PDF text (with OCR for scanned pages),
outlines, tables and images, plus DOCX and TXT files.
"""
import logging
import re
import shutil
from pathlib import Path
from typing import Tuple, List, Dict, Any, Optional
from pypdf import PdfReader

log = logging.getLogger(__name__)


def check_ocr_dependencies() -> Tuple[bool, bool]:
    """Check if poppler (pdftoppm) and tesseract are available on system PATH."""
    poppler_ok = shutil.which("pdftoppm") is not None
    tesseract_ok = shutil.which("tesseract") is not None
    return poppler_ok, tesseract_ok

# Some brochure fonts map the ti/tt/ft ligatures to U+FFFD ("op�on", "a�er").
# "ti" is by far the most common; these word stems are the known exceptions.
_FFFD_STEMS = {
    "a�er": "after", "therea�er": "thereafter", "be�er": "better",
    "le�er": "letter", "wri�en": "written", "h�ps": "https",
    "a�ain": "attain", "a�end": "attend", "pa�ern": "pattern",
    "se�le": "settle", "ma�er": "matter",
}
# Private-use-area code points: icon fonts' bullets, ticks and arrows, which render as boxes
_PRIVATE_USE = re.compile("[-]")
# Glyph names some fonts leak instead of characters: "bene/f_its", "/one.numeratorBonus" (a footnote mark)
_LIGATURE_NAME = re.compile(r"/f_([a-z])(?:_([a-z]))?")
_FOOTNOTE_NAME = re.compile(r"/(?:zero|one|two|three|four|five|six|seven|eight|nine)\.(?:numerator|superior|sups)")


def repair_replacement_chars(text: str) -> str:
    """Repair U+FFFD left by broken font encodings so quoted text stays readable."""
    if "�" not in text:
        return text
    for stem, fixed in _FFFD_STEMS.items():
        text = re.sub(stem, fixed, text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=[A-Za-z])�(?=s\b)", "'", text)          # company�s -> company's
    text = re.sub(r"(?<=[a-z])�|�(?=[a-z])", "ti", text)    # op�on -> option
    text = re.sub(r"^[ \t]*�[ \t]*", "• ", text, flags=re.MULTILINE)  # bullet glyphs
    return text.replace("�", "-")


def clean_extracted_text(text: str) -> str:
    """Normalize whitespace and fix standard PDF ligatures and broken encoding."""
    replacements = {
        "ﬁ": "fi", "ﬀ": "ff", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
        "beneﬁt": "benefit", "op�ion": "option", "par�icipa�ng": "participating",
        "\r\n": "\n", "\r": "\n"
    }
    for src, target in replacements.items():
        text = text.replace(src, target)
    text = repair_replacement_chars(text)
    text = _LIGATURE_NAME.sub(lambda m: "f" + m.group(1) + (m.group(2) or ""), text)
    text = _FOOTNOTE_NAME.sub("", text)
    text = re.sub(r"^[ \t]*" + _PRIVATE_USE.pattern + r"[ \t]*", "• ", text, flags=re.MULTILINE)
    text = _PRIVATE_USE.sub(" ", text)
    # Remove excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Collapse irregular horizontal spaces
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()

def extract_docx_text(file_path: Path) -> str:
    """Paragraph text of a .docx (a zip holding word/document.xml); no python-docx needed."""
    import zipfile
    from html import unescape
    with zipfile.ZipFile(file_path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.DOTALL)
    lines = ["".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)) for p in paragraphs]
    return unescape("\n".join(line for line in lines if line.strip()))


def _ocr_page(file_path: Path, page_number: int) -> str:
    """Text of one page rendered by Poppler and read by Tesseract.

    FUTURE: Tesseract reads scanned tables and small print poorly. A document-AI API (Azure Document
    Intelligence, Google Document AI, AWS Textract) returns tables and layout as well as text."""
    from pdf2image import convert_from_path
    import pytesseract
    images = convert_from_path(str(file_path), first_page=page_number, last_page=page_number)
    return pytesseract.image_to_string(images[0]) if images else ""


def extract_pdf_by_pages(file_path: Path, max_pages: int = 300, ocr_min_chars: int = 40) -> List[Dict[str, Any]]:
    """
    Extract text on a per-page basis using pypdf.
    Returns list of dicts: [{"page_number": int, "text": str, "ocr": bool}]
    Any page whose text layer is (nearly) empty is OCR'd when Poppler and Tesseract are installed.
    TXT and DOCX files have no fixed pages, so their text comes back as page 1.
    """
    suffix = file_path.suffix.lower()
    if suffix in (".txt", ".docx"):
        raw = (file_path.read_text(encoding="utf-8", errors="replace") if suffix == ".txt"
               else extract_docx_text(file_path))
        return [{"page_number": 1, "text": clean_extracted_text(raw), "ocr": False}]
    reader = PdfReader(str(file_path))
    pages_data = [{"page_number": i + 1, "text": clean_extracted_text(page.extract_text() or ""), "ocr": False}
                  for i, page in enumerate(reader.pages[:max_pages])]

    # Scanned pages have no text layer; OCR each one, wherever it is in the document
    scanned = [p for p in pages_data if len(p["text"]) < ocr_min_chars]
    if scanned and all(check_ocr_dependencies()):
        for page in scanned:
            try:
                text = clean_extracted_text(_ocr_page(file_path, page["page_number"]))
            except Exception as exc:  # keep whatever pypdf found
                log.warning("OCR failed on page %s of %s: %s", page["page_number"], file_path.name, exc)
                continue
            if len(text) > len(page["text"]):
                page.update(text=text, ocr=True)
    return pages_data


def extract_outline(file_path: Path) -> List[Dict[str, Any]]:
    """The PDF's own bookmarks, flattened in reading order: [{"title", "level", "page_number"}]."""
    if file_path.suffix.lower() != ".pdf":
        return []
    reader = PdfReader(str(file_path))
    out: List[Dict[str, Any]] = []

    def walk(items, level: int) -> None:
        """Walk the PDF's bookmark tree, recording each title with its level and page."""
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            title = clean_extracted_text(str(getattr(item, "title", "") or ""))
            if not title:
                continue
            try:
                page = reader.get_destination_page_number(item) + 1
            except Exception:
                page = None
            out.append({"title": title, "level": level, "page_number": page})

    try:
        walk(reader.outline, 1)
    except Exception as exc:  # a malformed outline is not worth failing the upload over
        log.warning("Could not read the outline of %s: %s", file_path.name, exc)
        return []
    return out


def _cell(value: Any) -> str:
    """Clean a table cell's text onto one line."""
    return re.sub(r"\s+", " ", clean_extracted_text(str(value or ""))).strip()


def table_markdown(rows: List[List[str]]) -> str:
    """Turn table rows into a Markdown table (the first row is the header)."""
    def line(cells):
        """One Markdown table row."""
        return "| " + " | ".join(c.replace("|", "/") for c in cells) + " |"
    return "\n".join([line(rows[0]), line(["---"] * len(rows[0]))] + [line(r) for r in rows[1:]])


def extract_tables(file_path: Path, max_pages: int = 300) -> List[Dict[str, Any]]:
    """Tables as rows of cleaned cells, with a Markdown copy: [{"page_number", "rows", "markdown"}].

    Fragments pdfplumber reports for boxed layouts (one column, or a single row) are dropped:
    their text is still in the page text."""
    if file_path.suffix.lower() != ".pdf":
        return []
    import pdfplumber

    tables: List[Dict[str, Any]] = []
    try:
        with pdfplumber.open(str(file_path)) as pdf:
            for number, page in enumerate(pdf.pages[:max_pages], start=1):
                for raw in page.extract_tables():
                    rows = [[_cell(c) for c in row] for row in raw]
                    rows = [r for r in rows if any(r)]
                    if not rows:
                        continue
                    width = max(len(r) for r in rows)
                    rows = [r + [""] * (width - len(r)) for r in rows]
                    keep = [i for i in range(width) if any(r[i] for r in rows)]
                    rows = [[r[i] for i in keep] for r in rows]
                    if len(rows) >= 2 and len(keep) >= 2:
                        tables.append({"page_number": number, "rows": rows, "markdown": table_markdown(rows)})
    except Exception as exc:
        log.warning("Table extraction failed for %s: %s", file_path.name, exc)
    return tables


IMAGE_NAME = re.compile(r"^p\d+-\d+\.(png|jpg)$")


def extract_images(file_path: Path, out_dir: Path, min_px: int = 200, limit: int = 60) -> List[Dict[str, Any]]:
    """Save the PDF's embedded pictures (not logos or icons) as PNG/JPEG: [{"name", "page_number", "width", "height"}]."""
    if file_path.suffix.lower() != ".pdf":
        return []
    shutil.rmtree(out_dir, ignore_errors=True)
    saved: List[Dict[str, Any]] = []
    try:
        reader = PdfReader(str(file_path))
        for number, page in enumerate(reader.pages, start=1):
            for index, image in enumerate(page.images, start=1):
                if len(saved) >= limit:
                    return saved
                try:
                    picture = image.image
                    width, height = picture.size
                    if min(width, height) < min_px:
                        continue
                    out_dir.mkdir(parents=True, exist_ok=True)
                    if Path(image.name).suffix.lower() in (".jpg", ".jpeg"):
                        name = f"p{number}-{index}.jpg"
                        (out_dir / name).write_bytes(image.data)
                    else:
                        name = f"p{number}-{index}.png"
                        picture.convert("RGBA" if picture.mode in ("RGBA", "LA", "P") else "RGB").save(out_dir / name)
                    saved.append({"name": name, "page_number": number, "width": width, "height": height})
                except Exception as exc:  # one undecodable image must not lose the rest
                    log.debug("Skipped image %s on page %s: %s", image.name, number, exc)
    except Exception as exc:
        log.warning("Image extraction failed for %s: %s", file_path.name, exc)
    return saved


def pdf_info_title(file_path: Path) -> Optional[str]:
    """Return the title stored in a PDF's metadata, if it looks like a real title."""
    if file_path.suffix.lower() != ".pdf":
        return None
    try:
        title = (PdfReader(str(file_path)).metadata or {}).get("/Title")
    except Exception:
        return None
    title = re.sub(r"[_\s]+", " ", str(title or "")).strip()
    return title or None


# "Canara HSBC Life Insurance Promise4Future is ..." -> the product name after the insurer's
PRODUCT_NAME = re.compile(r"\bCanara HSBC Life(?:[ \t]+Insurance)?[ \t]+(?!Insurance\b|Limited\b|Company\b)"
                          r"([A-Za-z]*[A-Z0-9][A-Za-z0-9&+-]*)\b(?=[ \t]+(?:is|plan|offers|provides)\b|[ \t]*[,.(])")


def document_title(filename: str, pages_data: List[Dict[str, Any]], custom_name: str = "",
                   info_title: Optional[str] = None) -> str:
    """The admin's name for it, else the product named in the first pages, else the PDF's title, else the file name."""
    if custom_name.strip():
        return custom_name.strip()
    opening = "\n".join(p["text"] for p in pages_data[:3])
    match = PRODUCT_NAME.search(opening)
    if match:
        return f"Canara HSBC Life Insurance {match.group(1)}"
    if info_title:
        return info_title
    return re.sub(r"[-_]+", " ", Path(filename).stem).strip().title()


DEFINING = re.compile(r"\b(?:is|are) (?:a|an|the|designed|built)\b")


def first_paragraph(pages_data: List[Dict[str, Any]]) -> Optional[str]:
    """The document's own description of itself: the first sentence that says what it 'is', and the next one.

    Cover pages carry headings and footnote disclaimers, so headings (ALL CAPS) and short
    lines are set aside and the prose is read as sentences."""
    sentences: List[str] = []
    for page in pages_data[:3]:
        prose = " ".join(l.strip() for l in page["text"].split("\n")
                         if len(l.strip()) >= 25 and not l.strip().isupper())
        sentences += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", prose) if len(s.split()) >= 6]
    for i, sentence in enumerate(sentences):
        if DEFINING.search(sentence):
            return " ".join(sentences[i:i + 2])[:600]
    return sentences[0][:600] if sentences else None


def extract_structured_metadata(filename: str, pages_data: List[Dict[str, Any]], custom_name: str = "",
                                info_title: Optional[str] = None, sections: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Title, summary and sections taken from the document itself. Nothing is made up:
    fields the document does not supply stay empty (target customer and suitability
    rules are for the planner agent or an admin to write).
    """
    return {
        "title": document_title(filename, pages_data, custom_name, info_title),
        "summary": first_paragraph(pages_data),
        "target_customer": None,
        "suitability_rules": [],
        "sections": sections or [],
    }
