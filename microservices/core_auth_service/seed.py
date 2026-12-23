"""First users and channels of a brand-new install (moved from the monolith's seed_database).

Passwords are random and written to the git-ignored seed_credentials.txt (SEC-11: the monolith's
were hardcoded in the public source)."""
import secrets

from sqlalchemy.orm import Session

from .config import settings
from .models import DEFAULT_CHANNELS, SalesChannel, User
from .passwords import hash_password

SEED_USERS = [
    {"name": "Aarav Sharma", "email": "aarav.sales@example.com", "enrollment_id": "EMP1001", "role": "sales",
     "branch": "HSBC Delhi", "channel": "HSBC"},
    {"name": "Meera Iyer", "email": "meera.rm@example.com", "enrollment_id": "EMP1002", "role": "sales",
     "branch": "Canara Bangalore", "channel": "Canara"},
    {"name": "Trainer Admin", "email": "admin@gmail.com", "enrollment_id": "ADM0001", "role": "admin",
     "branch": "Head Office", "channel": "HSBC"},
]


def seed_if_empty(db: Session) -> None:
    """Add the default channels, and the demo users with random passwords, to an empty database.

    The passwords are written to the seed credentials file.
    """
    if not db.query(SalesChannel).first():
        db.add_all(SalesChannel(name=name) for name in DEFAULT_CHANNELS)
        db.commit()
    if db.query(User).first():
        return
    passwords = {u["email"]: secrets.token_urlsafe(12) for u in SEED_USERS}
    db.add_all(User(**u, password_hash=hash_password(passwords[u["email"]], settings.scrypt_n, settings.scrypt_r,
                                                     settings.scrypt_p)) for u in SEED_USERS)
    db.commit()
    settings.seed_credentials_path.write_text(
        "First-login passwords for the seeded accounts. Change them after signing in.\n"
        + "".join(f"{e}  {p}\n" for e, p in passwords.items()), encoding="utf-8")
    print(f"Seeded accounts created; their passwords are in {settings.seed_credentials_path.name}")
