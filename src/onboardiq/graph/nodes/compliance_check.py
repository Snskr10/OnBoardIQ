from onboardiq.state.models import OnboardingState


BANNED_PHRASES = {
    "guaranteed approval": "prohibited_guarantee_claim",
    "100% approved": "prohibited_absolute_claim",
    "no documents needed": "prohibited_kyc_bypass_claim",
    "instant approval": "prohibited_unverified_approval_claim",
    "money in minutes without checks": "prohibited_unverified_money_claim",
}


def compliance_check(state: OnboardingState) -> OnboardingState:
    """
    Run simple rule-based compliance checks on generated customer messages.
    """
    message = (state.generated_message or "").strip()
    normalized_message = message.lower()
    risk_level = (state.risk_level or "low").strip().lower()

    if not message:
        return state.model_copy(
            update={
                "review_required": True,
                "review_reason": "empty_generated_message",
                "event_log": [*state.event_log, "compliance_check_failed:empty_message"],
            }
        )

    for phrase, reason in BANNED_PHRASES.items():
        if phrase in normalized_message:
            return state.model_copy(
                update={
                    "review_required": True,
                    "review_reason": reason,
                    "event_log": [*state.event_log, f"compliance_check_flagged:{reason}"],
                }
            )

    if risk_level == "high" and (
        "immediate disbursal" in normalized_message
        or "instant money transfer" in normalized_message
    ):
        return state.model_copy(
            update={
                "review_required": True,
                "review_reason": "high_risk_aggressive_claim",
                "event_log": [
                    *state.event_log,
                    "compliance_check_flagged:high_risk_aggressive_claim",
                ],
            }
        )

    if state.review_required:
        return state.model_copy(
            update={
                "review_required": True,
                "review_reason": state.review_reason,
                "event_log": [*state.event_log, "compliance_check_passed_with_existing_review"],
            }
        )

    return state.model_copy(
        update={
            "review_required": False,
            "review_reason": None,
            "event_log": [*state.event_log, "compliance_check_passed"],
        }
    )
