"""Password hashing: salted scrypt (SEC-03), with a transparent upgrade from the monolith's hashes.

Stored form: scrypt$N$r$p$salt$hash (base64). The monolith stored hex SHA-256 of a fixed prefix plus
the password, with no per-user salt; such a hash is checked once and replaced at the next login."""
import base64
import hashlib
import hmac
import os
from typing import Tuple

LEGACY_PREFIX = "canara-training::"


def _b64(raw: bytes) -> str:
    """Base64-encode bytes as text."""
    return base64.b64encode(raw).decode("ascii")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    """Derive a 32-byte scrypt hash of the password."""
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32, maxmem=256 * n * r + 1024 * 1024)


def hash_password(password: str, n: int, r: int, p: int) -> str:
    """Hash a password with a random salt, stored as 'scrypt$n$r$p$salt$hash'."""
    salt = os.urandom(16)
    return f"scrypt${n}${r}${p}${_b64(salt)}${_b64(_scrypt(password, salt, n, r, p))}"


def is_legacy(stored: str) -> bool:
    """True for the monolith's old unsalted SHA-256 hashes (64 hex characters)."""
    return len(stored or "") == 64 and all(c in "0123456789abcdef" for c in stored)


def verify_password(password: str, stored: str) -> Tuple[bool, bool]:
    """(matches, should be re-hashed)."""
    if not password or not stored:
        return False, False
    if stored.startswith("scrypt$"):
        try:
            _, n, r, p, salt, digest = stored.split("$")
            expected = base64.b64decode(digest)
            actual = _scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
        except (ValueError, TypeError):
            return False, False
        return hmac.compare_digest(actual, expected), False
    if is_legacy(stored):
        legacy = hashlib.sha256(f"{LEGACY_PREFIX}{password}".encode("utf-8")).hexdigest()
        ok = hmac.compare_digest(legacy, stored)
        return ok, ok
    return False, False
