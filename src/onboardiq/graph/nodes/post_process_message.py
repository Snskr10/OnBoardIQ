import re

from onboardiq.state.models import OnboardingState

JARGON_REPLACEMENTS = {
    "disbursal": "money transfer",
    "underwriting": "review process",
    "delinquency": "late payment risk",
}


def _normalize_whitespace(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _replace_jargon(text: str) -> str:
    output = text
    for old, new in JARGON_REPLACEMENTS.items():
        output = re.sub(old, new, output, flags=re.IGNORECASE)
    return output


def post_process_message(state: OnboardingState) -> OnboardingState:
    """
    Clean and normalize generated text before evaluation/compliance.
    """
    raw_message = (state.generated_message or "").strip()
    if not raw_message:
        return state.model_copy(
            update={
                "review_required": True,
                "review_reason": state.review_reason or "empty_post_processed_message",
                "event_log": [*state.event_log, "post_process_message_failed:empty_message"],
            }
        )

    cleaned_message = _replace_jargon(_normalize_whitespace(raw_message))
    if len(cleaned_message) > 700:
        cleaned_message = cleaned_message[:700].rstrip() + "..."

    return state.model_copy(
        update={
            "generated_message": cleaned_message,
            "event_log": [*state.event_log, "post_process_message_success"],
        }
    )
