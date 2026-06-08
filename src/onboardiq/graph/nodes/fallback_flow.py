from onboardiq.state.models import OnboardingState


def fallback_flow(state: OnboardingState) -> OnboardingState:
    """
    Safe fallback flow when recovery routing is uncertain.
    """
    return state.model_copy(
        update={
            "next_action": "route_to_manual_reviewer",
            "review_required": True,
            "review_reason": state.review_reason or "fallback_flow_selected",
            "decision_rationale": (
                "Fallback recovery path selected due to missing or unsupported recovery type."
            ),
            "event_log": [*state.event_log, "fallback_flow_selected"],
        }
    )
