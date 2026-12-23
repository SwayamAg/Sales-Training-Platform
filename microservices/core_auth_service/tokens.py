"""Login tokens: HS256 JWTs that expire (SEC-04), revocable through the user's token_version.

The monolith's tokens were "id:role" HMAC strings that never expired; they are not accepted,
so everyone signs in once after the switch."""
import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt

from .config import settings

ISSUER = "core-auth-service"


def _key() -> bytes:
    # derived, so the signing key differs from the internal service token made from the same secret
    """The JWT signing key, derived from the shared secret."""
    return hmac.new(settings.secret().encode(), b"jwt-signing-key", hashlib.sha256).digest()


def issue(user) -> str:
    """Issue a signed login token (JWT) for a user, valid for token_hours."""
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user.id), "role": user.role, "channel": user.channel or "", "ver": user.token_version or 0,
              "iss": ISSUER, "iat": now, "exp": now + timedelta(hours=settings.token_hours), "jti": uuid.uuid4().hex}
    return jwt.encode(claims, _key(), algorithm="HS256")


def decode(token: str) -> Optional[Dict[str, Any]]:
    """Check a token's signature, issuer and expiry and return its claims, or None."""
    try:
        return jwt.decode(token, _key(), algorithms=["HS256"], issuer=ISSUER,
                          options={"require": ["exp", "iat", "sub", "ver"]})
    except jwt.PyJWTError:
        return None


def internal_token() -> str:
    """The service credential the gateway and the services present to each other (same as backend/auth.py)."""
    return hmac.new(settings.secret().encode(), b"internal-service-token", hashlib.sha256).hexdigest()
