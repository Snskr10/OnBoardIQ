from onboardiq.state.models import OnboardingState

def analyze_drop_reason(state: OnboardingState) -> OnboardingState:
    """
    Analyze the reason for drop and update the state
    """

    stage = (state.onboarding_stage or "").strip().lower()
    risk = (state.risk_level or "low").strip().lower()
    missing_docs = state.missing_documents or []

    if missing_docs:
        drop_reason = "document_missing"
        rationale = f"Missing documents: {', '.join(missing_docs)}"
        confidence = 0.9

    elif stage in {"kyc_verification", "video_kyc"} and risk == "high":
        drop_reason = "kyc_risk_verification"
        rationale = "Customer risk level is high, requires additional verification."
        confidence = 0.8

    elif stage == "agreement_signing":
        drop_reason = "agreement_not_signed"
        rationale = "Customer has not signed the agreement."
        confidence = 0.7

    else:
        drop_reason = "process_drop_off"
        rationale = "Customer dropped off the process at an unexpected stage."
        confidence = 0.6

    return state.model_copy(
        update={
            "drop_reason": drop_reason,
            "decision_rationale": rationale,
            "confidence_score": confidence,
            "event_log": [*state.event_log, f"analyze_drop_reason_success:{drop_reason}"],
        }
    )