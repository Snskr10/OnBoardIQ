from onboardiq.state.models import OnboardingState


def nudge_recovery_flow(state: OnboardingState) -> OnboardingState:
    """
    Specialized flow for gentle reminder/progress nudge recovery.
    """
    return state.model_copy(
        update={
            "next_action": "send_progress_nudge_with_resume_link",
            "decision_rationale": (
                "Nudge recovery path selected to gently prompt customer to resume onboarding."
            ),
            "event_log": [*state.event_log, "nudge_recovery_flow_selected"],
        }
    )
