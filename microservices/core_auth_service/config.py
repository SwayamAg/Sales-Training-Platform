"""Configuration for core-auth-service (port 8001). Variables use the AUTH_ prefix."""
import secrets
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="AUTH_", extra="ignore")

    service_name: str = "core-auth-service"
    port: int = 8001
    host: str = "127.0.0.1"
    project_root: Path = PROJECT_ROOT

    # Own database; users, teams and channels are copied out of training.db once on first start
    database_url: str = f"sqlite:///{(SERVICE_DIR / 'data' / 'auth.db').as_posix()}"
    legacy_db_path: Path = PROJECT_ROOT / "training.db"
    seed_credentials_path: Path = PROJECT_ROOT / "seed_credentials.txt"

    # The shared signing secret (TRAINING_AUTH_SECRET or .auth_secret); tokens and the service
    # token are derived from it
    auth_secret: str = Field("", validation_alias=AliasChoices("AUTH_SECRET", "TRAINING_AUTH_SECRET"))

    token_hours: float = 12.0  # one working day; the frontend signs the user out on 401
    # scrypt, OWASP's recommended cost (128 MiB, ~0.3 s per hash); tests lower it
    scrypt_n: int = 2 ** 17
    scrypt_r: int = 8
    scrypt_p: int = 1

    # Login rate limits (SEC-09). In memory: one auth process; Redis when scaled out
    login_ip_attempts: int = 30
    login_ip_window_seconds: int = 300
    login_email_failures: int = 5
    login_email_window_seconds: int = 900

    def secret(self) -> str:
        """The shared secret, created on first use if neither the environment nor .auth_secret has one."""
        if self.auth_secret:
            return self.auth_secret
        path = self.project_root / ".auth_secret"
        if not path.exists():
            path.write_text(secrets.token_hex(32), encoding="utf-8")
        self.auth_secret = path.read_text(encoding="utf-8").strip()
        return self.auth_secret


settings = Settings()
