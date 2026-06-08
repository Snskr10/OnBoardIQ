from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class OnboardingState(BaseModel):
    # Initial input/context fields
    case_id: str
    customer_id: str
    customer_name: str
    product_type: str
    onboarding_stage: str
    missing_documents: List[str] = Field(default_factory=list)

    # Keep risk as categorical for simpler Phase-1 routing
    risk_level: Literal["low", "medium", "high"] = "low"

    # Derived / computed during workflow
    drop_reason: Optional[str] = None
    recovery_type: Optional[str] = None
    next_action: Optional[str] = None
    generated_message: Optional[str] = None
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    # Compliance + review controls
    review_required: bool = False
    review_reason: Optional[str] = None

    # Observability / traceability
    decision_rationale: Optional[str] = None
    event_log: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)

    # RAG retrieval state
    retrieved_policy: Optional[str] = None
    retrieved_policy_ids: List[str] = Field(default_factory=list)
    policy_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    # Message evaluation state
    message_quality_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    message_quality_notes: List[str] = Field(default_factory=list)

    model_config = {"extra": "forbid"}