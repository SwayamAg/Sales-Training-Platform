"""Request bodies in the monolith's shapes, so the gateway passes the frontend's calls straight through."""
from typing import List, Optional

from pydantic import BaseModel, Field


class Message(BaseModel):
    """One line of a call."""
    role: str
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    """The call so far, for the customer's next reply."""
    message_history: List[Message] = Field(max_length=200)


class EvaluateRequest(BaseModel):
    """A finished call to score."""
    user_id: Optional[int] = None  # only honoured for admins
    message_history: List[Message] = Field(max_length=200)


class AssignRequest(BaseModel):
    """Request body for assigning leads by channel, team or users."""
    lead_ids: List[int] = []
    lead_id: Optional[int] = None
    channel: Optional[str] = None
    team_id: Optional[int] = None
    user_id: Optional[int] = None
    user_ids: List[int] = []
    policy_id: Optional[int] = None  # the product the learner practises on these leads


class RuleIn(BaseModel):
    """An assignment rule: leads in these wealth segments go to this channel, campaign or staff.
    categories is the old name of wealth_segments, still accepted."""
    name: str = Field(min_length=1, max_length=80)
    active: bool = True
    wealth_segments: List[str] = Field(default=[], max_length=20)
    categories: Optional[List[str]] = Field(default=None, max_length=20)
    channel: Optional[str] = Field(default=None, max_length=80)
    team_id: Optional[int] = None
    user_ids: List[int] = Field(default=[], max_length=1000)
    max_per_learner: int = Field(default=0, ge=0, le=10000)


class RuleOrder(BaseModel):
    """Assignment rule ids in their new order."""
    ids: List[int] = Field(max_length=500)


class ApplyRules(BaseModel):
    """Whether to only preview the rule assignment."""
    dry_run: bool = False


class TTSRequest(BaseModel):
    """Text to speak, and the voice to use."""
    text: str = Field(min_length=1)
    voice: Optional[str] = None


class Invalidate(BaseModel):
    """Why cached guidance is being cleared."""
    reason: str = ""


class ScenarioCustomer(BaseModel):
    """A Roleplay-section scenario's customer, as the monolith stores it."""
    name: str = "Customer"
    age: Optional[int] = None
    occupation: str = ""
    location: str = ""
    family_profile: str = ""  # no longer sent by the monolith: personas dropped family for wealth signals
    gst_value: int = 0
    vehicle_value: int = 0
    liabilities: int = 0
    financial_goals: str = ""
    concerns: str = ""
    category: str = ""


class ScenarioCall(BaseModel):
    """Monolith → roleplay-service (service token only): grade or coach a scenario call like a lead call."""
    customer: ScenarioCustomer
    message_history: List[Message] = Field(max_length=200)
    policy_id: Optional[int] = None
