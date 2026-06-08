from onboardiq.state.models import OnboardingState
from onboardiq.rag.retrievers.policy_retriever import PolicyRetriever

MIN_POLICY_CONFIDENCE = 0.65


def _build_policy_query(state: OnboardingState) -> str:
    return (
        f"drop_reason={state.drop_reason or 'unknown'}; "
        f"recovery_type={state.recovery_type or 'unknown'}; "
        f"risk_level={state.risk_level or 'unknown'}; "
        f"next_action={state.next_action or 'unknown'}"
    )


def retrieve_policy_context(state: OnboardingState) -> OnboardingState:
    """
    Retrieve relevant policy snippets from FAISS index and store in state.
    """
    query = _build_policy_query(state)

    try:
        retriever = PolicyRetriever()
        results = retriever.retrieve(query=query, k=3)
    except Exception as error:
        return state.model_copy(
            update={
                "retrieved_policy": None,
                "retrieved_policy_ids": [],
                "policy_confidence": 0.0,
                "review_required": True,
                "review_reason": "policy_retrieval_unavailable",
                "errors": [*state.errors, f"retrieve_policy_context_error:{error}"],
                "event_log": [*state.event_log, "retrieve_policy_context_fallback:no_index"],
            }
        )

    if not results:
        return state.model_copy(
            update={
                "retrieved_policy": None,
                "retrieved_policy_ids": [],
                "policy_confidence": 0.0,
                "review_required": True,
                "review_reason": "policy_not_found",
                "event_log": [*state.event_log, "retrieve_policy_context_no_results"],
            }
        )

    docs = [doc for doc, _ in results]
    scores = [score for _, score in results]

    retrieved_policy = "\n\n".join(doc.page_content for doc in docs)
    retrieved_ids = [
        str(doc.metadata.get("policy_id"))
        for doc in docs
        if doc.metadata.get("policy_id") is not None
    ]

    min_score = min(scores)
    policy_confidence = max(0.0, min(1.0, 1.0 / (1.0 + float(min_score))))
    low_confidence = policy_confidence < MIN_POLICY_CONFIDENCE

    event_suffix = "low_confidence" if low_confidence else "success"

    return state.model_copy(
        update={
            "retrieved_policy": retrieved_policy,
            "retrieved_policy_ids": retrieved_ids,
            "policy_confidence": policy_confidence,
            "review_required": state.review_required or low_confidence,
            "review_reason": (
                state.review_reason
                if state.review_required
                else ("low_policy_confidence" if low_confidence else state.review_reason)
            ),
            "event_log": [*state.event_log, f"retrieve_policy_context_{event_suffix}"],
        }
    )
