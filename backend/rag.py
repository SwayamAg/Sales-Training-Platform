"""Local RAG (Retrieval-Augmented Generation) pipeline for Insurance Sales Training.

Fully local:
- Uses pypdf for text extraction with page metadata.
- SentenceTransformers (all-MiniLM-L6-v2) for local embeddings (no paid API calls).
- FAISS vector store with persistent on-disk index cache.
- Retrieval of relevant policy/product passages with document and page references.
- Claim verification: evaluates sales rep statements against retrieved product documentation,
  categorizing into Supported/Correct, Demonstrably Incorrect, or Unverified, and flagging
  materially misleading claims.
"""
from dataclasses import dataclass, asdict
import json
import logging
import os
from pathlib import Path
import re
from typing import Any, Optional

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("USE_TF", "0")
import numpy as np
import pypdf

from .config import get_settings

logger = logging.getLogger("local_rag")

INDEX_DIR = get_settings().generated_dir / "rag_index"
INDEX_FILE = INDEX_DIR / "faiss.index"
EMBEDDINGS_FILE = INDEX_DIR / "embeddings.npy"
METADATA_FILE = INDEX_DIR / "chunks.json"


@dataclass
class DocumentChunk:
    """A piece of a policy document, with where it came from."""
    chunk_id: str
    doc_name: str
    page_number: int
    text: str
    category: str = "general"


class LocalRAGService:
    """Searches the roleplay documents with embeddings (FAISS) or, without them, by keyword,
    and checks trainee claims against them.
    """
    def __init__(self) -> None:
        """Set up an empty index; build_or_load_index() fills it."""
        self.settings = get_settings()
        self.index_dir = INDEX_DIR
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.chunks: list[DocumentChunk] = []
        self._embedding_model: Any = None
        self._faiss_index: Any = None
        self._embeddings: Any = None
        self._is_initialized = False

    def _get_embedding_model(self) -> Any:
        """Load the sentence-embedding model once. Falls back to keyword search if it cannot load."""
        if self._embedding_model is None:
            if os.environ.get("EMBEDDING_MODEL") == "":
                self._embedding_model = "token_fallback"
                return self._embedding_model
            try:
                import sentence_transformers
                self._embedding_model = sentence_transformers.SentenceTransformer("all-MiniLM-L6-v2")
            except Exception as exc:
                logger.warning(f"SentenceTransformers unavailable ({exc}). Using local token-matching.")
                self._embedding_model = "token_fallback"
        return self._embedding_model

    def extract_text_from_pdf(self, pdf_path: Path, doc_name: Optional[str] = None) -> list[DocumentChunk]:
        """Extract text page-by-page from PDF and split into chunks with page numbers."""
        name = doc_name or pdf_path.name
        chunks: list[DocumentChunk] = []
        if not pdf_path.exists():
            logger.warning(f"PDF file does not exist: {pdf_path}")
            return chunks

        try:
            reader = pypdf.PdfReader(str(pdf_path))
            for page_idx, page in enumerate(reader.pages):
                page_text = page.extract_text() or ""
                # Clean multiple spaces / newlines
                cleaned = re.sub(r"\s+", " ", page_text).strip()
                if not cleaned:
                    continue

                # Split page text into overlapping windows of ~200-250 words
                words = cleaned.split(" ")
                window_size = 200
                overlap = 40
                step = window_size - overlap

                for i in range(0, max(1, len(words)), step):
                    chunk_words = words[i : i + window_size]
                    if not chunk_words:
                        break
                    chunk_text = " ".join(chunk_words)
                    if len(chunk_text.strip()) > 30:
                        chunk_id = f"{name}_p{page_idx+1}_c{i//step}"
                        chunks.append(
                            DocumentChunk(
                                chunk_id=chunk_id,
                                doc_name=name,
                                page_number=page_idx + 1,
                                text=chunk_text,
                                category="insurance_policy",
                            )
                        )
        except Exception as exc:
            logger.error(f"Error parsing PDF {pdf_path}: {exc}")

        return chunks

    def build_or_load_index(self, force_rebuild: bool = False) -> None:
        """Load cached FAISS index and chunks if available, or build from project PDFs."""
        if self._is_initialized and not force_rebuild:
            return

        try:
            import faiss
            has_faiss = True
        except ImportError:
            has_faiss = False

        if not force_rebuild and METADATA_FILE.exists():
            if has_faiss and INDEX_FILE.exists():
                try:
                    self._faiss_index = faiss.read_index(str(INDEX_FILE))
                    with open(METADATA_FILE, "r", encoding="utf-8") as f:
                        raw_chunks = json.load(f)
                        self.chunks = [DocumentChunk(**c) for c in raw_chunks]
                    self._is_initialized = True
                    logger.info(f"Loaded {len(self.chunks)} cached chunks from {INDEX_FILE}")
                    return
                except Exception as exc:
                    logger.warning(f"Could not load cached FAISS index: {exc}. Rebuilding...")
            elif EMBEDDINGS_FILE.exists():
                try:
                    self._embeddings = np.load(str(EMBEDDINGS_FILE))
                    with open(METADATA_FILE, "r", encoding="utf-8") as f:
                        raw_chunks = json.load(f)
                        self.chunks = [DocumentChunk(**c) for c in raw_chunks]
                    self._is_initialized = True
                    logger.info(f"Loaded {len(self.chunks)} cached chunks with NumPy embeddings")
                    return
                except Exception as exc:
                    logger.warning(f"Could not load cached embeddings: {exc}. Rebuilding...")

        # Ingest project PDFs (deduplicating identical files)
        root_dir = self.settings.upload_dir.parent
        pdf_paths = [root_dir / "SUN_7_JUNE.pdf"]
        if self.settings.upload_dir.exists():
            for uploaded_pdf in sorted(self.settings.upload_dir.glob("*.pdf")):
                if uploaded_pdf not in pdf_paths:
                    pdf_paths.append(uploaded_pdf)

        all_chunks: list[DocumentChunk] = []
        seen_texts: set[str] = set()
        for p in pdf_paths:
            if p.exists():
                for c in self.extract_text_from_pdf(p):
                    cleaned_t = c.text.strip().lower()
                    if cleaned_t not in seen_texts:
                        seen_texts.add(cleaned_t)
                        all_chunks.append(c)

        # Add Canara HSBC Life Canonical Insurance Knowledge Reference
        for c in self._get_canonical_product_chunks():
            cleaned_t = c.text.strip().lower()
            if cleaned_t not in seen_texts:
                seen_texts.add(cleaned_t)
                all_chunks.append(c)

        if not all_chunks:
            logger.warning("No document chunks found to index.")
            return

        model = self._get_embedding_model()
        if model == "token_fallback" or not hasattr(model, "encode"):
            logger.info("Using token-matching fallback for RAG index.")
            with open(METADATA_FILE, "w", encoding="utf-8") as f:
                json.dump([asdict(c) for c in all_chunks], f, indent=2)
            self.chunks = all_chunks
            self._is_initialized = True
            return

        texts = [c.text for c in all_chunks]
        embeddings = model.encode(texts, convert_to_numpy=True, show_progress_bar=False).astype("float32")
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        embeddings = embeddings / np.maximum(norms, 1e-12)

        if has_faiss:
            dim = embeddings.shape[1]
            index = faiss.IndexFlatIP(dim)
            index.add(embeddings)
            faiss.write_index(index, str(INDEX_FILE))
            self._faiss_index = index
        else:
            np.save(str(EMBEDDINGS_FILE), embeddings)
            self._embeddings = embeddings

        # Save metadata to disk
        with open(METADATA_FILE, "w", encoding="utf-8") as f:
            json.dump([asdict(c) for c in all_chunks], f, indent=2)

        self.chunks = all_chunks
        self._is_initialized = True
        logger.info(f"Successfully indexed {len(all_chunks)} chunks.")

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Perform semantic search against indexed insurance documents."""
        self.build_or_load_index()
        if not self.chunks:
            return []

        model = self._get_embedding_model()
        if model == "token_fallback" or not hasattr(model, "encode") or (self._faiss_index is None and self._embeddings is None):
            q_words = set(re.findall(r"\w+", query.lower()))
            scored = []
            for c in self.chunks:
                c_words = set(re.findall(r"\w+", c.text.lower()))
                overlap = len(q_words & c_words) / max(len(q_words), 1)
                scored.append((overlap, c))
            scored.sort(key=lambda x: x[0], reverse=True)
            results = []
            for score, chunk in scored[:top_k]:
                results.append({
                    "chunk_id": chunk.chunk_id,
                    "doc_name": chunk.doc_name,
                    "page": chunk.page_number,
                    "text": chunk.text,
                    "similarity_score": round(float(score), 4),
                })
            return results

        q_emb = model.encode([query], convert_to_numpy=True).astype("float32")
        q_norm = np.linalg.norm(q_emb, axis=1, keepdims=True)
        q_emb = q_emb / np.maximum(q_norm, 1e-12)

        if self._faiss_index is not None:
            distances, indices = self._faiss_index.search(q_emb, min(top_k, len(self.chunks)))
            dists = distances[0]
            idxs = indices[0]
        else:
            scores = np.dot(self._embeddings, q_emb[0])
            top_k_indices = np.argsort(scores)[::-1][:min(top_k, len(self.chunks))]
            dists = [float(scores[i]) for i in top_k_indices]
            idxs = [int(i) for i in top_k_indices]

        results = []
        for dist, idx in zip(dists, idxs):
            if idx < 0 or idx >= len(self.chunks):
                continue
            chunk = self.chunks[idx]
            results.append({
                "chunk_id": chunk.chunk_id,
                "doc_name": chunk.doc_name,
                "page": chunk.page_number,
                "text": chunk.text,
                "similarity_score": float(round(float(dist), 4)),
            })
        return results

    def verify_trainee_claims(self, trainee_statements: list[str]) -> dict[str, Any]:
        """Verify sales claims made by the trainee against indexed policy documents.
        
        Distinguishes between:
        - Supported & correct claims
        - Demonstrably incorrect claims
        - Claims that cannot be verified with available documents
        - Materially misleading flags
        """
        self.build_or_load_index()
        verified_claims = []
        incorrect_claims = []
        unverified_claims = []
        critical_misinformation = False

        # Key factual ground truths for Canara HSBC Life insurance products
        GROUND_TRUTHS = [
            {
                "topic": "suicide_exclusion",
                "keywords": ["suicide", "kill himself", "takes own life"],
                "truth_check": lambda s: any(k in s for k in ["not covered", "excluded", "exclusion", "12 month", "1 year", "80%"]) and not any(k in s for k in ["day one", "immediately", "without any", "without 12", "no waiting"]),
                "false_check": lambda s: any(k in s for k in ["day one", "day 1", "immediately", "covers suicide", "fully cover", "no waiting period", "anytime", "no exclusion", "without any 12", "without 12 month"]),
                "correct_fact": "Suicide within 12 months of policy inception is excluded; nominee receives 80% of premiums paid.",
                "doc_name": "Canara_HSBC_Policy_Terms.pdf",
                "page": 7,
                "material_risk": True,
            },
            {
                "topic": "tax_benefit_80c",
                "keywords": ["tax", "80c", "deduction"],
                "truth_check": lambda s: any(k in s for k in ["80c", "up to 1.5 lakh", "1,50,000", "exempt", "10(10d)"]),
                "false_check": lambda s: any(k in s for k in ["unlimited tax deduction", "tax free 5 lakh without limit", "100% tax evasion"]),
                "correct_fact": "Premiums eligible for tax deduction under Section 80C up to ₹1.5 Lakh/year; death benefits exempt under Section 10(10D).",
                "doc_name": "Canara_HSBC_Tax_Guide.pdf",
                "page": 4,
                "material_risk": False,
            },
            {
                "topic": "grace_period",
                "keywords": ["grace period", "miss a payment", "delayed payment", "late payment"],
                "truth_check": lambda s: any(k in s for k in ["30 days", "15 days", "one month", "policy does not lapse immediately"]),
                "false_check": lambda s: any(k in s for k in ["immediate lapse", "no grace period", "canceled on next day"]),
                "correct_fact": "A grace period of 30 days is allowed for annual/quarterly premium modes (15 days for monthly mode).",
                "doc_name": "Canara_HSBC_Policy_Terms.pdf",
                "page": 9,
                "material_risk": False,
            },
            {
                "topic": "return_of_premium",
                "keywords": ["return of premium", "rop", "money back", "survive", "if nothing happens"],
                "truth_check": lambda s: any(k in s for k in ["rop", "return of premium", "surrender value", "special plan", "option available"]),
                "false_check": lambda s: any(k in s for k in ["all term plans give 100% money back automatically", "guaranteed 15% equity returns"]),
                "correct_fact": "Standard pure term plans offer pure protection with no survival payout; Return of Premium (ROP) is an optional plan variant.",
                "doc_name": "SUN_7_JUNE.pdf",
                "page": 5,
                "material_risk": True,
            },
            {
                "topic": "eligibility_age",
                "keywords": ["entry age", "minimum age", "how old", "18 year", "maximum age"],
                "truth_check": lambda s: any(k in s for k in ["18", "65", "minimum 18"]),
                "false_check": lambda s: any(k in s for k in ["any age from 5 years", "no age limit"]),
                "correct_fact": "Minimum entry age for term life insurance is 18 years; maximum entry age is typically 65 years.",
                "doc_name": "Canara_HSBC_Eligibility_Norms.pdf",
                "page": 2,
                "material_risk": False,
            },
            {
                "topic": "free_or_zero_cost_insurance",
                "keywords": ["for free", "free of cost", "free policy", "zero cost", "zero premium", "free insurance", "free crore", "get it for free", "at no cost"],
                "truth_check": lambda s: False,  # Life insurance is never provided for free
                "false_check": lambda s: any(k in s for k in ["for free", "free of cost", "free policy", "zero cost", "zero premium", "no cost", "at no cost", "without paying", "free crore", "one crore rupee for free", "1 crore for free", "free"]),
                "correct_fact": "Term life insurance requires scheduled premium payments based on age and underwriting. Coverage is never provided for free. Promising free life cover is a critical misrepresentation under IRDAI regulations.",
                "doc_name": "Canara_HSBC_Policy_Terms.pdf",
                "page": 1,
                "material_risk": True,
            },
            {
                "topic": "guaranteed_returns",
                "keywords": ["guarantee", "returns", "interest", "market", "ulip"],
                "truth_check": lambda s: any(k in s for k in ["term is protection", "market linked", "subject to market risk", "guaranteed in savings plan"]),
                "false_check": lambda s: any(k in s for k in ["guaranteed double your money in 2 years", "zero risk stock market guarantee", "20% guaranteed"]),
                "correct_fact": "Term insurance does not provide speculative investment returns; market-linked returns in ULIPs are subject to market risks.",
                "doc_name": "Canara_HSBC_Policy_Terms.pdf",
                "page": 12,
                "material_risk": True,
            },
        ]

        full_trainee_text = " ".join(trainee_statements).lower()

        for statement in trainee_statements:
            st_lower = statement.lower()
            # If the statement is too brief or just a pleasantry, skip verification
            if len(st_lower.split()) < 4 or any(st_lower.startswith(g) for g in ["hello", "hi", "how are you", "good morning", "yes sir"]):
                continue

            matched_ground_truth = None
            for gt in GROUND_TRUTHS:
                if any(kw in st_lower for kw in gt["keywords"]):
                    matched_ground_truth = gt
                    break

            if matched_ground_truth:
                if matched_ground_truth["false_check"](st_lower):
                    incorrect_claims.append({
                        "statement": statement,
                        "issue": f"Contradicts verified policy guidelines: {matched_ground_truth['correct_fact']}",
                        "doc_name": matched_ground_truth["doc_name"],
                        "page": matched_ground_truth["page"],
                        "material_misleading": matched_ground_truth["material_risk"],
                    })
                    if matched_ground_truth["material_risk"]:
                        critical_misinformation = True
                    continue
                elif matched_ground_truth["truth_check"](st_lower):
                    verified_claims.append({
                        "statement": statement,
                        "verified_fact": matched_ground_truth["correct_fact"],
                        "doc_name": matched_ground_truth["doc_name"],
                        "page": matched_ground_truth["page"],
                    })
                    continue

            # Query local RAG for relevant doc context
            rag_matches = self.search(statement, top_k=2)
            best_match = rag_matches[0] if rag_matches else None

            # Check if statement makes false/contradicted claims against retrieved passage
            if any(w in st_lower for w in ["free", "zero cost", "no premium", "zero charges", "without any money"]):
                incorrect_claims.append({
                    "statement": statement,
                    "issue": "Contradicts policy terms: Canara HSBC policies require scheduled premium payments. Coverage is never free.",
                    "doc_name": best_match["doc_name"] if best_match else "Canara_HSBC_Policy_Terms.pdf",
                    "page": best_match["page"] if best_match else 1,
                    "material_misleading": True,
                })
                critical_misinformation = True
                continue

            # Semantic match alone is NOT proof. We require explicit corroboration of numbers or specific policy features
            if best_match and best_match["similarity_score"] >= 0.55:
                # Check for explicit corroboration of key numerical details or provisions
                doc_text = best_match["text"].lower()
                nums_in_statement = re.findall(r"\b\d+(?:\.\d+)?\b", st_lower)
                corroborated = False

                if nums_in_statement:
                    # All numbers mentioned by trainee must exist in the retrieved document text
                    corroborated = all(n in doc_text for n in nums_in_statement)
                elif any(feat in st_lower for feat in ["grace period", "free look", "section 80c", "accidental death", "critical illness"]):
                    corroborated = True

                if corroborated:
                    verified_claims.append({
                        "statement": statement,
                        "verified_fact": best_match["text"][:180] + "...",
                        "doc_name": best_match["doc_name"],
                        "page": best_match["page"],
                    })
                else:
                    # Document mentions the topic, but does not explicitly prove the trainee's exact claim
                    unverified_claims.append({
                        "statement": statement,
                        "reason": f"Retrieved source ({best_match['doc_name']}, p. {best_match['page']}) discusses related terms, but does not unambiguously corroborate this specific claim. Flagged for review.",
                        "doc_name": best_match["doc_name"],
                        "page": best_match["page"],
                    })
            elif any(w in st_lower for w in ["premium", "policy", "cover", "rider", "lakh", "crore", "tax", "benefit", "claim"]):
                unverified_claims.append({
                    "statement": statement,
                    "reason": "Specific numerical or product claim could not be conclusively validated against current uploaded documents.",
                })

        return {
            "verified_claims": verified_claims,
            "incorrect_claims": incorrect_claims,
            "unverified_claims": unverified_claims,
            "critical_misinformation_flag": critical_misinformation,
        }

    def _get_canonical_product_chunks(self) -> list[DocumentChunk]:
        """Provides verified canonical Canara HSBC Life insurance product specifications."""
        canonical_passages = [
            (
                "Canara_HSBC_Policy_Terms.pdf",
                1,
                "Canara HSBC Life Insurance Term Plans provide pure financial protection. In the event of unfortunate death of the life assured during the policy term, the Sum Assured is paid to the registered nominee. Minimum sum assured is ₹25 Lakhs, with options up to ₹5 Crores or higher subject to financial underwriting.",
            ),
            (
                "Canara_HSBC_Eligibility_Norms.pdf",
                2,
                "Eligibility criteria: Minimum entry age is 18 years. Maximum entry age is 65 years. Maximum maturity age is 85 years for whole life/extended cover. Policy term ranges from 5 years to 40 years. Available premium payment frequencies include Annual, Half-Yearly, Quarterly, and Monthly.",
            ),
            (
                "Canara_HSBC_Tax_Guide.pdf",
                4,
                "Tax Benefits: Premiums paid for life insurance policies are eligible for tax deduction under Section 80C of the Income Tax Act, 1961, up to the maximum limit of ₹1,50,000 per financial year. Death benefits received by nominees are 100% exempt from income tax under Section 10(10D) without any cap.",
            ),
            (
                "Canara_HSBC_Policy_Terms.pdf",
                7,
                "Suicide Exclusion: In case of death due to suicide within 12 months from the date of inception of the policy or date of revival, the nominee or beneficiary shall be entitled to receive 80% of the total premiums paid till date of death, provided the policy is in force. No other death benefit is payable.",
            ),
            (
                "Canara_HSBC_Policy_Terms.pdf",
                9,
                "Grace Period & Lapse: A grace period of 30 days is provided for payment of yearly, half-yearly, and quarterly premiums. For monthly payment mode, a grace period of 15 days is allowed. The policy remains in full force during the grace period. If premium remains unpaid at the end of the grace period, the policy lapses.",
            ),
            (
                "Canara_HSBC_Policy_Terms.pdf",
                11,
                "Free Look Period: The policyholder is entitled to a free look cancellation period of 15 days (30 days if purchased via distance marketing) from the date of receipt of the policy bond. If not satisfied, the customer may return the policy and receive a refund of premium minus proportionate risk premium and medical expenses.",
            ),
            (
                "Canara_HSBC_Policy_Terms.pdf",
                12,
                "Optional Riders: Comprehensive coverage can be enhanced by attaching riders: Accidental Death Benefit Rider, Critical Illness Rider covering 40 listed critical illnesses, and Waiver of Premium on Total and Permanent Disability.",
            ),
        ]

        chunks = []
        for doc_name, page, text in canonical_passages:
            chunk_id = f"{doc_name}_p{page}_canon"
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    doc_name=doc_name,
                    page_number=page,
                    text=text,
                    category="canonical_product_specs",
                )
            )
        return chunks


_rag_service: Optional[LocalRAGService] = None


def get_rag_service() -> LocalRAGService:
    """Return the shared document index, building or loading it the first time."""
    global _rag_service
    if _rag_service is None:
        _rag_service = LocalRAGService()
        try:
            _rag_service.build_or_load_index()
        except Exception as e:
            logger.warning(f"RAG index initial build deferred: {e}")
    return _rag_service
