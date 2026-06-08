from langgraph.graph import StateGraph, START, END

from onboardiq.state.models import OnboardingState
from onboardiq.graph.nodes.load_customer_context import load_customer_context
from onboardiq.graph.nodes.analyze_drop_reason import analyze_drop_reason
from onboardiq.graph.nodes.classify_recovery_type import classify_recovery_type
from onboardiq.graph.nodes.document_recovery_flow import document_recovery_flow
from onboardiq.graph.nodes.relationship_recovery_flow import relationship_recovery_flow
from onboardiq.graph.nodes.terms_clarification_flow import terms_clarification_flow
from onboardiq.graph.nodes.nudge_recovery_flow import nudge_recovery_flow
from onboardiq.graph.nodes.fallback_flow import fallback_flow
from onboardiq.graph.nodes.retrieve_policy_context import retrieve_policy_context
from onboardiq.graph.nodes.generate_recovery_message import generate_recovery_message
from onboardiq.graph.nodes.post_process_message import post_process_message
from onboardiq.graph.nodes.evaluate_message_quality import evaluate_message_quality
from onboardiq.graph.nodes.compliance_check import compliance_check
from onboardiq.graph.nodes.human_review_gate import human_review_gate
from onboardiq.graph.routers.review_router import review_router
from onboardiq.graph.routers.recovery_router import recovery_router

def build_onboardiq_graph():
    """
    Build and compile the OnboardIQ graph.
    """

    graph = StateGraph(OnboardingState)

    ###Add nodes
    graph.add_node("load_customer_context", load_customer_context)
    graph.add_node("analyze_drop_reason", analyze_drop_reason)
    graph.add_node("classify_recovery_type", classify_recovery_type)
    graph.add_node("document_recovery_flow", document_recovery_flow)
    graph.add_node("relationship_recovery_flow", relationship_recovery_flow)
    graph.add_node("terms_clarification_flow", terms_clarification_flow)
    graph.add_node("nudge_recovery_flow", nudge_recovery_flow)
    graph.add_node("fallback_flow", fallback_flow)
    graph.add_node("retrieve_policy_context", retrieve_policy_context)
    graph.add_node("generate_recovery_message", generate_recovery_message)
    graph.add_node("post_process_message", post_process_message)
    graph.add_node("evaluate_message_quality", evaluate_message_quality)
    graph.add_node("compliance_check", compliance_check)
    graph.add_node("human_review_gate", human_review_gate)

    ###Main linear flow
    graph.add_edge(START, "load_customer_context")
    graph.add_edge("load_customer_context", "analyze_drop_reason")
    graph.add_edge("analyze_drop_reason", "classify_recovery_type")
    graph.add_conditional_edges(
        "classify_recovery_type",
        recovery_router,
        {
            "document_recovery_flow": "document_recovery_flow",
            "relationship_recovery_flow": "relationship_recovery_flow",
            "terms_clarification_flow": "terms_clarification_flow",
            "nudge_recovery_flow": "nudge_recovery_flow",
            "fallback_flow": "fallback_flow",
        },
    )
    graph.add_edge("document_recovery_flow", "retrieve_policy_context")
    graph.add_edge("relationship_recovery_flow", "retrieve_policy_context")
    graph.add_edge("terms_clarification_flow", "retrieve_policy_context")
    graph.add_edge("nudge_recovery_flow", "retrieve_policy_context")
    graph.add_edge("fallback_flow", "retrieve_policy_context")
    graph.add_edge("retrieve_policy_context", "generate_recovery_message")
    graph.add_edge("generate_recovery_message", "post_process_message")
    graph.add_edge("post_process_message", "evaluate_message_quality")
    graph.add_edge("evaluate_message_quality", "compliance_check")

    ###Conditional routing
    graph.add_conditional_edges(
        "compliance_check",
        review_router,
        {
            "human_review": "human_review_gate",
            "end": END,
        }
    )

    graph.add_edge("human_review_gate", END)

    my_graph = graph.compile()
    return my_graph
