from onboardiq.state.models import OnboardingState


def terms_clarification_flow(state: OnboardingState) -> OnboardingState:
    """
    Specialized flow for agreement/terms clarification cases.
    """
    return state.model_copy(
        update={
            "next_action": "send_terms_explainer_and_support_contact",
            "decision_rationale": (
                "Terms clarification path selected to explain agreement content and support options."
            ),
            "event_log": [*state.event_log, "terms_clarification_flow_selected"],
        }
    )
