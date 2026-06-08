from onboardiq.state.models import OnboardingState


def review_router(state: OnboardingState) -> str:
    """
    Decide graph route after compliance check.

    Returns:
    - "human_review" -> when manual review is required
    - "end" -> when case can complete automatically
    """
    if state.review_required:
        return "human_review"
    return "end"