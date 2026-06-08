from onboardiq.state.models import OnboardingState

def determine_next_best_action(state: OnboardingState) -> OnboardingState:
    """
    Determine the next best action based on the recovery type
    """

    recovery_type = (state.recovery_type or "").strip().lower()
    risk_level = (state.risk_level or "low").strip().lower()
    missing_documents = state.missing_documents or []

    if not recovery_type:
        return state.model_copy(
            update={
                "next_action": "route_to_manual_reviewer",
                "review_required": True,
                "review_reason": "missing_recovery_type",
                "decision_rationale": "Missing recovery type, requires manual review.",
                "event_log": [*state.event_log, "determine_next_best_action_fallback:missing_recovery_type"],
            }
        )

    recovery_type_to_action = {
        "assisted_document_recovery": "send_document_checklist_and_upload_link",
        "manual_relationship_recovery": "assign_relationship_manager_callback",
        "terms_clarification_recovery": "send_terms_explainer_and_support_contact",
        "nudge_recovery": "send_progress_nudge_with_resume_link",
        "manual_review_recovery": "route_to_manual_reviewer",
    }

    next_action = recovery_type_to_action.get(recovery_type, "route_to_manual_reviewer")
    rationale = f"Mapped recovery_type='{recovery_type}' to next_action='{next_action}'."

    # Risk override
    if risk_level == "high" and next_action != "route_to_manual_reviewer":
        next_action = "assign_relationship_manager_callback"
        rationale = "High-risk customer routed to relationship manager callback."
    # Optional document-specific refinement
    if recovery_type == "assisted_document_recovery" and missing_documents:
        rationale = f"Missing docs ({', '.join(missing_documents)}); sending checklist and upload link."


    return state.model_copy(
        update={
            "next_action": next_action,
            "decision_rationale": rationale,
            "event_log": [*state.event_log, f"determine_next_best_action_success:{next_action}"],
        }
    )


