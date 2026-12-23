"""The monolith's content pipeline: read uploaded policy PDFs, build curriculum modules,
question banks and video packages from them, and helpers for question ids.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from pypdf import PdfReader
from sqlalchemy.orm import Session
from sqlalchemy import text
from .ai import ai_service
from .config import ROOT_DIR
from .models import LearningAsset, Policy, UploadedFile
from .video import build_video_package, render_preview_video


# ── Constants ────────────────────────────────────────────────────────────────
QUESTION_FALLBACK = [
    {
        "type": "MCQ",
        "question_type": "MCQ",
        "prompt": "What must be completed before recommending a life insurance product?",
        "options": ["Needs analysis", "Premium collection", "Referral request", "Branch transfer"],
        "answer": "Needs analysis",
        "marks": 1,
        "topic": "Suitability",
        "rubric": ["need", "family", "income", "goal", "risk", "affordability"],
    },
    {
        "type": "Scenario",
        "question_type": "Scenario",
        "prompt": "A salaried parent has a home loan and one child. What would you check before proposing a plan?",
        "answer": "Dependents, loan protection, income replacement, affordability, policy tenure, riders, and disclosures.",
        "marks": 3,
        "topic": "Suitability",
        "rubric": ["dependent", "loan", "income", "cover", "afford", "rider", "disclosure"],
    },
]

SECTION_HEADINGS = [
    "LIFE INSURANCE - UNDERSTANDING",
    "INSURANCE AT AN EARLY AGE",
    "PLAN OPTIONS",
    "COVERAGE OPTIONS",
    "OPTION TO COVER SPOUSE",
    "DEATH BENEFIT PAYOUT OPTION",
    "MATURITY BENEFIT",
    "HOW DOES THE PLAN WORK",
]

PRODUCT_TYPES = [
    "Term Insurance", "ULIP", "Endowment Plan", "Money Back Policy",
    "Whole Life Insurance", "Child Plan", "Retirement Plan",
    "Health Insurance", "Annuity/Pension", "Rider/Add-on",
]


# ── Helpers ──────────────────────────────────────────────────────────────────
def policy_source_file(db: Session, policy_id: int) -> tuple[Path, UploadedFile]:
    """The policy's uploaded document on disk, wherever it was stored (old absolute paths included)."""
    from fastapi import HTTPException
    from .config import get_settings
    upload_dir = get_settings().upload_dir
    policy = db.get(Policy, policy_id)
    if not policy or not policy.file_id:
        raise HTTPException(status_code=404, detail="PDF not found")
    doc = db.get(UploadedFile, policy.file_id)
    if not doc:
        raise HTTPException(status_code=404, detail="PDF not found on disk")
    candidates = policy_file_candidates(doc, upload_dir)
    for candidate in candidates:
        if candidate.is_file():
            return candidate, doc
    raise HTTPException(status_code=404, detail=f"PDF not found on disk: {doc.filename}")


def policy_file_candidates(doc: "UploadedFile", upload_dir: Path) -> list[Path]:
    """Where a document's file may be: its stored path (absolute or relative, from any machine), its name in
    the upload folder, or pdf-service's copy in the same folder, saved as <name>_<12-hex content hash><ext>."""
    doc_p = Path(str(doc.path).replace("\\", "/"))
    found = [doc_p, ROOT_DIR / doc_p, upload_dir / doc_p.name, upload_dir / doc.filename]
    name = Path(doc.filename)
    pattern = re.compile(rf"^{re.escape(name.stem)}_[0-9a-f]{{12}}{re.escape(name.suffix)}$", re.I)
    if upload_dir.is_dir():
        found += sorted(p for p in upload_dir.iterdir() if pattern.match(p.name))
    return found


def extract_docx_text(path: Path) -> str:
    """Paragraph text of a .docx (a zip holding word/document.xml); no python-docx needed."""
    import zipfile
    from html import unescape
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, re.DOTALL)
    lines = ["".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)) for p in paragraphs]
    return unescape("\n".join(line for line in lines if line.strip()))


def extract_pdf_text(path: Path) -> str:
    """Text of an uploaded document; the upload route also accepts .txt and .docx."""
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return path.read_text(encoding="utf-8", errors="replace").strip()
    if suffix == ".docx":
        return extract_docx_text(path).strip()
    reader = PdfReader(str(path))
    pages = [(page.extract_text() or "") for page in reader.pages[:30]]
    text = "\n".join(pages).strip()
    if len(text) >= 300:
        return text
    return _ocr_pdf_text(path) or text


def _ocr_pdf_text(path: Path) -> str:
    """OCR the first 10 pages of a scanned PDF. Returns '' when OCR tools are missing or fail."""
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except Exception:
        return ""
    try:
        images = convert_from_path(str(path), first_page=1, last_page=10)
        return "\n".join(pytesseract.image_to_string(image) for image in images).strip()
    except Exception:
        return ""


def clean_pdf_text(text: str) -> str:
    """Fix ligatures and broken characters from PDF extraction and collapse runs of spaces."""
    replacements = {
        "ﬁ": "fi", "ﬀ": "ff", "beneﬁt": "benefit",
        "op\ufffdion": "option", "par\ufffdicipa\ufffdng": "participating",
    }
    for src, target in replacements.items():
        text = text.replace(src, target)
    return re.sub(r"[ \t]+", " ", text).strip()


def deterministic_policy_extract(text: str, filename: str) -> dict:
    """Policy details built without the AI model (title, category, summary, ...), used as a fallback."""
    title = (
        "Canara HSBC Life Insurance Promise2Protect"
        if "Promise2Protect" in text else filename.replace(".pdf", "")
    )
    return {
        "title": title,
        "category": "Protection / Term Insurance",
        "summary": (
            "A non-linked, non-participating, individual pure risk premium life insurance plan "
            "focused on protection with flexible payout and optional spouse coverage."
        ),
        "target_customer": (
            "Customers with dependents, home/education loans, young earners, married customers "
            "seeking spouse coverage, and customers wanting term protection."
        ),
        "suitability_rules": [
            "Use only for customers with a clear protection need or income dependency.",
            "Explain plan options clearly — do not imply bank facilities depend on buying insurance.",
            "Disclose payout option, maturity benefit rules, premium payment term, and conditions.",
        ],
    }


# ── PDF Ingestion ─────────────────────────────────────────────────────────────
async def ingest_policy_pdf(
    db: Session,
    filename: str,
    path: Path,
    content_name: str = "",
    voice: str = "default",
    category: str = "Product Training",
    channel: str = "HSBC",
    product_type: str = "Term Insurance",
    auto_generate: bool = True,
    background_tasks = None,
) -> dict:
    """Save an uploaded policy document: extract its text, create the file and policy rows,
    and optionally generate learning assets in the background.
    """
    text = clean_pdf_text(extract_pdf_text(path))
    try:
        rel_path = str(path.relative_to(ROOT_DIR))
    except ValueError:
        rel_path = f"uploads/{path.name}"
    document = UploadedFile(filename=filename, path=rel_path, extracted_text=text, status="Processed")
    db.add(document)
    db.commit()

    fallback = deterministic_policy_extract(text, filename)
    extracted = await ai_service.complete_json(
        "You extract compliant training intelligence from Indian life insurance policy documents.",
        f"Extract title, category, summary, target_customer, and suitability_rules from this policy text:\n{text[:12000]}",
        fallback,
    )

    policy = Policy(
        title=content_name or extracted.get("title") or fallback["title"],
        product_type=product_type,
        category=category or extracted.get("category") or fallback["category"],
        channel=channel or "HSBC",
        summary=extracted.get("summary") or fallback["summary"],
        target_customer=json.dumps(extracted.get("target_customer") or fallback["target_customer"]),
        suitability_rules=json.dumps(extracted.get("suitability_rules") or fallback["suitability_rules"]),
        file_id=document.id,
        approval_status="Needs Review",
    )
    db.add(policy)
    db.commit()

    if auto_generate:
        # Create placeholders instantly so UI isn't empty
        create_asset_placeholders(db, policy, text, channel)
        db.commit() # Save placeholders so background task can find them
        
        if background_tasks:
            background_tasks.add_task(background_generate_assets, policy.id, text, voice, channel)
        else:
            await generate_assets_for_policy(db, policy, text, voice, channel)
    else:
        db.commit()
    return {
        "ok": True,
        "document_id": document.id,
        "policy_id": policy.id,
        "status": "Processed",
        "filename": document.filename,
        "title": policy.title,
        "channel": policy.channel,
        "summary": policy.summary,
        "product_type": policy.product_type,
    }


def create_asset_placeholders(db: Session, policy: Policy, source_text: str, channel: str):
    """Create empty question-bank assets for each of the policy's channels, to be filled in later."""
    import json
    import re
    from .models import LearningAsset
    channels_str = channel or policy.channel or "HSBC"
    channels = [c.strip() for c in re.split(r"[;,]", channels_str) if c.strip()]
    if not channels: channels = ["HSBC"]
    channels = list(dict.fromkeys(channels))

    existing_videos = db.query(LearningAsset).filter(LearningAsset.policy_id == policy.id, LearningAsset.asset_type == "video_package").count()
    if existing_videos == 0:
        modules = build_curriculum_modules(policy, source_text)
        for index, module_data in enumerate(modules, start=1):
            chapter_name = f"Chapter {index}: {module_data['title']}"
            video_package = {"render_status": "Processing", "audio_status": "Processing", "module_title": module_data['title']}
            db.add(LearningAsset(
                policy_id=policy.id,
                chapter=chapter_name,
                title=f"Module {index}: {module_data['title']}",
                asset_type="video_package",
                body=json.dumps(video_package, indent=2),
                status="Needs Review",
            ))
            db.add(LearningAsset(
                policy_id=policy.id,
                chapter=chapter_name,
                title=f"Trainer Script {index}: {module_data['title']}",
                asset_type="trainer_script",
                body="Generating script...",
                status="Needs Review",
            ))

    for channel_name in channels:
        existing_qbank = db.query(LearningAsset).filter(
            LearningAsset.policy_id == policy.id,
            LearningAsset.asset_type == "question_bank",
            LearningAsset.title.like(f"%{channel_name}%")
        ).first()
        if not existing_qbank:
            db.add(LearningAsset(
                policy_id=policy.id,
                chapter="Question Bank",
                title=f"{policy.title} — {channel_name} Question Bank",
                asset_type="question_bank",
                body="[]",
                status="Active",
            ))

async def background_generate_assets(policy_id: int, source_text: str | None, voice: str, channel: str):
    """Generate a policy's learning assets in a background task with its own database session."""
    from .database import SessionLocal
    db = SessionLocal()
    try:
        policy = db.get(Policy, policy_id)
        if policy:
            await generate_assets_for_policy(db, policy, source_text, voice, channel, background_tasks=None)
            db.commit()
    except Exception as e:
        print(f"Background asset generation failed: {e}")
    finally:
        db.close()


def render_video_background(asset_id: int, package: dict, database_url: str):
    """Render a video asset's preview in the background and save the result on the asset."""
    from .database import SessionLocal
    from .models import LearningAsset
    from .video import render_preview_video
    import json
    from pathlib import Path
    
    db = SessionLocal()
    try:
        output, has_audio, total_duration = render_preview_video(asset_id, package)
        package["preview_video_url"] = f"/generated/{Path(output).name}"
        package["render_status"] = "Preview Ready"
        package["audio_status"] = "Narration Ready" if has_audio else "No TTS voice"
        package["duration_seconds"] = total_duration
        package["estimated_minutes"] = max(1, round(total_duration / 60))
        
        asset = db.query(LearningAsset).filter(LearningAsset.id == asset_id).first()
        if asset:
            asset.body = json.dumps(package, indent=2)
            db.commit()
    except Exception as exc:
        package["render_status"] = "Preview Failed"
        package["render_error"] = str(exc)
        asset = db.query(LearningAsset).filter(LearningAsset.id == asset_id).first()
        if asset:
            asset.body = json.dumps(package, indent=2)
            db.commit()
    finally:
        db.close()


async def build_module_script(policy: Policy, module: dict, source_text: str = "", additional_prompt: str | None = None) -> str:
    """Write a trainer script for one curriculum module.

    The AI model writes it from the policy text; a template version is used if the model fails.
    """
    deterministic = (
        f"Trainer Script: {module['title']}\n\n"
        f"Objective: {module['objective']}\n\n"
        f"Explain: {module['explanation']}\n\n"
        f"Key brochure points:\n- " + "\n- ".join(module["key_points"]) + "\n\n"
        f"Sales talk track: {module['sales_talk']}\n\n"
        f"Objection handling: {module['objection_handling']}\n\n"
        f"Compliance guardrails: {module['compliance']}\n\n"
        f"Knowledge check: {module['knowledge_check']}\n"
    )
    
    system_prompt = (
        "You are an elite Canara HSBC Life Insurance sales trainer in India. "
        "Your goal is to create highly specific, actionable, and compliant training scripts for sales staff."
    )
    
    user_prompt = (
        f"Policy Name: {policy.title}\n"
        f"Module Topic: {module['title']}\n"
        f"Module Objective: {module['objective']}\n"
        f"Target Audience: Indian Life Insurance Customers\n\n"
        f"--- POLICY SOURCE EXTRACT ---\n{source_text[:6000]}\n-----------------------------\n\n"
        "Create a detailed, highly specific trainer script for this module.\n"
        "CRITICAL REQUIREMENTS:\n"
        "1. Use EXACT numbers, ages, policy terms, and exact feature names from the source extract. No generic placeholders.\n"
        "2. ALL currency units MUST be in Indian Rupees (₹) (e.g. ₹50,000, ₹10 Lakhs). NEVER use dollars ($) or generic 'currency'.\n"
        "3. Explain concepts using a realistic Indian customer scenario (e.g. 'Ramesh, a 35-year old IT professional...').\n"
        "4. Include a 'Sales Discovery' section with exact questions the rep should ask.\n"
        "5. Include a strict 'Compliance Disclosures' section based on the policy rules.\n"
        "6. Do NOT invent benefits. Stick strictly to the policy source, but extract the most compelling details."
    )
    
    if additional_prompt:
        user_prompt += f"\n7. ADDITIONAL ADMIN INSTRUCTION: {additional_prompt}"
    
    try:
        enhanced = await ai_service.complete(system_prompt, user_prompt)
        if enhanced and not enhanced.startswith("[Ollama fallback:"):
            return enhanced
    except Exception:
        pass
    return deterministic


# ── Asset Generation (Videos + Question Bank — NO auto-Assessment) ──────────
async def generate_assets_for_policy(
    db: Session,
    policy: Policy,
    source_text: str | None = None,
    voice: str = "default",
    channel: str = "",
    mcq_count: int = 15,
    short_count: int = 6,
    scenario_count: int = 6,
    additional_prompt: str | None = None,
    background_tasks = None,
) -> None:
    """Generate a policy's learning assets: curriculum modules with scripts and video packages,
    plus MCQ, short-answer and scenario questions.
    """
    channels_str = channel or policy.channel or "HSBC"
    channels = [c.strip() for c in re.split(r"[;,]", channels_str) if c.strip()]
    if not channels: channels = ["HSBC"]
    channels = list(dict.fromkeys(channels))

    if not source_text and policy.file_id:
        doc = db.get(UploadedFile, policy.file_id)
        source_text = doc.extracted_text if doc else ""
    source_text = clean_pdf_text(source_text or "")
    
    modules = build_curriculum_modules(policy, source_text)

    # Question Bank
    # First, figure out which channels actually need questions
    channels_needing_qs = []
    for channel_name in channels:
        bank_asset = db.query(LearningAsset).filter(
            LearningAsset.policy_id == policy.id,
            LearningAsset.asset_type == "question_bank",
            LearningAsset.title.like(f"%{channel_name}%")
        ).first()

        if bank_asset and len(json.loads(bank_asset.body or "[]")) > 0:
            continue
            
        if not bank_asset:
            bank_asset = LearningAsset(
                policy_id=policy.id,
                chapter="Question Bank",
                title=f"{policy.title} — {channel_name} Question Bank",
                asset_type="question_bank",
                body="[]",
                status="Active",
            )
            db.add(bank_asset)
            db.commit()
            
        channels_needing_qs.append((channel_name, bank_asset.id if bank_asset else None))

    if channels_needing_qs:
        db.commit() # Release any locks before slow AI loop
        
        # Generate all questions ONCE for all channels
        all_questions = []
        for module_data in modules:
            module_qs = await build_questions_for_module(module_data, policy.title)
            all_questions.extend(module_qs)

        # Now stamp and save them for each channel that needs them
        for channel_name, bank_asset_id in channels_needing_qs:
            stamped = []
            for idx, q in enumerate(all_questions):
                stamped.append({
                    **q,
                    "channel": channel_name,
                    "policy_id": policy.id,
                    "policy_title": policy.title,
                    "review_status": "Needs Review",
                    "qid": f"{bank_asset_id}_{idx}",
                })

            # Re-fetch the asset to update it (since we committed earlier)
            bank_asset = db.query(LearningAsset).filter(LearningAsset.id == bank_asset_id).first()
            if bank_asset:
                bank_asset.body = json.dumps(stamped, indent=2)
                db.commit()

    # Videos
    for index, module_data in enumerate(modules, start=1):
        chapter_name = f"Chapter {index}: {module_data['title']}"
        video_asset = db.query(LearningAsset).filter(
            LearningAsset.policy_id == policy.id,
            LearningAsset.chapter == chapter_name,
            LearningAsset.asset_type == "video_package"
        ).first()

        if not video_asset:
            # If not created by placeholder, create it
            video_package = {"render_status": "Processing", "audio_status": "Processing"}
            video_asset = LearningAsset(
                policy_id=policy.id,
                chapter=chapter_name,
                title=f"Module {index}: {module_data['title']}",
                asset_type="video_package",
                body=json.dumps(video_package, indent=2),
                status="Needs Review",
            )
            db.add(video_asset)
            db.commit()

        db.commit() # Release read/write locks before slow AI call
        script = await build_module_script(policy, module_data, source_text, additional_prompt)
        video_package = build_video_package(
            policy.title, policy.summary, policy.target_customer,
            script, module_data, voice, channels[0]
        )
        
        video_package["render_status"] = "Processing"
        video_package["audio_status"] = "Processing"
        video_asset.body = json.dumps(video_package, indent=2)
        db.commit()

        import asyncio
        try:
            output, has_audio, total_duration = await asyncio.to_thread(render_preview_video, video_asset.id, video_package)
            video_package["preview_video_url"] = f"/generated/{Path(output).name}"
            video_package["render_status"] = "Preview Ready"
            video_package["audio_status"] = "Narration Ready" if has_audio else "No TTS voice"
            video_package["duration_seconds"] = total_duration
            video_package["estimated_minutes"] = max(1, round(total_duration / 60))
        except Exception as exc:
            video_package["render_status"] = "Preview Failed"
            video_package["render_error"] = str(exc)
        video_asset.body = json.dumps(video_package, indent=2)
        db.commit()

        # Trainer script
        trainer_asset = db.query(LearningAsset).filter(
            LearningAsset.policy_id == policy.id,
            LearningAsset.chapter == chapter_name,
            LearningAsset.asset_type == "trainer_script"
        ).first()
        if trainer_asset:
            trainer_asset.body = script
            db.commit()
        else:
            db.add(LearningAsset(
                policy_id=policy.id,
                chapter=chapter_name,
                title=f"Trainer Script {index}: {module_data['title']}",
                asset_type="trainer_script",
                body=script,
                status="Needs Review",
            ))
            db.commit()

def build_curriculum_modules(policy: Policy, text: str) -> list[dict]:
    """Return the fixed set of curriculum modules for a term-insurance policy, filled from its text."""
    return [
        module(
            "Life Insurance Need and Product Positioning",
            "Teach why term insurance matters and how to position the product.",
            "A term plan offers life cover for a defined period. Position it as protection-first, not investment. "
            "Explain how it helps family maintain financial stability if the earning member is absent.",
            [
                "Life insurance gives loved ones financial stability if the life assured is absent.",
                "A term plan offers life cover for a defined period.",
                "This plan is non-linked, non-participating, pure risk premium.",
                "Position as protection first, not an investment product.",
            ],
            "Best for customers with dependents, liabilities, and a need for affordable high cover.",
        ),
        module(
            "Why Buying Early Matters",
            "Train staff to explain early-age advantages without pressure selling.",
            "Lower premiums at younger ages, stable premiums through the policy term, debt protection, "
            "and tax benefits as per applicable law. Tone should be educational, not fear-based.",
            [
                "Buying early can help customers access lower premiums.",
                "Premium remains the same till end of policy term, subject to conditions.",
                "Cover can protect against debts such as education or business loans.",
                "Tax benefits may be available as per applicable laws.",
            ],
            "Useful for young salaried customers, first jobbers, newly married, and customers starting loans.",
        ),
        module(
            "Plan Options: Life Secure vs Return of Premium",
            "Help sales staff compare the two plan options accurately.",
            "Life Secure is the pure protection option. Life Secure with Return of Premium adds survival benefit "
            "through return of premiums at policy term end, subject to conditions. Do not call it free insurance.",
            [
                "Life Secure pays Sum Assured on Death if the policy is in force.",
                "Life Secure with Return of Premium provides life cover and return of premiums on survival, subject to conditions.",
                "Return of Premium should not be explained as free money.",
                "Customer chooses based on protection need and preference for survival benefit.",
            ],
            "Life Secure for pure protection; Return of Premium for those valuing premium return on survival.",
        ),
        module(
            "Coverage Options and Life Stage Enhancement",
            "Explain level cover, increasing cover, and sum assured enhancement events.",
            "Level Cover keeps Sum Assured stable. Increasing Cover raises cover by 10% per annum (simple interest) "
            "capped at 100% of original Sum Assured. Life Stage Enhancement for events like marriage, child birth/adoption, "
            "or new house purchase — subject to underwriting.",
            [
                "Level Cover keeps Sum Assured constant throughout the policy term.",
                "Increasing Cover: 10% per annum simple interest after each year, capped at 100% of original Sum Assured.",
                "Life Stage Enhancement may increase Sum Assured on qualifying life events.",
                "Coverage options chosen at inception cannot be altered during the policy term.",
            ],
            "Best for customers expecting rising responsibilities or wanting cover aligned with future life stages.",
        ),
        module(
            "Spouse Cover and Family Protection",
            "Train staff to handle joint protection conversations.",
            "Both life assured and spouse can be covered under Life Secure, subject to terms. On first death, "
            "death benefit is paid and cover continues for the surviving life. Working spouse can choose "
            "coverage/payout options; non-working spouse Sum Assured fixed at inception.",
            [
                "Both life assured and spouse can be covered under Life Secure, subject to terms.",
                "On first death, death benefit is paid; cover continues for the surviving life.",
                "Working spouse can choose coverage and payout options at inception.",
                "Non-working spouse Sum Assured is fixed at inception; payout options are restricted.",
            ],
            "Useful for married customers, dual-income families, and households where both lives contribute economic value.",
        ),
        module(
            "Death Benefit, Maturity Benefit and Compliance Disclosure",
            "Make sales staff confident on payout options, maturity rules, and compliant closing.",
            "Death benefit may be lump sum, monthly income, or mix. Monthly income may be level or increasing, "
            "payable for 60 months. Under Life Secure, no maturity benefit on survival. Under Return of Premium, "
            "maturity benefit may be payable if policy is in force.",
            [
                "Death benefit can be lump sum, monthly income, or part lump sum plus part monthly income.",
                "Monthly income can be level or increasing at 5% or 10% simple interest, payable for 60 months.",
                "Under Life Secure, no maturity benefit is payable on survival till policy term completion.",
                "Under Return of Premium, maturity benefit may be payable on survival if policy is in force.",
                "Insurance purchase is voluntary and not linked to any banking facility.",
            ],
            "Important for all customers — payout misunderstanding is a major mis-selling risk.",
        ),
    ]


def module(title: str, objective: str, brochure_text: str, key_points: list[str], target_customer: str) -> dict:
    """Build one curriculum module dict, with a colour palette picked from its title."""
    palettes = [
        {"bg": "#071a33", "accent": "#005ea8"},
        {"bg": "#17361f", "accent": "#0f7a55"},
        {"bg": "#31210a", "accent": "#c9972d"},
        {"bg": "#2d1832", "accent": "#8653a5"},
        {"bg": "#102b3d", "accent": "#2387a7"},
        {"bg": "#341b1b", "accent": "#b54708"},
    ]
    palette = palettes[abs(hash(title)) % len(palettes)]
    return {
        "title": title,
        "objective": objective,
        "explanation": summarize_section(brochure_text, key_points),
        "key_points": key_points,
        "chapter_summary": " ".join(key_points[:3]),
        "estimated_minutes": 4,
        "palette": palette,
        "target_customer": target_customer,
        "sales_talk": (
            "Start with discovery: who depends on your income, what loans or goals must be protected, "
            "what premium is comfortable, and whether you prefer pure protection or return of premium. "
            "Then map the brochure feature to the customer's stated need."
        ),
        "objection_handling": (
            "If customer says term has no value unless a claim happens, explain risk transfer and family protection. "
            "If they ask about returns, explain the Return of Premium option with conditions — do not overstate."
        ),
        "compliance": (
            "Benefits depend on plan option, coverage option, policy being in force, underwriting, and policy terms. "
            "Never link insurance purchase to bank facility and never hide exclusions, taxes, or conditions."
        ),
        "knowledge_check": (
            f"Ask the learner to identify the right customer profile for '{title}' "
            "and name two disclosures required before recommendation."
        ),
    }


def extract_sections(text: str) -> dict[str, str]:
    """Split policy text into sections by the known brochure headings."""
    upper = text.upper()
    positions = []
    for heading in SECTION_HEADINGS:
        index = upper.find(heading)
        if index >= 0:
            positions.append((index, heading))
    positions.sort()
    sections = {}
    for i, (start, heading) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else min(len(text), start + 5000)
        sections[heading] = text[start:end].strip()
    return sections


def summarize_section(section: str, fallback_points: list[str]) -> str:
    """Return a section's cleaned text (up to 520 chars), or the fallback points if it is too short."""
    cleaned = re.sub(r"\s+", " ", section).strip()
    cleaned = re.sub(r"(\d{1,3}[,\d]*\s+){4,}", "", cleaned)
    if len(cleaned) > 160:
        return cleaned[:520]
    return " ".join(fallback_points)


async def build_questions_for_module(module_data: dict, policy_title: str) -> list[dict]:
    """Have the AI model write 8 MCQs and 2 scenario/short-answer questions for a module."""
    prompt = (
        f"You are an expert instructional designer creating an assessment for the life insurance policy: {policy_title}.\n"
        f"Generate exactly 8 MCQs and 2 Scenario/Short Answer questions for the module: {module_data['title']}.\n"
        f"The key concepts to test are: {', '.join(module_data['key_points'])}.\n"
        "Ensure the questions are high quality, in-depth, varied in difficulty (Easy, Medium, Hard), and heavily test real-world application and policy specifics.\n"
        "Do NOT prefix the questions with 'Q1', 'Q2', etc. Just write the question text directly.\n"
        "For MCQs, ensure the 'options' list contains actual descriptive answers, NOT just 'A', 'B', 'C', 'D'.\n"
        "Return a JSON array of question objects. Each object must have:\n"
        "- 'type' (either 'MCQ', 'Short Answer', or 'Scenario')\n"
        "- 'question_type' (same as 'type')\n"
        "- 'marks' (number, 1 for MCQ, 3-5 for Short Answer/Scenario)\n"
        "- 'difficulty' ('Easy', 'Medium', or 'Hard')\n"
        "- 'topic' (string, the module title)\n"
        "- 'prompt' (string, the question text)\n"
        "- 'options' (list of 4 descriptive strings, ONLY if MCQ)\n"
        "- 'answer' (string, the exact correct option for MCQ, or grading rubric summary for Short Answer)\n"
        "- 'rubric' (list of strings, keywords for AI grading, mostly needed for Short Answer/Scenario)\n"
        "- 'review_status' (always 'Needs Review')"
    )
    
    fallback = []
    # Minimal fallback in case AI fails
    for i in range(2):
        fallback.append({
            "type": "MCQ", "question_type": "MCQ", "marks": 1, "difficulty": "Medium",
            "topic": module_data["title"], "prompt": f"Which of the following best describes the objective: {module_data['objective']}?",
            "options": ["Option A is correct", "Option B is incorrect", "Option C is incorrect", "Option D is incorrect"], "answer": "Option A is correct", "rubric": ["objective"], "review_status": "Needs Review"
        })
        
    questions = await ai_service.complete_json(
        "You create varied, high quality life insurance assessment questions in JSON array format.",
        prompt,
        fallback
    )
    
    if isinstance(questions, dict) and "questions" in questions:
        questions = questions["questions"]
        
    return questions if isinstance(questions, list) else fallback


def keyword_rubric(text: str) -> list[str]:
    """Return up to 8 distinct long words from the text, used as a simple grading rubric."""
    words = re.findall(r"[A-Za-z]{5,}", text.lower())
    seen: list[str] = []
    for word in words:
        if word not in seen:
            seen.append(word)
    return seen[:8] or ["policy", "benefit", "customer", "suitability"]


# ── Timestamps ────────────────────────────────────────────────────────────────
# The database stores naive UTC datetimes (datetime.utcnow); the API marks them
# with "Z" so browsers convert them to local time correctly.
def utc_iso(value: datetime | None) -> str | None:
    """Format a datetime as an ISO string in UTC ending in Z (naive datetimes are taken as UTC)."""
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat().replace("+00:00", "Z")


# ── Video availability ───────────────────────────────────────────────────────
def video_file_missing(asset: LearningAsset) -> bool:
    """True when a video package has no playable preview file on disk."""
    if asset.asset_type != "video_package":
        return False
    try:
        url = json.loads(asset.body or "{}").get("preview_video_url") or ""
    except Exception:
        url = ""
    from .config import get_settings
    return not url or not any((d / Path(url).name).exists() for d in get_settings().media_dirs)


# ── Question bank IDs ─────────────────────────────────────────────────────────
# Every question in a question_bank asset carries a stable "qid" of the form
# "<asset_id>_<n>". It is never derived from list position, so deleting a
# question does not change the ids of the ones after it.
def load_question_bank(asset: LearningAsset) -> tuple[list[dict], bool]:
    """Return the asset's questions with qids filled in, and whether any were added."""
    try:
        questions = json.loads(asset.body or "[]")
    except Exception:
        questions = []
    if not isinstance(questions, list):
        questions = []
    prefix = f"{asset.id}_"
    seen: set[str] = set()
    highest = -1
    for q in questions:
        qid = str(q.get("qid") or "")
        if qid.startswith(prefix) and qid[len(prefix):].isdigit():
            highest = max(highest, int(qid[len(prefix):]))
    changed = False
    for q in questions:
        qid = q.get("qid")
        if not qid or qid in seen or not str(qid).startswith(prefix):
            highest += 1
            q["qid"] = f"{prefix}{highest}"
            changed = True
        seen.add(q["qid"])
    return questions, changed


def next_question_id(asset: LearningAsset, questions: list[dict]) -> str:
    """Return the next free question id in a bank ('<asset id>_<number>')."""
    prefix = f"{asset.id}_"
    numbers = [int(str(q["qid"])[len(prefix):]) for q in questions
               if str(q.get("qid", "")).startswith(prefix) and str(q["qid"])[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=-1) + 1}"


def backfill_question_ids(db: Session) -> None:
    """Give an id to every question-bank question that does not have one yet."""
    for asset in db.query(LearningAsset).filter(LearningAsset.asset_type == "question_bank").all():
        questions, changed = load_question_bank(asset)
        if changed:
            asset.body = json.dumps(questions, indent=2)
    db.commit()


def questions_by_qid(db: Session, qids: list[str]) -> dict[str, tuple[LearningAsset, list[dict], dict]]:
    """Map each requested qid to (asset, that asset's question list, question)."""
    asset_ids = set()
    for qid in qids:
        head = str(qid).split("_")[0]
        if head.isdigit():
            asset_ids.add(int(head))
    found: dict[str, tuple[LearningAsset, list[dict], dict]] = {}
    for asset in db.query(LearningAsset).filter(LearningAsset.id.in_(asset_ids),
                                                LearningAsset.asset_type == "question_bank").all():
        questions, _ = load_question_bank(asset)
        for q in questions:
            if q["qid"] in qids:
                found[q["qid"]] = (asset, questions, q)
    return found


def json_id_list(raw: str | None) -> list[int]:
    """Parse a JSON list of ids, returning [] for anything that is not one."""
    try:
        value = json.loads(raw or "[]")
        return [int(v) for v in value] if isinstance(value, list) else []
    except Exception:
        return []


# ── Seed Database (clean, minimal) ───────────────────────────────────────────
def seed_database(db: Session) -> None:
    """Column additions for databases created by older versions (users are core-auth-service's now)."""
    try:
        db.execute(text("ALTER TABLE policies ADD COLUMN is_archived INTEGER DEFAULT 0"))
        db.commit()
    except Exception:
        db.rollback()


def resolve_target_user_ids(channel: str | None = None, team_id: int | None = None,
                            user_id: int | None = None, user_ids: list[int] | None = None) -> list[int]:
    """Active users addressed by any mix of channel, team and explicit ids (answered by core-auth-service)."""
    from .auth_client import resolve_learners
    return resolve_learners(channel, team_id, list(user_ids or []) + ([user_id] if user_id else []))
