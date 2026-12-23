"""Configuration for pdf-service (port 8002). Variables have no prefix (UPLOAD_DIR, EMBEDDING_MODEL, ...)."""
import os
from pathlib import Path
from pydantic_settings import BaseSettings

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    # Unprefixed environment variables (UPLOAD_DIR, DATA_DIR, EMBEDDING_MODEL, ...) configure this service
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
    service_name: str = "pdf-service"
    port: int = 8002
    host: str = "127.0.0.1"

    # Project root is two levels up from this service
    project_root: Path = PROJECT_ROOT
    upload_dir: Path = project_root / "uploads"
    data_dir: Path = Path(__file__).resolve().parent / "data"

    # Allowed formats
    allowed_extensions: tuple = (".pdf", ".docx", ".txt")
    max_file_size_mb: int = 50
    max_pages: int = 300

    # Chunking settings
    chunk_size_tokens: int = 500
    chunk_overlap_tokens: int = 50

    # A page whose text layer has fewer characters than this is OCR'd (when Poppler + Tesseract exist)
    ocr_min_chars: int = 40
    # Embedded images smaller than this (either side, in pixels) are logos/icons and are not kept
    min_image_px: int = 200

    # Retrieval: BM25 keyword + dense embeddings, fused, then a cross-encoder rerank.
    # An empty model name switches that stage off; with no embedder, search is keyword-only.
    embedding_model: str = "Qwen/Qwen3-Embedding-0.6B"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    retrieval_device: str = "auto"  # auto | cuda | cpu
    retrieval_candidates: int = 30  # per first stage, and how many the reranker sees
    embed_batch_size: int = 16
    preload_models: bool = True  # load the models in the background at start-up, not on the first search

    def init_dirs(self):
        """Create the folders this service writes to, if they do not exist yet."""
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.init_dirs()

# This machine's Python also has an old TensorFlow that transformers would import and crash on
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
