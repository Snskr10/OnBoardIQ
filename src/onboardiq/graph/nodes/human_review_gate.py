from onboardiq.state.models import OnboardingState


def human_review_gate(state: OnboardingState) -> OnboardingState:
    """
    Route case to human review queue.

    This node is used after compliance/decision routing when manual intervention
    is required. It preserves all existing state and only updates review/audit fields.
    """
    review_reason = (state.review_reason or "manual_review_required").strip()
    existing_rationale = (state.decision_rationale or "").strip()

    updated_rationale = (
        f"{existing_rationale} Routed to human review: {review_reason}."
        if existing_rationale
        else f"Routed to human review: {review_reason}."
    )

    return state.model_copy(
        update={
            "review_required": True,
            "review_reason": review_reason,
            "decision_rationale": updated_rationale,
            "event_log": [
                *state.event_log,
                f"human_review_gate_routed:{review_reason}",
            ],
        }
    )