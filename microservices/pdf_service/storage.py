import os
import json
import sqlite3
import hashlib
from pathlib import Path, PureWindowsPath
from typing import Optional, List, Dict, Any
from .config import settings

DB_FILE = settings.data_dir / "pdf_service.db"

def init_db():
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
    conn.commit()
    conn.close()

# Initialize DB on module import
init_db()

def resolve_file(relative_path: str) -> Path:
    """Where a stored document lives. Records say 'uploads/<name>' (either separator); the file is in
    settings.upload_dir, which may be configured elsewhere (BUG-19). Other paths stay project-relative."""
    in_upload_dir = settings.upload_dir / PureWindowsPath(relative_path).name
    return in_upload_dir if in_upload_dir.exists() else settings.project_root / relative_path


class DocumentStorage:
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
    def store_document_metadata(meta: Dict[str, Any], chunks: List[Dict[str, Any]]):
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
        for c in chunks:
            cur.execute("""
                INSERT INTO chunks (
                    chunk_id, document_id, chunk_index, page_number,
                    section_heading, content, token_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                c["chunk_id"],
                c["document_id"],
                c["chunk_index"],
                c["page_number"],
                c["section_heading"],
                c["content"],
                c["token_count"]
            ))

        conn.commit()
        conn.close()

    @staticmethod
    def get_document(document_id: str) -> Optional[Dict[str, Any]]:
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
        conn = sqlite3.connect(str(DB_FILE))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        if page:
            rows = cur.execute("SELECT * FROM chunks WHERE document_id = ? AND page_number = ? ORDER BY chunk_index ASC LIMIT ?", (document_id, page, limit)).fetchall()
        else:
            rows = cur.execute("SELECT * FROM chunks WHERE document_id = ? ORDER BY chunk_index ASC LIMIT ?", (document_id, limit)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def search_chunks(document_id: str, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Keyword search within document chunks."""
        conn = sqlite3.connect(str(DB_FILE))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        # Simple LIKE query across chunks
        tokens = [t.strip().lower() for t in query.split() if len(t.strip()) > 2]
        if not tokens:
            rows = cur.execute("SELECT * FROM chunks WHERE document_id = ? LIMIT ?", (document_id, limit)).fetchall()
        else:
            condition = " AND ".join(["LOWER(content) LIKE ?" for _ in tokens])
            params = [f"%{t}%" for t in tokens]
            sql = f"SELECT * FROM chunks WHERE document_id = ? AND ({condition}) ORDER BY chunk_index ASC LIMIT ?"
            rows = cur.execute(sql, [document_id, *params, limit]).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def delete_document(document_id: str) -> bool:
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
        conn = sqlite3.connect(str(DB_FILE))
        cur = conn.cursor()
        cur.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        cur.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
        conn.commit()
        conn.close()
        return True
