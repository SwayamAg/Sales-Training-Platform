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

from microservices.common.service_auth import internal_headers  # noqa: E402
from microservices.pdf_service import storage  # noqa: E402
from microservices.pdf_service.config import settings  # noqa: E402
from microservices.pdf_service.main import app  # noqa: E402

SAMPLE = PROJECT_ROOT / "SUN_7_JUNE.pdf"


@pytest.fixture(scope="module")
def ctx():
    # a non-default upload folder on purpose: BUG-19 broke serving files from one
    settings.upload_dir = TMP / "elsewhere" / "pdf_uploads"
    settings.upload_dir.mkdir(parents=True)
    storage.DB_FILE = TMP / "pdf_service.db"
    storage.init_db()
    client = TestClient(app, headers=internal_headers())
    pdf_bytes = SAMPLE.read_bytes()
    res = client.post("/documents/upload", files={"file": ("SUN_7_JUNE.pdf", pdf_bytes, "application/pdf")},
                      data={"content_name": "Canara HSBC Promise2Protect", "category": "Product Training",
                            "channel": "HSBC", "product_type": "Term Insurance"})
    assert res.status_code == 201, res.text
    yield {"c": client, "doc": res.json(), "bytes": pdf_bytes}
    shutil.rmtree(TMP, ignore_errors=True)


def test_health(ctx):
    assert ctx["c"].get("/health").status_code == 200


def test_upload_is_extracted_and_chunked(ctx):
    doc = ctx["doc"]
    assert doc["page_count"] > 0 and doc["chunk_count"] > 0
    assert list(settings.upload_dir.iterdir()), "the upload lands in the configured folder"


def test_listing_and_metadata(ctx):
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
    name = next(settings.upload_dir.iterdir()).name
    assert storage.resolve_file(f"uploads/{name}") == settings.upload_dir / name
    assert storage.resolve_file(f"uploads\\{name}") == settings.upload_dir / name
    assert storage.resolve_file("SUN_7_JUNE.pdf") == PROJECT_ROOT / "SUN_7_JUNE.pdf"  # anything else: project-relative


def test_chunks_and_search(ctx):
    c, doc_id = ctx["c"], ctx["doc"]["document_id"]
    chunks = c.get(f"/documents/{doc_id}/chunks", params={"limit": 5}).json()
    assert chunks and all(ch["content"] and ch["page_number"] for ch in chunks)
    found = c.get(f"/documents/{doc_id}/search", params={"q": "benefit", "limit": 3})
    assert found.status_code == 200 and found.json()["total_matched"] >= 1


def test_only_the_gateway_may_call(ctx):
    """SEC-13: this service used to answer anyone on the machine, with CORS open to every origin."""
    bare = TestClient(app)
    assert bare.get("/health").status_code == 200
    assert bare.get("/documents").status_code == 401
    assert bare.get("/documents", headers={"X-Internal-Token": "guess"}).status_code == 401
    assert "access-control-allow-origin" not in bare.get("/health", headers={"Origin": "https://evil.example"}).headers
