"""Parse pdf-service's stored documents again and build their embedding index.

Documents uploaded before the section-aware chunker, tables, outline and hybrid search
have old-style chunks, no structure and no vectors. This re-runs ingestion on each stored
file (keeping its title, channel and category) and embeds the new chunks.

A dry run by default; nothing changes without --apply. With --apply, pdf_service.db is first
copied to pdf_service.db.bak-<timestamp> (SQLite backup API, so a running pdf-service is fine).
Questions that cite an old chunk id keep their page number and quote; only the id goes stale.

    python scripts/reindex_pdf_documents.py            # what would be re-indexed
    python scripts/reindex_pdf_documents.py --apply
    python scripts/reindex_pdf_documents.py --apply --no-embed   # parse only (no model load)
"""
import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    """Report the documents to re-index; with --apply, back up and re-index them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="re-index (after a backup); without it, only report")
    parser.add_argument("--no-embed", action="store_true", help="parse again but do not load the embedding model")
    parser.add_argument("document_ids", nargs="*", help="only these documents (default: all)")
    args = parser.parse_args()

    from microservices.pdf_service import storage
    from microservices.pdf_service.config import settings
    from microservices.pdf_service.main import reindex
    from microservices.pdf_service.schemas import ReindexRequest

    docs = storage.DocumentStorage.list_documents()
    if args.document_ids:
        docs = [d for d in docs if d["document_id"] in args.document_ids]
    for d in docs:
        on_disk = storage.resolve_file(d["relative_path"]).exists()
        print(f"{d['document_id']}  {d['filename']:<45} chunks={d['chunk_count']:<4} index={d.get('index_status') or 'none':<12}"
              f"{'' if on_disk else '  FILE MISSING (skipped)'}")
    if not args.apply:
        print(f"\nDry run: {len(docs)} document(s). Add --apply to re-index"
              f"{' (embedding with ' + settings.embedding_model + ')' if settings.embedding_model and not args.no_embed else ''}.")
        return 0

    backup = storage.DB_FILE.with_name(f"{storage.DB_FILE.name}.bak-{datetime.now():%Y%m%d-%H%M%S}")
    with sqlite3.connect(str(storage.DB_FILE)) as src, sqlite3.connect(str(backup)) as dst:
        src.backup(dst)
    print(f"\nBacked up to {backup}")

    report = reindex(ReindexRequest(document_ids=[d["document_id"] for d in docs], embed=not args.no_embed))
    for outcome in report.reindexed:
        print(f"  {outcome}")
    for missing in report.missing_files:
        print(f"  {missing}: file missing, left as it was")
    print(f"Retrieval: {report.retrieval['mode']} ({report.retrieval['embedding_model']}, "
          f"device {report.retrieval['device']}){'; errors: ' + str(report.retrieval['errors']) if report.retrieval['errors'] else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
