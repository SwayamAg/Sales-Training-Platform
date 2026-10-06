import sys
from pathlib import Path
from fastapi.testclient import TestClient

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from microservices.pdf_service.main import app

client = TestClient(app)

def run_tests():
    print("=" * 60)
    print("RUNNING PDF-SERVICE VERIFICATION SUITE")
    print("=" * 60)

    # 1. Health check
    res = client.get("/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    health_data = res.json()
    print(f"[PASS] 1. /health -> {health_data}")

    # 2. Upload document
    pdf_path = PROJECT_ROOT / "SUN_7_JUNE.pdf"
    assert pdf_path.exists(), f"Sample PDF not found at {pdf_path}"

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    files = {"file": ("SUN_7_JUNE.pdf", pdf_bytes, "application/pdf")}
    data = {
        "content_name": "Canara HSBC Promise2Protect",
        "category": "Product Training",
        "channel": "HSBC",
        "product_type": "Term Insurance"
    }

    res = client.post("/documents/upload", files=files, data=data)
    assert res.status_code == 201, f"Upload failed: {res.text}"
    upload_res = res.json()
    doc_id = upload_res["document_id"]
    print(f"[PASS] 2. /documents/upload -> ID: {doc_id}, Title: {upload_res['title']}, Pages: {upload_res['page_count']}, Chunks: {upload_res['chunk_count']}")

    # 3. List documents
    res = client.get("/documents")
    assert res.status_code == 200
    docs = res.json()
    assert any(d["document_id"] == doc_id for d in docs)
    print(f"[PASS] 3. /documents -> Total documents found: {len(docs)}")

    # 4. Get document metadata
    res = client.get(f"/documents/{doc_id}")
    assert res.status_code == 200
    doc_meta = res.json()
    print(f"[PASS] 4. /documents/{doc_id} -> Title: {doc_meta['title']}, Sections: {len(doc_meta['sections'])}, Rules: {len(doc_meta['suitability_rules'])}")

    # 5. Stream document file
    res = client.get(f"/documents/{doc_id}/file")
    assert res.status_code == 200
    assert len(res.content) == len(pdf_bytes), "Streamed file size does not match original"
    print(f"[PASS] 5. /documents/{doc_id}/file -> Streamed {len(res.content)} bytes correctly")

    # 6. Retrieve chunks
    res = client.get(f"/documents/{doc_id}/chunks?limit=5")
    assert res.status_code == 200
    chunks = res.json()
    assert len(chunks) > 0
    print(f"[PASS] 6. /documents/{doc_id}/chunks -> Sample chunk: P.{chunks[0]['page_number']} [{chunks[0]['section_heading']}]: {chunks[0]['content'][:80]}...")

    # 7. Search chunks
    res = client.get(f"/documents/{doc_id}/search?q=benefit&limit=3")
    assert res.status_code == 200
    search_data = res.json()
    print(f"[PASS] 7. /documents/{doc_id}/search?q=benefit -> Matched {search_data['total_matched']} chunks")

    print("\nALL PDF-SERVICE TESTS PASSED SUCCESSFULLY!")
    print("=" * 60)

if __name__ == "__main__":
    run_tests()
