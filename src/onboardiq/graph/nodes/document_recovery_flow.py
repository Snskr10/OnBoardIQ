from onboardiq.state.models import OnboardingState


def document_recovery_flow(state: OnboardingState) -> OnboardingState:
    """
    Specialized flow for document-related onboarding recovery.
    """
    missing_documents = state.missing_documents or []
    doc_text = ", ".join(missing_documents) if missing_documents else "required documents"

    return state.model_copy(
        update={
            "next_action": "send_document_checklist_and_upload_link",
            "decision_rationale": (
                f"Document-focused recovery path selected. Missing documents: {doc_text}."
            ),
            "event_log": [*state.event_log, "document_recovery_flow_selected"],
        }
    )
