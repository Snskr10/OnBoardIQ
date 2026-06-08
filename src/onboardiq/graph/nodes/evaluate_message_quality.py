import re

from onboardiq.state.models import OnboardingState

QUALITY_THRESHOLD = 0.70


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"[.!?]+", text)
    return [p.strip() for p in parts if p.strip()]


def _clarity_score(message: str) -> float:
    sentences = _split_sentences(message)
    if not sentences:
        return 0.0
    words = message.split()
    avg_sentence_len = len(words) / max(1, len(sentences))
    sentence_count_ok = 2 <= len(sentences) <= 6
    length_ok = avg_sentence_len <= 24
    return 1.0 if sentence_count_ok and length_ok else 0.55


def _actionability_score(message: str) -> float:
    action_markers = ["please", "click", "upload", "resume", "contact", "call"]
    lowered = message.lower()
    return 1.0 if any(marker in lowered for marker in action_markers) else 0.5


def _policy_alignment_score(state: OnboardingState, message: str) -> float:
    lowered = message.lower()
    banned = ["guaranteed approval", "100% approved", "no documents needed", "instant approval"]
    if any(phrase in lowered for phrase in banned):
        return 0.1

    if state.retrieved_policy and state.policy_confidence is not None:
        return min(1.0, max(0.0, state.policy_confidence))
    return 0.6


def evaluate_message_quality(state: OnboardingState) -> OnboardingState:
    """
    Score generated message quality and trigger review when quality is low.
    """
    message = (state.generated_message or "").strip()
    if not message:
        return state.model_copy(
            update={
                "message_quality_score": 0.0,
                "message_quality_notes": ["Message is empty after post-processing."],
                "review_required": True,
                "review_reason": state.review_reason or "low_message_quality",
                "event_log": [*state.event_log, "evaluate_message_quality_failed:empty_message"],
            }
        )

    clarity = _clarity_score(message)
    actionability = _actionability_score(message)
    policy_alignment = _policy_alignment_score(state, message)
    quality_score = (clarity + actionability + policy_alignment) / 3.0

    notes = [
        f"clarity={clarity:.2f}",
        f"actionability={actionability:.2f}",
        f"policy_alignment={policy_alignment:.2f}",
    ]
    low_quality = quality_score < QUALITY_THRESHOLD

    return state.model_copy(
        update={
            "message_quality_score": quality_score,
            "message_quality_notes": notes,
            "review_required": state.review_required or low_quality,
            "review_reason": (
                state.review_reason
                if state.review_required
                else ("low_message_quality" if low_quality else state.review_reason)
            ),
            "event_log": [
                *state.event_log,
                "evaluate_message_quality_low" if low_quality else "evaluate_message_quality_passed",
            ],
        }
    )
