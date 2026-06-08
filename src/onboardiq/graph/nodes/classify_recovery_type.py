from onboardiq.state.models import OnboardingState

def classify_recovery_type(state: OnboardingState) -> OnboardingState:
    """
    Classify the recovery type based on the drop reason
    """

    drop_reason = (state.drop_reason or "").strip().lower()
    risk_level = (state.risk_level or "low").strip().lower()
    product_type = (state.product_type or "").strip().lower()

    if not drop_reason:
        return state.model_copy(
            update={
                "recovery_type": "manual_review_recovery",
                "review_required": True,
                "review_reason": "missing_drop_reason",
                "decision_rationale": "Missing drop reason, requires manual review.",
                "event_log": [*state.event_log, "classify_recovery_type_success:manual_review_recovery"],
            }
        )

    reason_to_recovery = {
        "document_missing": "assisted_document_recovery",
        "kyc_risk_verification": "manual_relationship_recovery",
        "agreement_not_signed": "terms_clarification_recovery",
        "process_drop_off": "nudge_recovery",
    }

    recovery_type = reason_to_recovery.get(drop_reason, "manual_review_recovery")
    rationale = f"Mapped drop_reason ='{drop_reason}' to recovery_type ='{recovery_type}'"

    if risk_level == "high" and recovery_type in {"nudge_recovery", "assisted_document_recovery"}:
        recovery_type = "manual_relationship_recovery"
        rationale = (
            f"High-risk customer ({product_type or 'unknown product'}) escalated to "
            "manual relationship recovery"
        )

    return state.model_copy(
        update={
            "recovery_type": recovery_type,
            "decision_rationale": rationale,
            "event_log": [*state.event_log, f"classify_recovery_type_success:{recovery_type}"],
        }
    )