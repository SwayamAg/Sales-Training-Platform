"""pdf-service's SQLite store (pdf_service.db): documents, chunks, structures and vectors."""
import os
import json
import shutil
import sqlite3
import hashlib
from pathlib import Path, PureWindowsPath
from typing import Optional, List, Dict, Any
from .config import settings

DB_FILE = settings.data_dir / "pdf_service.db"

def init_db():
    """documents: uploaded PDFs, keyed by a hex document_id (not the monolith's integer uploaded_files.id).
    chunks: the text split for search (kind "text" or "table"); chunk_vectors: their embeddings;
    document_structures (was structures): the whole document as JSON (pages, outline, tables, images). index_* columns: the embedding index's state.
    FUTURE: vectors are BLOBs scored in Python; pgvector or a vector store would scale past a few PDFs."""
    conn = sqlite3.connect(str(DB_FILE))
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            document_id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            relative_path TEXT NOT NULL,
            file_size_bytes INTEGER NOT NULL,
            page_count INTEGER NOT NULL,
            total_characters INTEGER NOT NULL,
            status TEXT NOT NULL,
            title TEXT,
            product_type TEXT,
            category TEXT,
            channel TEXT,
            summary TEXT,
            target_customer TEXT,
            suitability_rules TEXT,
            sections TEXT,
            chunk_count INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            page_number INTEGER NOT NULL,
            section_heading TEXT,
            content TEXT NOT NULL,
            token_count INTEGER NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents (document_id) ON DELETE CASCADE
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_chunks_page ON chunks(document_id, page_number)")
    # Whole-document view for agents that read everything: pages in order, outline, tables, images
    if cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'structures'").fetchone() and \
            not cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'document_structures'").fetchone():
        cur.execute("ALTER TABLE structures RENAME TO document_structures")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS document_structures (
            document_id TEXT PRIMARY KEY,
            body TEXT NOT NULL
        )
    """)
    # One embedding per chunk; model and dimension are kept so a model change is detected
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chunk_vectors (
            chunk_id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            model TEXT NOT NULL,
            dim INTEGER NOT NULL,
            vector BLOB NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_vectors_doc ON chunk_vectors(document_id)")
    # Columns added after the first release: databases made before them gain them here
    for table, column, decl in (("chunks", "section_path", "TEXT DEFAULT '[]'"),
                                ("chunks", "kind", "TEXT DEFAULT 'text'"),
                                ("documents", "index_status", "TEXT DEFAULT 'none'"),
                                ("documents", "index_model", "TEXT"),
                                ("documents", "index_error", "TEXT")):
        if column not in {row[1] for row in cur.execute(f"PRAGMA table_info({table})")}:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    conn.commit()
    conn.close()

# Initialize DB on module import
init_db()

def images_dir(document_id: str) -> Path:
    """Where a document's extracted pictures are kept (next to the database)."""
    return DB_FILE.parent / "images" / document_id


def resolve_file(relative_path: str) -> Path:
    """Where a stored document lives. Records say 'uploads/<name>' (either separator); the file is in
    settings.upload_dir, which may be configured elsewhere (BUG-19). Other paths stay project-relative."""
    in_upload_dir = settings.upload_dir / PureWindowsPath(relative_path).name
    return in_upload_dir if in_upload_dir.exists() else settings.project_root / relative_path


def _chunk(row: sqlite3.Row) -> Dict[str, Any]:
    """Turn a chunk row into a dict, parsing its section path."""
    chunk = dict(row)
    chunk["section_path"] = json.loads(chunk.get("section_path") or "[]")
    chunk["kind"] = chunk.get("kind") or "text"
    return chunk


class DocumentStorage:
    """Reads and writes documents, chunks, structures and embedding vectors."""
    @staticmethod
    def save_file_to_uploads(filename: str, content_bytes: bytes) -> tuple[str, Path, str]:
        """
        Saves file inside uploads/ with clean relative path and sha256 identifier.
        Returns: (document_id, absolute_path, relative_path)
        """
        content_hash = hashlib.sha256(content_bytes).hexdigest()[:12]
        stem = Path(filename).stem
        ext = Path(filename).suffix.lower()
        safe_name = f"{stem}_{content_hash}{ext}"
        
        target_path = settings.upload_dir / safe_name
        target_path.write_bytes(content_bytes)
        
        # Relative path relative to project root (e.g. 'uploads/filename.pdf')
        relative_path = str(Path("uploads") / safe_name)
        document_id = content_hash
        return document_id, target_path, relative_path

    @staticmethod
    def store_document_metadata(meta: Dict[str, Any], chunks: List[Dict[str, Any]],
                                structure: Optional[Dict[str, Any]] = None):
        """Save a document's metadata, replacing its chunks and structure."""
        conn = sqlite3.connect(str(DB_FILE))
        cur = conn.cursor()
        cur.execute("""
            INSERT OR REPLACE INTO documents (
                document_id, filename, relative_path, file_size_bytes, page_count,
                total_characters, status, title, product_type, category, channel,
                summary, target_customer, suitability_rules, sections, chunk_count, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            meta["document_id"],
            meta["filename"],
            meta["relative_path"],
            meta["file_size_bytes"],
            meta["page_count"],
            meta["total_characters"],
            meta["status"],
            meta["title"],
            meta.get("product_type", "Term Insurance"),
            meta.get("category", "Product Training"),
            meta.get("channel", "HSBC"),
            meta["summary"],
            meta["target_customer"],
            json.dumps(meta.get("suitability_rules", [])),
            json.dumps(meta.get("sections", [])),
            len(chunks),
            meta["created_at"]
        ))

        # Insert chunks
        cur.execute("DELETE FROM chunks WHERE document_id = ?", (meta["document_id"],))
        cur.execute("DELETE FROM chunk_vectors WHERE document_id = ?", (meta["document_id"],))  # stale with new chunks
        cur.execute("UPDATE documents SET index_status = 'none', index_model = NULL, index_error = NULL "
                    "WHERE document_id = ?", (meta["document_id"],))
        for c in chunks:
            cur.execute("""
                INSERT INTO chunks (
                    chunk_id, document_id, chunk_index, page_number,
                    section_heading, section_path, kind, content, token_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                c["chunk_id"],
                c["document_id"],
                c["chunk_index"],
                c["page_number"],
                c["section_heading"],
                json.dumps(c.get("section_path", [])),
                c.get("kind", "text"),
                c["content"],
                c["token_count"]
            ))
        if structure is not None:
            cur.execute("INSERT OR REPLACE INTO document_structures (document_id, body) VALUES (?, ?)",
                        (meta["document_id"], json.dumps(structure)))

        conn.commit()
        conn.close()

    @staticmethod
    def get_document(document_id: str) -> Optional[Dict[str, Any]]:
        """Return a document's metadata, or None."""
        conn = sqlite3.connect(str(DB_FILE))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone()
        conn.close()
        if not row:
            return None
        d = dict(row)
        d["suitability_rules"] = json.loads(d["suitability_rules"] or "[]")
        d["sections"] = json.loads(d["sections"] or "[]")
        return d

    @staticmethod
    def list_documents() -> List[Dict[str, Any]]:
        """List every document, newest first."""
        conn = sqlite3.connect(str(DB_FILE))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        rows = cur.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        conn.close()
        results = []
        for r in rows:
            d = dict(r)
            d["suitability_rules"] = json.loads(d["suitability_rules"] or "[]")
            d["sections"] = json.loads(d["sections"] or "[]")
            results.append(d)
        return results

    @staticmethod
    def get_chunks(document_id: str, limit: int = 100, page: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return a document's chunks in order, optionally from one page only."""
        conn = sqlite3.connect(str(DB_FILE))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        if page:
            rows = cur.execute("SELECT * FROM chunks WHERE document_id = ? AND page_number = ? ORDER BY chunk_index ASC LIMIT ?", (document_id, page, limit)).fetchall()
        else:
            rows = cur.execute("SELECT * FROM chunks WHERE document_id = ? ORDER BY chunk_index ASC LIMIT ?", (document_id, limit)).fetchall()
        conn.close()
        return [_chunk(r) for r in rows]

    @staticmethod
    def get_structure(document_id: str) -> Optional[Dict[str, Any]]:
        """Return a document's parsed structure (pages, tables, images, outline), or None."""
        conn = sqlite3.connect(str(DB_FILE))
        row = conn.execute("SELECT body FROM document_structures WHERE document_id = ?", (document_id,)).fetchone()
        conn.close()
        return json.loads(row[0]) if row else None

    @staticmethod
    def store_vectors(document_id: str, model: str, vectors: Dict[str, bytes], dim: int) -> None:
        """Replace a document's embedding vectors and mark its index ready."""
        conn = sqlite3.connect(str(DB_FILE))
        conn.execute("DELETE FROM chunk_vectors WHERE document_id = ?", (document_id,))
        conn.executemany("INSERT OR REPLACE INTO chunk_vectors (chunk_id, document_id, model, dim, vector) VALUES (?, ?, ?, ?, ?)",
                         [(cid, document_id, model, dim, blob) for cid, blob in vectors.items()])
        conn.execute("UPDATE documents SET index_status = 'ready', index_model = ?, index_error = NULL WHERE document_id = ?",
                     (model, document_id))
        conn.commit()
        conn.close()

    @staticmethod
    def get_vectors(document_id: str, model: str) -> Dict[str, bytes]:
        """Return a document's vectors for one model, by chunk id."""
        conn = sqlite3.connect(str(DB_FILE))
        rows = conn.execute("SELECT chunk_id, vector FROM chunk_vectors WHERE document_id = ? AND model = ?",
                            (document_id, model)).fetchall()
        conn.close()
        return dict(rows)

    @staticmethod
    def set_index_status(document_id: str, status: str, error: Optional[str] = None) -> None:
        """Set a document's index status and error."""
        conn = sqlite3.connect(str(DB_FILE))
        conn.execute("UPDATE documents SET index_status = ?, index_error = ? WHERE document_id = ?",
                     (status, error, document_id))
        conn.commit()
        conn.close()

    @staticmethod
    def delete_document(document_id: str) -> bool:
        """Delete a document, its file and everything stored for it. False if not found."""
        doc = DocumentStorage.get_document(document_id)
        if not doc:
            return False
        # Remove file from disk
        rel_path = doc.get("relative_path")
        if rel_path:
            full_path = resolve_file(rel_path)
            if full_path.exists():
                try:
                    full_path.unlink()
                except Exception:
                    pass
        shutil.rmtree(images_dir(document_id), ignore_errors=True)
        conn = sqlite3.connect(str(DB_FILE))
        cur = conn.cursor()
        cur.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        cur.execute("DELETE FROM chunk_vectors WHERE document_id = ?", (document_id,))
        cur.execute("DELETE FROM document_structures WHERE document_id = ?", (document_id,))
        cur.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
        conn.commit()
        conn.close()
        return True
