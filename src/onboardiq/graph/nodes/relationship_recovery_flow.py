from onboardiq.state.models import OnboardingState


def relationship_recovery_flow(state: OnboardingState) -> OnboardingState:
    """
    Specialized flow for high-touch/manual relationship recovery.
    """
    return state.model_copy(
        update={
            "next_action": "assign_relationship_manager_callback",
            "decision_rationale": (
                "Relationship recovery path selected for assisted callback and manual support."
            ),
            "event_log": [*state.event_log, "relationship_recovery_flow_selected"],
        }
    )
