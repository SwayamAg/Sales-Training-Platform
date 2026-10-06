import os
from pathlib import Path
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    service_name: str = "pdf-service"
    port: int = 8002
    host: str = "127.0.0.1"
    
    # Project root is two levels up from this service
    project_root: Path = Path(__file__).resolve().parent.parent.parent
    upload_dir: Path = project_root / "uploads"
    data_dir: Path = Path(__file__).resolve().parent / "data"
    
    # Allowed formats
    allowed_extensions: tuple = (".pdf", ".docx", ".txt")
    max_file_size_mb: int = 50
    
    # Chunking settings
    chunk_size_tokens: int = 500
    chunk_overlap_tokens: int = 50

    def init_dirs(self):
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.init_dirs()
