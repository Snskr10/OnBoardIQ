from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from onboardiq.api.dependencies import get_onboardiq_graph
from onboardiq.api.security import require_authenticated_user
from onboardiq.db.database import (
    get_human_review_item,
    update_human_review_decision,
    upsert_human_review_item,
)
from onboardiq.services.event_stream_service import event_stream_service
from onboardiq.state.models import OnboardingState

router = APIRouter(prefix="/recovery", tags=["recovery"])

class RecoveryRunRequest(BaseModel):
    case_id: str
    customer_id: str
    customer_name: str= ""
    product_type: str= ""
    onboarding_stage: str= ""
    missing_documents: List[str] = Field(default_factory=list)
    risk_level: str= "low"

class RecoveryRunResponse(BaseModel):
    case_id: str
    customer_id: str
    next_action: Optional[str] = None
    generated_message: Optional[str] = None
    review_required: bool = False
    review_reason: Optional[str] = None
    policy_confidence: Optional[float] = None
    retrieved_policy_ids: List[str] = Field(default_factory=list)
    retrieved_policy: Optional[str] = None
    confidence_score: Optional[float] = None
    message_quality_score: Optional[float] = None
    event_log: List[str] = Field(default_factory=list)


class HumanReviewUpsertRequest(BaseModel):
    case_id: str
    customer_id: str
    draft_message: str
    review_reason: Optional[str] = None
    confidence_score: Optional[float] = None
    policy_ids: List[str] = Field(default_factory=list)


class HumanReviewDecisionRequest(BaseModel):
    action: Literal["approve", "edit", "reject"]
    edited_message: Optional[str] = None
    reviewer_note: Optional[str] = None


class HumanReviewResponse(BaseModel):
    case_id: str
    customer_id: str
    status: str
    draft_message: str
    final_message: Optional[str] = None
    review_reason: Optional[str] = None
    confidence_score: Optional[float] = None
    policy_ids: List[str] = Field(default_factory=list)
    reviewer_note: Optional[str] = None
    created_at_utc: str
    updated_at_utc: str

@router.post("/run", response_model=RecoveryRunResponse)
async def run_recovery_workflow(
    payload: RecoveryRunRequest,
    onboardiq_graph=Depends(get_onboardiq_graph),
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    try:
        initial_state = OnboardingState(
            case_id=payload.case_id,
            customer_id=payload.customer_id,
            customer_name=payload.customer_name,
            product_type=payload.product_type,
            onboarding_stage=payload.onboarding_stage,
            missing_documents=payload.missing_documents,
            risk_level=payload.risk_level,
        )

        result = onboardiq_graph.invoke(initial_state)
        result_dict = result.model_dump() if hasattr(result, "model_dump") else result

        response = RecoveryRunResponse(
            case_id = result_dict.get("case_id", payload.case_id),
            customer_id = result_dict.get("customer_id", payload.customer_id),
            next_action = result_dict.get("next_action"),
            generated_message = result_dict.get("generated_message"),
            review_required = result_dict.get("review_required", False),
            review_reason = result_dict.get("review_reason"),
            policy_confidence = result_dict.get("policy_confidence"),
            retrieved_policy_ids = result_dict.get("retrieved_policy_ids", []),
            retrieved_policy = result_dict.get("retrieved_policy"),
            confidence_score = result_dict.get("confidence_score"),
            message_quality_score = result_dict.get("message_quality_score"),
            event_log = result_dict.get("event_log", []),
        )
        await event_stream_service.publish(
            event_type="recovery.completed",
            payload={
                "case_id": response.case_id,
                "customer_id": response.customer_id,
                "next_action": response.next_action,
                "review_required": response.review_required,
                "review_reason": response.review_reason,
            },
        )
        return response
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Workflow execution failed: {exc}")


@router.post("/reviews/upsert", response_model=HumanReviewResponse)
async def upsert_human_review(
    payload: HumanReviewUpsertRequest,
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    record = upsert_human_review_item(
        case_id=payload.case_id,
        customer_id=payload.customer_id,
        draft_message=payload.draft_message,
        review_reason=payload.review_reason,
        confidence_score=payload.confidence_score,
        policy_ids=payload.policy_ids,
    )
    response = HumanReviewResponse(**record)
    await event_stream_service.publish(
        event_type="review.upserted",
        payload={
            "case_id": response.case_id,
            "customer_id": response.customer_id,
            "status": response.status,
            "review_reason": response.review_reason,
            "confidence_score": response.confidence_score,
            "policy_ids": response.policy_ids,
        },
    )
    return response


@router.get("/reviews/{case_id}", response_model=HumanReviewResponse)
def get_human_review(
    case_id: str,
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    row = get_human_review_item(case_id)
    if not row:
        raise HTTPException(status_code=404, detail="Human review item not found.")
    return HumanReviewResponse(**row)


@router.post("/reviews/{case_id}/decision", response_model=HumanReviewResponse)
async def decide_human_review(
    case_id: str,
    payload: HumanReviewDecisionRequest,
    current_user: dict = Depends(require_authenticated_user),
):
    _ = current_user
    try:
        row = update_human_review_decision(
            case_id=case_id,
            action=payload.action,
            edited_message=payload.edited_message,
            reviewer_note=payload.reviewer_note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not row:
        raise HTTPException(status_code=404, detail="Human review item not found.")
    response = HumanReviewResponse(**row)
    await event_stream_service.publish(
        event_type="review.decided",
        payload={
            "case_id": response.case_id,
            "customer_id": response.customer_id,
            "status": response.status,
            "final_message": response.final_message,
            "reviewer_note": response.reviewer_note,
        },
    )
    return response