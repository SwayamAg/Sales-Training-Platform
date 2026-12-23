"""Re-render the monolith's video assets whose MP4 is missing (BUG-03).

Reads training.db read-only. Each preview is written to generated/asset-{id}-preview.mp4,
the URL the asset already stores, so the current learner player works again without
any database change."""
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from .jobs import JobStore


def legacy_output_name(asset_id: int) -> str:
    """The file name the monolith expects for an asset's preview video."""
    return f"asset-{asset_id}-preview.mp4"


def rerender_legacy(db_path: Path, media_dirs: List[Path], store: JobStore, asset_ids: List[int],
                    only_missing: bool, dry_run: bool) -> Dict[str, Any]:
    """Queue renders for the monolith's old video assets (training.db is only read).

    With only_missing, assets whose MP4 exists are skipped; dry_run queues nothing.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"Legacy database not found at {db_path}")
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT id, body FROM learning_assets WHERE asset_type = 'video_package' ORDER BY id").fetchall()
    finally:
        conn.close()

    wanted = set(asset_ids)
    report: Dict[str, Any] = {"source": str(db_path), "scanned": 0, "queued": [], "skipped_existing": [],
                              "invalid": [], "dry_run": dry_run}
    for asset_id, body in rows:
        if wanted and asset_id not in wanted:
            continue
        report["scanned"] += 1
        name = legacy_output_name(asset_id)
        if only_missing and any((Path(d) / name).is_file() for d in media_dirs):
            report["skipped_existing"].append(asset_id)
            continue
        try:
            package = json.loads(body or "{}")
        except ValueError:
            package = {}
        if not isinstance(package, dict) or not package.get("scenes"):
            report["invalid"].append(asset_id)
            continue
        if dry_run:
            report["queued"].append({"asset_id": asset_id, "job_id": None, "output_name": name})
            continue
        job = store.active_for_output(name) or store.create(package, name, asset_id)
        report["queued"].append({"asset_id": asset_id, "job_id": job["id"], "output_name": name})
    return report
