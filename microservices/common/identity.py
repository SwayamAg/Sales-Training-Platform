"""Caller identity for services behind the gateway: X-User-ID / X-User-Role / X-User-Channel.

The gateway verifies the login and sets these; services never take a user id from a body."""
from typing import Optional

from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel


class Caller(BaseModel):
    id: int
    role: str
    channel: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def caller(x_user_id: Optional[str] = Header(None), x_user_role: Optional[str] = Header(None),
           x_user_channel: Optional[str] = Header(None)) -> Caller:
    if not x_user_id or not x_user_id.isdigit() or not x_user_role:
        raise HTTPException(status_code=401, detail="Missing caller identity (requests come through the API gateway)")
    return Caller(id=int(x_user_id), role=x_user_role, channel=x_user_channel or None)


def admin(who: Caller = Depends(caller)) -> Caller:
    if not who.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return who
