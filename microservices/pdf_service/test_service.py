"""pdf-service verification suite.

Runs on temporary storage (upload folder and database), so the real uploads/ and the
service's own database are never written. Uses the sample brochure in the project root.

    python -m pytest microservices/pdf_service/test_service.py
"""
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
TMP = Path(tempfile.mkdtemp(prefix="pdf_service_test_"))
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import io  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

import numpy as np  # noqa: E402
from pypdf import PdfReader, PdfWriter  # noqa: E402

from microservices.common.service_auth import internal_headers  # noqa: E402
from microservices.grounding.retrieval import rank_chunks  # noqa: E402
from microservices.pdf_service import retriever, storage  # noqa: E402
from microservices.pdf_service.chunker import _heading, _is_noise, is_brand  # noqa: E402
from microservices.pdf_service.config import settings  # noqa: E402
from microservices.pdf_service.extractor import clean_extracted_text, document_title  # noqa: E402
from microservices.pdf_service.main import app  # noqa: E402

SAMPLE = PROJECT_ROOT / "SUN_7_JUNE.pdf"
BROCHURE = PROJECT_ROOT / "uploads" / "promise4future-product-brochure-1.pdf"  # a real brochure, if still on disk


# ── Stand-in models: tiny, deterministic, and they know a few synonyms keyword search cannot ──
CONCEPTS = {"discontinue": "lapse", "discontinues": "lapse", "lapse": "lapse", "lapses": "lapse", "unpaid": "lapse",
            "nominee": "death", "death": "death", "dies": "death", "grace": "grace"}
AXES = ["lapse", "death", "grace"]


class FakeEmbedder:
    """A tiny stand-in for the embedding model: one axis per concept word."""
    name, dim, device = "fake-embedder", 8, "cpu"

    def _vector(self, text: str) -> np.ndarray:
        """Vector for a text, counting its concept words."""
        v = np.full(self.dim, 0.01, dtype=np.float32)
        for word in re.findall(r"[a-z]+", text.lower()):
            if word in CONCEPTS:
                v[AXES.index(CONCEPTS[word])] += 1.0
        return v / np.linalg.norm(v)

    def embed_documents(self, texts):
        """Vectors for several texts."""
        return np.stack([self._vector(t) for t in texts])

    def embed_query(self, text):
        """Vector for a query."""
        return self._vector(text)


class FakeReranker:
    """A stand-in reranker that counts calls and scores shared concepts."""
    name, device = "fake-reranker", "cpu"
    calls = 0

    def score(self, query, passages):
        """Score passages by how many of the query's concepts they mention."""
        FakeReranker.calls += 1
        wanted = {CONCEPTS[w] for w in re.findall(r"[a-z]+", query.lower()) if w in CONCEPTS}
        return [float(sum(CONCEPTS.get(w) in wanted for w in re.findall(r"[a-z]+", p.lower()))) for p in passages]


POLICY_TEXT = (b"GRACE PERIOD\nA grace period of 30 days is allowed for annual premiums.\n\n"
               b"POLICY LAPSE\nIf a premium remains unpaid after the grace period, the policy lapses and cover stops.\n\n"
               b"DEATH BENEFIT\nThe nominee receives the sum assured on the death of the life assured.\n")


@pytest.fixture(scope="module")
def ctx():
    # a non-default upload folder on purpose: BUG-19 broke serving files from one
    """Start pdf-service on temporary storage with the fake models, and upload sample documents."""
    settings.upload_dir = TMP / "elsewhere" / "pdf_uploads"
    settings.upload_dir.mkdir(parents=True)
    storage.DB_FILE = TMP / "pdf_service.db"
    storage.init_db()
    settings.preload_models = False
    retriever.backends.set(FakeEmbedder(), FakeReranker())
    client = TestClient(app, headers=internal_headers())
    pdf_bytes = SAMPLE.read_bytes()
    res = client.post("/documents/upload", files={"file": ("SUN_7_JUNE.pdf", pdf_bytes, "application/pdf")},
                      data={"content_name": "Canara HSBC Promise2Protect", "category": "Product Training",
                            "channel": "HSBC", "product_type": "Term Insurance"})
    assert res.status_code == 201, res.text
    policy = client.post("/documents/upload", files={"file": ("policy.txt", POLICY_TEXT, "text/plain")},
                         data={"content_name": "Sample Policy"})
    assert policy.status_code == 201, policy.text
    yield {"c": client, "doc": res.json(), "bytes": pdf_bytes, "policy": policy.json()["document_id"]}
    retriever.backends.reset()
    shutil.rmtree(TMP, ignore_errors=True)


def test_health(ctx):
    """The health check answers."""
    assert ctx["c"].get("/health").status_code == 200


def test_upload_is_extracted_and_chunked(ctx):
    """An upload is extracted into pages and chunks and saved in the upload folder."""
    doc = ctx["doc"]
    assert doc["page_count"] > 0 and doc["chunk_count"] > 0
    assert list(settings.upload_dir.iterdir()), "the upload lands in the configured folder"


def test_listing_and_metadata(ctx):
    """Documents are listed and their metadata returned; unknown ids get 404."""
    c, doc_id = ctx["c"], ctx["doc"]["document_id"]
    assert any(d["document_id"] == doc_id for d in c.get("/documents").json())
    meta = c.get(f"/documents/{doc_id}")
    assert meta.status_code == 200 and meta.json()["title"]
    assert c.get("/documents/nope").status_code == 404


def test_file_is_served_from_a_non_default_upload_dir(ctx):
    """BUG-19: files were saved to UPLOAD_DIR but served from <project>/uploads."""
    unique = f"Grace period note {uuid.uuid4()}. The grace period is 30 days for annual premiums. ".encode() * 5
    up = ctx["c"].post("/documents/upload", files={"file": ("note.txt", unique, "text/plain")},
                       data={"content_name": "Unique note", "channel": "HSBC"})
    assert up.status_code == 201, up.text
    res = ctx["c"].get(f"/documents/{up.json()['document_id']}/file")
    assert res.status_code == 200 and res.content == unique
    pdf = ctx["c"].get(f"/documents/{ctx['doc']['document_id']}/file")
    assert pdf.status_code == 200 and pdf.content == ctx["bytes"]


def test_records_with_either_separator_resolve(ctx):
    r"""Stored paths with / or \ both find the file."""
    name = next(settings.upload_dir.iterdir()).name
    assert storage.resolve_file(f"uploads/{name}") == settings.upload_dir / name
    assert storage.resolve_file(f"uploads\\{name}") == settings.upload_dir / name
    assert storage.resolve_file("SUN_7_JUNE.pdf") == PROJECT_ROOT / "SUN_7_JUNE.pdf"  # anything else: project-relative


def test_chunks_and_search(ctx):
    """Chunks can be read and searched."""
    c, doc_id = ctx["c"], ctx["doc"]["document_id"]
    chunks = c.get(f"/documents/{doc_id}/chunks", params={"limit": 5}).json()
    assert chunks and all(ch["content"] and ch["page_number"] for ch in chunks)
    found = c.get(f"/documents/{doc_id}/search", params={"q": "benefit", "limit": 3})
    assert found.status_code == 200 and found.json()["total_matched"] >= 1


# ── Parsing: tables, sections, outline, clean text, honest metadata ──────────
def test_tables_are_chunks_of_their_own(ctx):
    """Each table becomes its own Markdown chunk."""
    c, doc_id = ctx["c"], ctx["doc"]["document_id"]
    chunks = c.get(f"/documents/{doc_id}/chunks", params={"limit": 500}).json()
    tables = [ch for ch in chunks if ch["kind"] == "table"]
    assert tables, "SUN_7_JUNE has description tables"
    assert all(ch["content"].startswith("Table on page") and "| --- |" in ch["content"] for ch in tables)
    structure = c.get(f"/documents/{doc_id}/structure").json()
    assert structure["tables"] and all(len(t["rows"]) >= 2 and len(t["rows"][0]) >= 2 for t in structure["tables"])
    assert any(t["section_path"] for t in structure["tables"]), "tables know the section they sit in"


def test_chunks_follow_the_documents_sections(ctx):
    """Chunks carry their section path and never span two sections."""
    c, doc_id = ctx["c"], ctx["doc"]["document_id"]
    chunks = c.get(f"/documents/{doc_id}/chunks", params={"limit": 500}).json()
    epic3 = [ch for ch in chunks if ch["section_path"] and ch["section_path"][0].startswith("EPIC 3")]
    assert epic3 and all(ch["section_heading"] == ch["section_path"][-1] for ch in epic3)
    # a heading always opens a chunk: no chunk carries text from two EPICs
    assert not any(ch["content"].count("EPIC") > 1 and "Table on page" not in ch["content"] for ch in chunks)
    sections = c.get(f"/documents/{doc_id}").json()["sections"]
    assert "EPIC 1: Employee Hierarchy Management" in sections
    assert not any(_is_noise(s) for s in sections)


def test_structure_has_every_page_in_order(ctx):
    """The structure lists every page in order, and its images are served."""
    c, doc = ctx["c"], ctx["doc"]
    structure = c.get(f"/documents/{doc['document_id']}/structure").json()
    assert [p["page_number"] for p in structure["pages"]] == list(range(1, doc["page_count"] + 1))
    assert structure["outline_source"] == "headings" and structure["sections"]
    for image in structure["images"][:2]:
        got = c.get(image["url"])
        assert got.status_code == 200 and got.headers["content-type"].startswith("image/")
    assert c.get(f"/documents/{doc['document_id']}/images/..%2Fpdf_service.db").status_code == 404
    assert c.get("/documents/nope/structure").status_code == 404


def test_pdf_bookmarks_become_the_outline(ctx):
    """PDF bookmarks are used as the outline when present."""
    writer = PdfWriter()
    for page in PdfReader(str(SAMPLE)).pages[:5]:
        writer.add_page(page)
    overview = writer.add_outline_item("Platform Overview", 0)
    writer.add_outline_item("Role Based Access", 1, parent=overview)
    writer.add_outline_item("People and Hierarchy", 3)
    buffer = io.BytesIO()
    writer.write(buffer)
    up = ctx["c"].post("/documents/upload", files={"file": ("bookmarked.pdf", buffer.getvalue(), "application/pdf")})
    assert up.status_code == 201, up.text
    doc_id = up.json()["document_id"]
    structure = ctx["c"].get(f"/documents/{doc_id}/structure").json()
    assert structure["outline_source"] == "bookmarks"
    assert [(o["title"], o["level"], o["page_number"]) for o in structure["outline"]] == [
        ("Platform Overview", 1, 1), ("Role Based Access", 2, 2), ("People and Hierarchy", 1, 4)]
    assert structure["sections"] == ["Platform Overview", "People and Hierarchy"]
    chunks = ctx["c"].get(f"/documents/{doc_id}/chunks", params={"limit": 500}).json()
    assert {tuple(ch["section_path"]) for ch in chunks if ch["page_number"] == 2} == {("Platform Overview", "Role Based Access")}
    assert {tuple(ch["section_path"]) for ch in chunks if ch["page_number"] == 4} == {("People and Hierarchy",)}


def test_text_cleanup_and_heading_noise():
    """Broken glyphs are fixed and codes or brand lines are not taken as headings."""
    assert clean_extracted_text("bene/f_its and With-Pro/f_it") == "benefits and With-Profit"
    assert clean_extracted_text("/one.numeratorBonus are not guaranteed") == "Bonus are not guaranteed"
    assert clean_extracted_text(" Life cover\niconhere") == "• Life cover\nicon here"
    assert _heading("UIN: 136N119V01 BRONJPRO4FCHLJUL25 ENG") is None
    assert _heading("GIVE GET") is None
    assert _heading("KEY BENEFITS") == "Key Benefits" and _heading("RIDERS") == "Riders"
    assert is_brand("Canara Hsbc Life Insurance", "canara hsbc life insurance promise4future")
    assert not is_brand("Key Benefits", "canara hsbc life insurance promise4future")


def test_title_and_metadata_come_from_the_document(ctx):
    """The title comes from the document, and nothing else is made up."""
    pages = [{"page_number": 1, "text": "COVER\nCanara HSBC Life Insurance Promise4Future is a savings plan for families."}]
    assert document_title("brochure.pdf", pages) == "Canara HSBC Life Insurance Promise4Future"
    assert document_title("brochure.pdf", pages, custom_name="Admin Name") == "Admin Name"
    assert document_title("my_plan-brochure.pdf", [{"page_number": 1, "text": "nothing here"}]) == "My Plan Brochure"
    meta = ctx["c"].get(f"/documents/{ctx['policy']}").json()
    assert meta["target_customer"] is None and meta["suitability_rules"] == [], "nothing is made up"
    assert meta["sections"] == ["Grace Period", "Policy Lapse", "Death Benefit"]


# ── Retrieval: hybrid search, keyword fallback, re-indexing ──────────────────
def test_upload_builds_the_embedding_index(ctx):
    """Uploading builds the document's embedding index."""
    meta = ctx["c"].get(f"/documents/{ctx['policy']}").json()
    assert meta["index_status"] == "ready" and meta["index_model"] == "fake-embedder"


def test_hybrid_search_finds_what_keywords_miss(ctx):
    """Hybrid search finds a passage that shares no words with the question."""
    c, doc_id = ctx["c"], ctx["policy"]
    question = "what if the customer discontinues"
    keyword = c.get(f"/documents/{doc_id}/search", params={"q": question, "mode": "keyword"}).json()
    assert keyword["mode"] == "keyword" and keyword["total_matched"] == 0, "no word of the question is in the policy"
    before = FakeReranker.calls
    hybrid = c.get(f"/documents/{doc_id}/search", params={"q": question, "limit": 2}).json()
    assert hybrid["mode"] == "hybrid" and FakeReranker.calls == before + 1
    top = hybrid["results"][0]
    assert top["section_path"] == ["Policy Lapse"] and "lapses" in top["content"] and "score" in top
    dense = c.get(f"/documents/{doc_id}/search", params={"q": "who gets paid if the insured dies", "mode": "dense"}).json()
    assert dense["mode"] == "dense" and dense["results"][0]["section_path"] == ["Death Benefit"]


def test_search_falls_back_to_keywords_without_an_embedder(ctx):
    """Without an embedder, search and reindex still work by keyword."""
    c, doc_id = ctx["c"], ctx["policy"]
    retriever.backends.set(None, None)
    try:
        assert c.get("/health").json()["retrieval"]["mode"] == "keyword-only"
        found = c.get(f"/documents/{doc_id}/search", params={"q": "grace period premiums"}).json()
        assert found["mode"] == "keyword" and found["results"][0]["section_path"] == ["Grace Period"]
        done = c.post("/admin/reindex", json={"document_ids": [doc_id], "reparse": False}).json()
        assert done["reindexed"][0]["status"] == "keyword-only"
        assert c.get(f"/documents/{doc_id}").json()["index_status"] == "keyword-only"
    finally:
        retriever.backends.set(FakeEmbedder(), FakeReranker())


def test_reindex_parses_again_and_embeds(ctx):
    """Reindexing parses the file again and rebuilds the vectors."""
    c, doc_id = ctx["c"], ctx["policy"]
    done = c.post("/admin/reindex", json={"document_ids": [doc_id]}).json()
    assert done["reindexed"] == [{"document_id": doc_id, "status": "ready", "chunks": 3, "model": "fake-embedder"}]
    meta = c.get(f"/documents/{doc_id}").json()
    assert meta["title"] == "Sample Policy" and meta["index_status"] == "ready"
    assert c.get(f"/documents/{doc_id}/search", params={"q": "nominee"}).json()["mode"] == "hybrid"


def test_delete_removes_vectors_and_structure(ctx):
    """Deleting a document removes its vectors and structure."""
    c = ctx["c"]
    up = c.post("/documents/upload", files={"file": ("gone.txt", b"SHORT NOTE\nThe nominee is paid on death.\n" * 3, "text/plain")})
    doc_id = up.json()["document_id"]
    assert storage.DocumentStorage.get_vectors(doc_id, "fake-embedder")
    assert c.delete(f"/documents/{doc_id}").status_code == 200
    assert not storage.DocumentStorage.get_vectors(doc_id, "fake-embedder")
    assert storage.DocumentStorage.get_structure(doc_id) is None


# ── The real models against the old keyword ranking (set PDF_REAL_MODELS=1; needs the models downloaded) ──
# question -> a phrase the right chunk's section path contains
EVAL = {
    SAMPLE: [
        ("how are employees added and organised under their managers", "EPIC 1"),
        ("where does the admin upload brochures and training material", "EPIC 2"),
        ("how long does a learner get to finish a test", "EPIC 3"),
        ("enriching customer records before handing them to the sales team", "EPIC 4"),
        ("dashboards that show how each team is performing", "EPIC 5"),
        ("the first time a new salesperson signs in", "EPIC1"),
        ("the screen is locked while they answer questions", "EPIC3"),
        ("rehearsing a conversation with a prospect", "EPIC4"),
    ],
    BROCHURE: [
        ("what happens if I stop paying my premiums", "Non-Payment"),
        ("what does my family get if I die during the term", "Benefit"),
        ("can I get my policy back after it has lapsed", "Revival"),
        ("how much money do I get if I cancel the policy early", "Surrender"),
        ("how old do I have to be to buy this plan", "Plan At A Glance"),
        ("example of returns for a 40 year old", "Case Study"),
    ],
}


@pytest.mark.skipif(os.environ.get("PDF_REAL_MODELS") != "1", reason="set PDF_REAL_MODELS=1 to load the real models")
def test_real_models_beat_the_old_keyword_ranking(ctx):
    """With the real models, search finds more right answers than the old keyword ranking."""
    c = ctx["c"]
    retriever.backends.reset()
    settings.embedding_model, settings.reranker_model = "Qwen/Qwen3-Embedding-0.6B", "BAAI/bge-reranker-v2-m3"
    try:
        hits = {"old": 0, "new": 0}
        total = 0
        for path, cases in EVAL.items():
            if not path.exists():
                continue
            up = c.post("/documents/upload", files={"file": (path.name, path.read_bytes(), "application/pdf")})
            doc_id = up.json()["document_id"]
            chunks = c.get(f"/documents/{doc_id}/chunks", params={"limit": 500}).json()
            for question, expected in cases:
                total += 1
                old = [ch for _, ch in rank_chunks(chunks, question)[:5]]
                new = c.get(f"/documents/{doc_id}/search", params={"q": question, "limit": 5}).json()
                assert new["mode"] == "hybrid"
                hits["old"] += any(expected in " > ".join(ch["section_path"]) for ch in old)
                hits["new"] += any(expected in " > ".join(ch["section_path"]) for ch in new["results"])
        print(f"\nrecall@5 over {total} questions: old keyword {hits['old']}/{total}, hybrid+rerank {hits['new']}/{total}")
        assert hits["new"] > hits["old"]
    finally:
        retriever.backends.set(FakeEmbedder(), FakeReranker())


def test_only_the_gateway_may_call(ctx):
    """SEC-13: this service used to answer anyone on the machine, with CORS open to every origin."""
    bare = TestClient(app)
    assert bare.get("/health").status_code == 200
    assert bare.get("/documents").status_code == 401
    assert bare.get("/documents", headers={"X-Internal-Token": "guess"}).status_code == 401
    assert "access-control-allow-origin" not in bare.get("/health", headers={"Origin": "https://evil.example"}).headers
