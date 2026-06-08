from onboardiq.state.models import OnboardingState


def recovery_router(state: OnboardingState) -> str:
    """
    Decide which recovery branch should execute next.
    """

    recovery_type = (state.recovery_type or "").strip().lower()
    risk_level = (state.risk_level or "low").strip().lower()

    if not recovery_type:
        return "fallback_flow"

    if recovery_type == "assisted_document_recovery":
        return "document_recovery_flow"

    if recovery_type == "manual_relationship_recovery":
        return "relationship_recovery_flow"

    if recovery_type == "terms_clarification_recovery":
        return "terms_clarification_flow"

    if recovery_type == "nudge_recovery":
        if risk_level == "high":
            return "relationship_recovery_flow"
        return "nudge_recovery_flow"

    if recovery_type == "manual_review_recovery":
        return "fallback_flow"

    return "fallback_flow"
