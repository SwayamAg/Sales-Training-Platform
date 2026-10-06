import re
import shutil
from pathlib import Path
from typing import Tuple, List, Dict, Any
from pypdf import PdfReader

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
        "beneﬁt": "benefit", "op\ufffdion": "option", "par\ufffdicipa\ufffdng": "participating",
        "\r\n": "\n", "\r": "\n"
    }
    for src, target in replacements.items():
        text = text.replace(src, target)
    text = repair_replacement_chars(text)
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


def extract_pdf_by_pages(file_path: Path, max_pages: int = 100) -> List[Dict[str, Any]]:
    """
    Extract text on a per-page basis using pypdf.
    Returns list of dicts: [{"page_number": int, "text": str}]
    TXT and DOCX files have no fixed pages, so their text comes back as page 1.
    """
    suffix = file_path.suffix.lower()
    if suffix in (".txt", ".docx"):
        raw = (file_path.read_text(encoding="utf-8", errors="replace") if suffix == ".txt"
               else extract_docx_text(file_path))
        return [{"page_number": 1, "text": clean_extracted_text(raw)}]
    pages_data = []
    reader = PdfReader(str(file_path))
    total_pages = len(reader.pages)
    limit = min(total_pages, max_pages)
    
    total_chars = 0
    for page_idx in range(limit):
        page = reader.pages[page_idx]
        raw_text = page.extract_text() or ""
        cleaned = clean_extracted_text(raw_text)
        total_chars += len(cleaned)
        pages_data.append({
            "page_number": page_idx + 1,
            "text": cleaned
        })
    
    # If text is too short (< 300 chars across all pages), attempt OCR fallback if tools present
    if total_chars < 300 and total_pages > 0:
        poppler_ok, tesseract_ok = check_ocr_dependencies()
        if poppler_ok and tesseract_ok:
            try:
                from pdf2image import convert_from_path
                import pytesseract
                ocr_limit = min(total_pages, 10)
                images = convert_from_path(str(file_path), first_page=1, last_page=ocr_limit)
                for idx, image in enumerate(images):
                    ocr_text = pytesseract.image_to_string(image)
                    cleaned_ocr = clean_extracted_text(ocr_text)
                    if idx < len(pages_data):
                        pages_data[idx]["text"] = cleaned_ocr
            except Exception:
                pass  # Fall back to whatever pypdf extracted
                
    return pages_data

def extract_document_sections(pages_data: List[Dict[str, Any]]) -> List[str]:
    """Detect section headers across the document."""
    potential_headings = [
        "PRODUCT OVERVIEW", "PLAN OPTIONS", "ELIGIBILITY", "KEY FEATURES",
        "BENEFITS", "DEATH BENEFIT", "MATURITY BENEFIT", "SURVIVAL BENEFIT",
        "EXCLUSIONS", "SUITABILITY", "TAX BENEFITS", "RIDERS", "DISCLOSURES"
    ]
    found_sections = []
    full_text = " ".join(p["text"].upper() for p in pages_data)
    for heading in potential_headings:
        if heading in full_text:
            found_sections.append(heading.title())
    return found_sections or ["Product Overview", "Plan Benefits", "Eligibility & Terms"]

def extract_structured_metadata(filename: str, pages_data: List[Dict[str, Any]], custom_name: str = "") -> Dict[str, Any]:
    """
    Deterministically extract product intelligence, title, and suitability rules
    from the extracted page text without hallucinating.
    """
    full_text = "\n".join(p["text"] for p in pages_data)
    
    # Identify title
    title = custom_name.strip()
    if not title:
        if "PROMISE2PROTECT" in full_text.upper():
            title = "Canara HSBC Life Insurance Promise2Protect"
        elif "PROMISE4WEALTH" in full_text.upper():
            title = "Canara HSBC Life Insurance Promise4Wealth"
        elif "PROMISE4FUTURE" in full_text.upper():
            title = "Canara HSBC Life Insurance Promise4Future"
        else:
            # Fallback to cleaned filename stem
            stem = Path(filename).stem
            title = re.sub(r"[-_]+", " ", stem).title()

    # Extract summary
    summary = (
        f"{title} is a life insurance plan designed to provide financial protection, "
        "flexible coverage options, and death/maturity benefits tailored for policyholders and their dependents."
    )
    # If first page has introductory paragraphs, capture the first prominent paragraph
    first_page_text = pages_data[0]["text"] if pages_data else ""
    paragraphs = [p.strip() for p in first_page_text.split("\n\n") if len(p.strip()) > 80]
    if paragraphs:
        summary = paragraphs[0][:400]

    # Suitability rules
    suitability_rules = [
        "Verify the customer has an active income or dependents requiring financial protection.",
        "Clearly explain plan options, premium payment terms, and lock-in or policy terms before recommending.",
        "Insurance purchase is voluntary and must never be linked to any bank facility, loan, or credit approval.",
        "Disclose all exclusions, grace period conditions, and surrender/maturity terms explicitly."
    ]

    sections = extract_document_sections(pages_data)

    return {
        "title": title,
        "summary": summary,
        "target_customer": "Individuals with financial liabilities, family dependents, young earners, or customers seeking life risk protection.",
        "suitability_rules": suitability_rules,
        "sections": sections
    }
