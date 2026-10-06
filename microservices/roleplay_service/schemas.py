"""Request bodies in the monolith's shapes, so the gateway passes the frontend's calls straight through."""
from typing import List, Optional

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message_history: List[Message] = Field(max_length=200)


class EvaluateRequest(BaseModel):
    user_id: Optional[int] = None  # only honoured for admins
    message_history: List[Message] = Field(max_length=200)


class AssignRequest(BaseModel):
    lead_ids: List[int] = []
    lead_id: Optional[int] = None
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_id: Optional[int] = None
    user_ids: List[int] = []


class TTSRequest(BaseModel):
    text: str = Field(min_length=1)
    voice: Optional[str] = None


class Invalidate(BaseModel):
    reason: str = ""
